<div align="center">

# NexStream News Engine

**News from 28 Turkish and English sources, analyzed by AI and searchable by meaning**

[![Tests](https://github.com/MaviMakumba/NexStream-News-Engine/actions/workflows/tests.yml/badge.svg)](https://github.com/MaviMakumba/NexStream-News-Engine/actions/workflows/tests.yml)
[![Uptime](https://github.com/MaviMakumba/NexStream-News-Engine/actions/workflows/uptime.yml/badge.svg)](https://github.com/MaviMakumba/NexStream-News-Engine/actions/workflows/uptime.yml)
![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs)
![License](https://img.shields.io/badge/License-MIT-green)

### [nexstreamnews.com](https://nexstreamnews.com)

[English](#english) · [Türkçe](#türkçe) · [Architecture](ARCHITECTURE.md) · [Deployment](DEPLOY.md) · [API docs](https://nexstreamnews.com/api/docs) · [Security](https://nexstreamnews.com/security)

</div>

## English

NexStream collects articles every 10 minutes, tags each one with topic, sentiment, named entities and a short
summary, and serves them through a web app, a public API, RSS, e-mail and push notifications. It began as an
enterprise-architecture course project and now runs in production.

https://github.com/user-attachments/assets/74ce4ee6-1a78-40c0-8266-310e2377ca1c

### What it does

- **Search by meaning:** vector and keyword search combined, with Turkish suffix handling
- **Ask the news:** answers cite the articles they use, and the LLM is not called when no evidence is found
- **Story clusters:** who else covers a story, plus quality and source-credibility scores
- **Follow topics:** daily digest, instant keyword alerts, web push, live feed over WebSocket
- **Public API:** personal keys, Free / Pro / Enterprise limits enforced on the server, CSV and JSON export
- **Interface:** 10 themes, Turkish and English, installable on phones, tested on phone sizes and with a keyboard

| Landing, Day theme | Landing, Star Wars theme |
|---|---|
| ![Landing, Day theme](docs/screenshots/landing.png) | ![Landing, Star Wars theme](docs/screenshots/landing-starwars-theme.png) |
| **Dashboard** | **Semantic search** |
| ![Dashboard](docs/screenshots/dashboard.png) | ![Semantic search](docs/screenshots/search.png) |

### How it works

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

### Engineering highlights

- **An LLM outage cannot stop the feed.** Articles are saved first and analyzed later, eight per request, which
  fits a day of up to 950 articles into a free quota of 100 requests per model.
- **Answers need evidence.** Retrieval runs before the LLM; below a confidence threshold no call is made. Names in
  the answer are checked against the source text.
- **One embedding model, one service.** Moving it out of the API and worker cut their images from 1.55 GB to
  516 MB and startup from over a minute to about 6 seconds.
- **Boring deployments.** Reproducible images are built in CI, only changed services restart, and any of the last
  three versions can be restored with one command.
- **Traceable by design.** One request ID links the Nginx log, the application log and the security audit trail.

### Built with

| Layer | Technology |
|-------|-----------|
| Frontend | Next.js 16, React 19, TypeScript |
| API | FastAPI, PostgreSQL 15, Redis |
| Pipeline | Redpanda (Kafka-compatible), APScheduler |
| AI | Groq model pool; local multilingual embeddings in ChromaDB |
| Operations | Docker Compose, Nginx behind Cloudflare, Prometheus, Grafana, Loki |
| Delivery | GitHub Actions builds images, deploys over SSH, checks the live site from outside |

The code follows Hexagonal Architecture (Ports & Adapters). Scoring formulas, endpoints and settings are in
**[ARCHITECTURE.md](ARCHITECTURE.md)**.

### Run it locally

You need Docker and a free [Groq API key](https://console.groq.com).

```bash
git clone https://github.com/MaviMakumba/NexStream-News-Engine.git
cd NexStream-News-Engine
cp .env.example .env        # set GROQ_API_KEY
docker compose up -d
```

| Service | URL |
|---------|-----|
| Web app | http://localhost:3000 |
| API docs | http://localhost:8000/docs |
| Database UI | http://localhost:8080 |

The first articles arrive within about 10 minutes.

### Tests

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest tests                                  # 1,300+ tests, no network needed

cd frontend && npm ci && npx playwright install chromium
npm run test:unit
npm run build && npm run test:mobile                    # phone sizes, themes, keyboard, behavior
```

### Security

Please report vulnerabilities as described on the [security page](https://nexstreamnews.com/security), not in a
public issue. There is no paid bounty program.

### Contributing

Branch from `main`, use Conventional Commits (`feat:`, `fix:`, `docs:` …) and open a pull request. History is in
the [changelog](docs/CHANGELOG.md).

---

## Türkçe

NexStream her 10 dakikada bir haber toplar; her habere konu, duygu, kişi/kurum/yer etiketleri ve kısa bir özet
ekler. Haberleri web sitesi, açık API, RSS, e-posta ve bildirimlerle sunar. Kurumsal mimari dersi projesi olarak
başladı, bugün canlıda çalışıyor.

https://github.com/user-attachments/assets/a1fc5739-5060-4cec-b8d2-26f0b9fb5e50

### Neler yapıyor

- **Anlama göre arama:** vektör ve anahtar kelime araması birlikte çalışır, Türkçe ekleri tanır
- **Habere soru sorma:** cevaplar kullandığı haberleri kaynak gösterir; kanıt yoksa yapay zekaya hiç gidilmez
- **Aynı haber, farklı kaynaklar:** haberi başka kimin yazdığı, kalite ve kaynak güvenilirliği puanı
- **Takip:** günlük özet, anlık kelime uyarısı, web bildirimi, WebSocket ile canlı akış
- **Açık API:** kişisel anahtar, sunucuda uygulanan Free / Pro / Enterprise sınırları, CSV ve JSON dışa aktarma
- **Arayüz:** 10 tema, Türkçe ve İngilizce, telefona kurulabilir; telefon boyutlarında ve klavyeyle test edilir

### Öne çıkan mühendislik kararları

- **Yapay zeka dursa da haber akışı durmaz.** Haber önce kaydedilir, analiz sonradan sekizli gruplarla gelir. Böylece
  günde 950 habere kadar, model başına 100 isteklik ücretsiz kotaya sığar.
- **Kanıt yoksa cevap yok.** Önce haberler aranır; güven eşiği aşılmazsa yapay zekaya gidilmez. Cevaptaki isimler
  kaynak metinle karşılaştırılır.
- **Tek model, tek servis.** Embedding modelini ayırmak API ve worker imajlarını 1,55 GB'tan 516 MB'a, açılışı bir
  dakikadan uzun süreden yaklaşık 6 saniyeye indirdi.
- **Sıradan, güvenli deploy.** İmajlar CI'da üretilir, yalnız değişen servis yeniden başlar, son üç sürüme tek komutla
  dönülür.
- **Uçtan uca izlenebilir.** Tek istek numarası Nginx logunu, uygulama logunu ve güvenlik günlüğünü birbirine bağlar.

Akış şeması ve ekran görüntüleri yukarıdaki İngilizce bölümde.

### Yerelde çalıştırma

Docker ve ücretsiz bir [Groq API anahtarı](https://console.groq.com) gerekir.

```bash
git clone https://github.com/MaviMakumba/NexStream-News-Engine.git
cd NexStream-News-Engine
cp .env.example .env        # GROQ_API_KEY değerini gir
docker compose up -d
```

Site `http://localhost:3000`, API belgeleri `http://localhost:8000/docs` adresinde açılır. İlk haberler yaklaşık
10 dakika içinde gelir. Test komutları yukarıdaki [Tests](#tests) bölümünde.

### Belgeler

| Belge | İçerik |
|-------|--------|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Mimari, puanlama formülleri, API, ayarlar (İngilizce) |
| [DEPLOY.md](DEPLOY.md) | Sunucu kurulumu ve taşıma |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | Geliştirme tarihçesi |

Güvenlik açığı bildirimi için [güvenlik sayfasına](https://nexstreamnews.com/security) bak, herkese açık issue açma.

## License

[MIT](LICENSE)
