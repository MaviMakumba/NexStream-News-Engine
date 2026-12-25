# Architecture

NexStream follows **Hexagonal Architecture (Ports & Adapters)**. The domain layer knows nothing about
external systems; adapters implement its ports and are wired in `src/infrastructure/dependencies.py`.
Dependencies point one way only: **Adapter → Application → Domain**.

```mermaid
flowchart TB
    subgraph Domain["Domain Layer — zero external dependencies"]
        D1["Article Model"]
        D2["Ports (ABCs)"]
        D3["Pydantic Schemas"]
        D4["Pure Scoring"]
    end
    subgraph Application["Application Layer"]
        A1["NewsService<br/>orchestration + metadata enrichment"]
    end
    subgraph Adapters["Adapters Layer"]
        AD1["Scrapers<br/>28 RSS feeds"]
        AD2["Analyzer<br/>Groq + HF fallback"]
        AD3["Repository<br/>PostgreSQL"]
        AD4["API<br/>FastAPI REST + v1"]
        AD5["Messaging<br/>Redpanda"]
        AD6["Scheduling<br/>APScheduler"]
        AD7["Vector Search<br/>ChromaDB"]
        AD8["Auth<br/>Session + tiers"]
        AD9["Embedder<br/>HTTP → model service"]
    end
    Adapters --> Application --> Domain
```

## Event flow

```mermaid
flowchart LR
    SCHED["Scheduler<br/>every 10 min"] --> TOPIC[("Redpanda")]
    TOPIC --> WORKER["Worker<br/>28 RSS sources"]
    WORKER --> DB[("PostgreSQL<br/>saved immediately")]
    WORKER --> EMB["Embedder"] --> VEC[("ChromaDB")]
    DB --> BATCH["Analysis loop<br/>8 articles per LLM call"]
    BATCH --> GROQ["Groq model pool"] --> DB
    DB --> FE["Next.js · Public API · RSS<br/>WebSocket · e-mail · push"]
    VEC --> FE
```

## How It Works — Scoring & Search Algorithms

The interesting parts of this project aren't "call an LLM" — they're what happens around
it: deterministic scoring that costs no API calls, a search ranking formula that
blends two very different retrieval methods, and the bugs found (and fixed) by
actually measuring the results instead of assuming they were correct.

**Sentiment + entities + topic + summary — one Groq call per 8 articles.** Articles are
saved the moment they are scraped; a separate loop fills in the analysis in batches, so an
LLM quota or outage never delays the feed. One prompt asks for all four fields at once: a sentiment score in
`[-1.0, 1.0]` mapped to Positive/Negative/Neutral at the `±0.2` thresholds, named
entities (persons/organizations/locations), a topic classification, and a 1-2
sentence summary in the article's own language. Model: `openai/gpt-oss-20b` on
Groq's free tier — swapped in August 2026 after Groq fully retired the previous
model (`llama-3.1-8b-instant`), which silently degraded every analysis to a
neutral default for about a day before anyone noticed (the fail-open design that
keeps the pipeline from crashing on a bad API response also means a dead model
doesn't announce itself — worth knowing if you build on top of an LLM API you
don't control).

**Quality score — no LLM, fully deterministic.** A weighted sum of four signals,
computed in pure Python (`domain/scoring/quality.py`), each capped at its own weight:

```
quality = 0.40 · min(content_length / 600, 1)       # longer articles score higher, capped
        + 0.35 · min(entity_count / 5, 1)            # more named entities = more substantive
        + 0.15 · (1 if summary_len >= 20 else 0)      # has a real summary
        + 0.10 · (1 if 15 <= title_len <= 200 else 0) # sane title length
```

**Credibility score — a base rating plus cross-source corroboration.** Each source
has a hand-seeded base credibility (`domain/scoring/credibility.py`, 0.50–0.90,
e.g. BBC 0.90, Hacker News 0.60) that nudges up by `0.05` per *independent* source
reporting overlapping entities for the same story (capped at `+0.20`) — a rough
approximation of "did more than one outlet cover this."

**Hybrid search — semantic + keyword, blended and recency-weighted.**
`hybrid_search()` runs a ChromaDB vector query and a PostgreSQL keyword query in
parallel, scores each candidate as `max(semantic_score, keyword_score)` with a
`+0.10` bonus for articles that hit *both*, then multiplies the result by a
recency factor (today = ×1.0, decaying linearly to ×0.5 at the 30-day mark). The
keyword side does coverage scoring per field (title `0.9` > summary `0.7` >
content `0.5`) with basic Turkish suffix-stripping for recall (`"beşiktaşın"`
also matches `"Beşiktaş"`). **A real bug found this way, in production, on 18
Aug 2026:** the stemmer added *both* the raw word and its stem as separate terms
in the coverage denominator, so any single-word query with a Turkish suffix had
its score cut roughly in half — enough to fall below ChromaDB's noise floor and
get pushed out of the results entirely by unrelated matches. Fixed by scoring
against canonical (stem-only) terms while still searching Postgres with the
wider raw+stem set.

**Semantic deduplication.** Before indexing, a new article's embedding is
compared against ChromaDB's existing vectors; anything above a `0.92` cosine
similarity threshold is flagged as a near-duplicate rather than indexed twice.

**RAG Q&A — deterministic evidence gate, not "ask the LLM and hope."** Before
`POST /api/v1/news/ask` spends a single Groq call, retrieval runs first and the
top-scoring candidates are checked against a confidence threshold in plain
Python; if nothing clears it, the endpoint returns a "no evidence found"
response without ever touching the LLM. When it does call Groq, the prompt
carries the retrieved articles' text as explicitly-labeled *data* (not
instructions — a lightweight prompt-injection mitigation, since article
content is technically untrusted external input), and the model must cite
which numbered source(s) it used. Found and fixed through actual production
QA rather than only unit tests: a synchronous HTTP request that copied a
background worker's "wait out the rate limit" retry pattern, leaving users
staring at a spinner for minutes until it was changed to fail fast instead.

**Answers can see the whole article, not just the RSS teaser.** RSS items carry
only ~30-80 words, so a detail that lives in the article body (a club doctor's
return estimate) was invisible to the assistant. At question time the top two
evidence articles are fetched, split into paragraphs, and the passages most
similar to the question (embedding similarity, ~450 tokens per article) replace
the teaser in the prompt. The fetch path is SSRF-guarded (public http/https
only, every redirect hop re-checked), size/time-capped, never persisted to the
database, and fail-open back to the teaser. Because the model occasionally
misspells a name the evidence spells correctly, a deterministic check restores
the evidence spelling for near-miss proper names, and source citations are
recovered from inline `[n]` markers when the model leaves its list empty.

## Extending

**A news source:** add a scraper class in `src/adapters/scrapers/rss_scrapers.py` (URL, language, optional
focus topic, daily cap), register it in `registry.py`, and add it to `credibility.py`, `settings.scrape_sources`
and both compose files. `tests/adapters/test_source_portfolio.py` fails if any step is missing or if the
combined daily cap exceeds 950 articles.

**An analyzer:** implement `AnalysisPort` and wire it in `src/adapters/analysis/factory.py`. Business logic does not change.

**A topic:** add one row to `src/domain/topics.py` and run `python scripts/gen_frontend_topics.py`.

## API Endpoints (selected)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/news` | List articles — cursor pagination, `X-RateLimit-*` headers, tier-gated |
| POST | `/api/v1/news/search` | Hybrid semantic + keyword search, result cap by tier (Free 10 / Pro 50 / Enterprise 200) |
| GET | `/api/v1/news/trending` | Trending entities (last N hours) |
| GET | `/api/v1/news/{id}/related` | Related articles via entity overlap (Pro+) |
| GET | `/api/v1/news/{id}/sources` | Story cluster — who else is covering this story (free) |
| POST | `/api/v1/news/ask` | Evidence-grounded RAG Q&A, general or article-specific |
| GET | `/api/v1/news/export` | Raw data export, CSV or JSON (Enterprise-only) |
| GET | `/api/v1/news/sources` | Registered sources |
| POST | `/auth/register` · `/auth/login` · `/auth/logout` | Session-based auth (HttpOnly cookie) |
| POST | `/auth/resend-verification` · `/auth/verify-email` | Email verification flow |
| POST | `/auth/forgot-password` · `/auth/reset-password` | Password reset |
| POST/PATCH | `/auth/change-password` · `/auth/me` | Change password (signs out other devices, revokes API key) · display name |
| GET/POST/DELETE | `/account/api-key` | Personal `X-User-Key` API key management |
| GET/POST/PATCH/DELETE | `/subscriptions` | Newsletter / keyword-alert preferences |
| POST | `/billing/checkout` · `/billing/portal` | Stripe Checkout & billing portal |
| GET | `/admin/users` · `/admin/usage` · `/admin/sponsors` | Admin analytics, user/role & sponsor management |
| GET | `/feed.xml` | RSS/Atom feed |
| WS | `/ws/feed` | Real-time article stream (Pro+, per-user + global connection caps) |
| POST | `/news/scrape` · `/news/reindex` · `/news/reanalyze` | Maintenance (`X-API-Key`) |
| GET | `/health` · `/metrics` | Health (DB/Redpanda/ChromaDB) · Prometheus metrics |
| GET | `/docs` | Swagger UI |

**Full interactive reference:** [nexstreamnews.com/api/docs](https://nexstreamnews.com/api/docs) — every endpoint, request/response schema, and a "Try it out" button. A ready-to-import [Postman collection](docs/NexStream.postman_collection.json) covers the endpoints above with example requests.

## Environment Variables

| Variable | Description | Default / Example |
|----------|-------------|-------------------|
| `GROQ_API_KEY` | Groq API key | `gsk_xxx...` |
| `HUGGINGFACE_API_KEY` | Optional analyzer fallback (disabled if empty) | — |
| `DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` | PostgreSQL connection | `db` / `5432` / `nexstream_db` / … |
| `CHROMA_HOST` / `CHROMA_PORT` | ChromaDB connection | `chromadb` / `8000` |
| `EMBEDDER_URL` | Embedding service — the model lives there as a single copy, `app`/`worker` ask over HTTP | `http://embedder:8000` |
| `EMBEDDER_MODE` | `http` (default) or `local` (loads the model in-process; Docker-less development only) | `http` |
| `KAFKA_BOOTSTRAP_SERVERS` | Kafka-compatible broker (Redpanda) | `redpanda:29092` |
| `REDIS_URL` | Redis cache (null-cache if empty) | `redis://redis:6379/0` |
| `API_KEY` | Shared admin/maintenance key | `dev-key-change-me` |
| `SESSION_TTL_DAYS` | Session token lifetime | `30` |
| `CORS_ORIGINS` | Allowed origins | `http://localhost:3000,...` |
| `RESEND_API_KEY` | Email newsletter (console adapter if empty) | — |
| `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET` | Stripe billing (`/billing/*` returns 503 if unset) | — |
| `STRIPE_PRO_PRICE_ID` / `STRIPE_ENTERPRISE_PRICE_ID` | Stripe price IDs | — |
| `BILLING_DEV_MODE` | Skip Stripe, upgrade tiers instantly (local demo only — never in production) | `false` |
| `ADMIN_EMAILS` | Comma-separated emails bootstrapped as admin, no DB write needed | — |
| `OWNER_EMAILS` | Comma-separated emails bootstrapped as owner (Enterprise-equivalent access, never assignable via API) | — |
| `EMAIL_PROVIDER` | `auto` (SMTP if configured, else Resend, else console; production uses Resend) / `smtp` / `resend` / `console` | `auto` |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` | Transactional email via SMTP (e.g. Gmail — use an app password, not your login password) | `smtp.gmail.com` / `587` / … |
| `ENVIRONMENT` | `production` enables a startup guard that refuses to boot with an unsafe config (default API key, `CORS_ORIGINS=*`, dev billing mode, insecure cookies) | `development` |
| `EXPORT_MAX_ROWS` | Row ceiling for the raw data export endpoint | `20000` |
| `WS_MAX_CONNECTIONS_PER_USER` / `WS_MAX_TOTAL_CONNECTIONS` | `/ws/feed` per-user / global connection caps | `5` / `500` |
| `RAG_RETRIEVAL_THRESHOLD` | Minimum retrieval confidence before `/news/ask` calls the LLM at all | `0.4` |
| `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY` | Web push notifications (disabled if empty) | — |
| `SENTRY_DSN` | Backend error tracking, `app` + `worker` (no-op if empty) | — |
| `NEXT_PUBLIC_POSTHOG_KEY` | Frontend product analytics (no-op if empty) | — |
| `BACKUP_GPG_PASSPHRASE` | Encrypts backups with GPG AES256 if set (see `infra/backup/`) | — |
| `RCLONE_REMOTE` | Offsite backup upload target (e.g. `b2:my-bucket`) if set | — |

The complete list is in [`settings.py`](src/infrastructure/config/settings.py) and
[`docker-compose.prod.yml`](docker-compose.prod.yml).
