> **Arşiv.** CLAUDE.md'nin 24 Aralık 2026 öncesi tam hali: her kuralın "nasıl bulundu" ayrıntısı burada.

# NexStream News Engine — CLAUDE.md

Bu dosya Claude Code için proje bağlamını sağlar — GÜNCEL/canlı referans (mimari,
kararlar, durum, kurallar, komutlar, kalıcı gotcha'lar). Her session başında oku,
sonra gerekli dosyaları kendin aç.

**Kronolojik geliştirme tarihçesi (hangi sürümde ne yapıldı, hangi bug nasıl
bulunup düzeltildi, forensic "nasıl bulundu" detayları) `docs/CHANGELOG.md`'de**
— 18 Ağustos 2026'da bu dosya ~700 satıra ulaşınca, 8 Eylül 2026'da tekrar
~575 satıra (ve çok daha yoğun bir yazımla) ulaşınca oraya ayrıştırıldı.
**Kural:** CLAUDE.md sadece "şu an doğru olan / her oturumda gerekli olan"ı
tutar — bir madde geçmiş zamanlı bir olay anlatıyorsa (ne zaman, nasıl bulundu,
hangi PR) CHANGELOG'a, sadece "bundan sonra böyle yap" kuralı burada kalır.
Session başında okunması gerekmez, sadece "bu neden böyle yapılmış" sorusuna
cevap ararken aç.

**Üçüncü ayrıştırma (7 Ekim 2026, 706→~380 satır):** "YOL HARİTASI" bölümünün tam metni
(tamamlanmış maddeler + forensic detay, numaralar korunmuş) `docs/YOL-HARITASI.md`'ye
taşındı; burada yalnız AÇIK işler kaldı. Madde numarasına (örn. "roadmap #28") atıf
görürsen detayı orada ara. Bu dosya ~450 satırı aşarsa aynı kuralla tekrar ayrıştır.

---

## MİMARİ

Hexagonal (Ports & Adapters) mimari. Domain katmanı hiçbir dış bağımlılık bilmez.
Bağımlılık yönü: Adapter → Application → Domain. Tersi yasak.

Üst düzey: `src/{domain,application,adapters,infrastructure}` (hexagonal katmanlar,
+ `dependencies.py`/`main.py`), `migrations/`, `frontend/` (Next.js), `tests/`,
`infra/` (nginx/prometheus/grafana/loki/backup). Tam ağaç `ls`/`find` ile veya
dosyayı açarak görülür — burada tekrar edilmiyor.

Ağaçtan koda bakarak çıkarılamayan birkaç gerçek uyarı:
- `question_answering_port.py`'deki `QuestionAnsweringPort`, `AnalysisPort`'tan
  BİLİNÇLİ olarak AYRI (v2.6) — birleştirilmemeli.
- `web_push_port.py`'deki `WebPushPort`, var olan `NotificationPort` ile
  KARIŞTIRILMAMALI (v2.5, farklı amaç: VAPID push vs. genel bildirim).
- `POST /api/v1/news/ask` (RAG soru-cevap) bilinçli olarak SADECE v1 router'da —
  legacy router'a eklenmedi (v2.6).

---

## DOCKER SERVİSLER

### docker-compose.yml (geliştirme)

| Servis | Port | Açıklama |
|--------|------|----------|
| app | 8000 | FastAPI |
| db | — (internal) | PostgreSQL 15 |
| adminer | 8080 | DB yönetim UI |
| redpanda | — (internal) | Mesaj kuyruğu (Kafka-uyumlu, tek binary — v1.18'de Kafka+Zookeeper'ın yerine geçti) |
| worker | — | Kafka-uyumlu consumer + Groq analyzer |
| scheduler | — | 10dk'da bir scrape tetikler |
| frontend | 3000 | Next.js dashboard |
| chromadb | — (internal) | Vektör DB |
| embedder | — (internal) | SentenceTransformer modelini TEK kopya tutan servis (v2.0) — app/worker ona HTTP ile sorar |
| redis | — (internal) | Cache (opsiyonel, boşsa NullCache) |

### docker-compose.prod.yml (production)

| Servis | Port | Açıklama |
|--------|------|----------|
| nginx | 80, 443 | Reverse proxy + TLS termination |
| certbot | — | Let's Encrypt otomatik yenileme |
| app | — (internal) | FastAPI + /metrics endpoint |
| db | — (internal) | PostgreSQL 15 |
| redpanda | — (internal) | Mesaj kuyruğu (Kafka-uyumlu, tek binary — v1.18'de Kafka+Zookeeper'ın yerine geçti) |
| worker | — (internal) | Kafka-uyumlu consumer + Groq analyzer |
| scheduler | — (internal) | 10dk'da bir scrape tetikler |
| frontend | — (internal) | Next.js (nginx üzerinden) |
| chromadb | — (internal) | Vektör DB |
| embedder | — (internal) | SentenceTransformer modelini TEK kopya tutan servis (v2.0) — app/worker ona HTTP ile sorar |
| redis | — (internal) | Cache (opsiyonel, boşsa NullCache) |
| prometheus | — (monitoring) | Metric scraping, 30 gün retention |
| grafana | — (via nginx) | Dashboard + alerting |
| loki | — (monitoring) | Log aggregation |
| promtail | — (monitoring) | Docker log collector |
| backup | — (internal) | Günlük pg_dump + ChromaDB tar |

Container içi Chroma bağlantısı: `http://chromadb:8000`
Env var: `CHROMA_HOST=chromadb`, `CHROMA_PORT=8000`

**Yeni bir servis eklerken `restart: always` UNUTMA** — eklenmezse container
crash'ten kendini toparlar ama host REBOOT'unda hiç geri gelmez (normal
container-crash testleri bunu yakalamaz, sadece gerçek reboot ortaya çıkarır;
2 Eyl 2026'da certbot'ta böyle bulundu — detay CHANGELOG).

---

## KRİTİK KARARLAR VE GEREKÇELERİ

**Neden Groq?** Gemini'den taşındı. **Ücretsiz sınır MODEL BAŞINA 100 istek/gün, 200K token/gün (24 Ara 2026'da ölçüldü; eski "14.400" artık yanlış)** — hak 14,4 dakikada bir istek olarak dolar. Bu yüzden haber analizi 8'li partiyle yapılır; haber başına bir istek atan kod YAZMA. Rate limit: `Retry-After` header kullanılıyor. v1.5'ten itibaren tek prompt'ta sentiment + entities + topic çıkarılıyor. **Model: `openai/gpt-oss-20b`** (18 Ağu 2026'da `llama-3.1-8b-instant`'tan değişti — Groq o modeli tamamen kaldırdı). `reasoning_effort="low"` + `max_tokens=600` (reasoning modeli, `message.reasoning` alanı `content`'ten ayrı döner — JSON parse'ı bozmuyor). **Groq'un model listesi zamanla değişiyor/modeller kaldırılıyor** — `GET https://api.groq.com/openai/v1/models` ile periyodik kontrol faydalı; 404 + `model_not_found` görürsen model kaldırılmış demektir (rate limit/kota DEĞİL).

**Neden sentence-transformers?** Groq'un embedding API'si yok. `paraphrase-multilingual-MiniLM-L12-v2` modeli TR+EN destekler, tamamen local çalışır, API key gerektirmez. Kurulu versiyon: 3.3.1, torch: 2.10.0 (CPU wheel).

**Neden ayrı bir `embedder` servisi? (v2.0)** `app` ve `worker` modeli AYRI AYRI RAM'e yüklüyordu — t3.small'ın (1.9GB) kaldıramayacağı ~600MB'lık israf. Model artık tek bir serviste duruyor, ikisi de `HttpEmbedderAdapter` ile HTTP'den soruyor. **Domain katmanı hiç değişmedi** — mevcut `EmbeddingPort` soyutlaması aynen kullanıldı, hexagonal mimarinin karşılığını verdiği yer tam olarak burası. Yan kazanç: `app`/`worker` image'larında torch YOK (1.55GB → 516MB) ve `app` 1-2 dakika yerine ~6 saniyede healthy oluyor.

**Neden `chromadb-client`? (v2.0)** Kod yalnızca `chromadb.HttpClient` kullanıyor ama tam sunucu paketi kuruluydu (onnxruntime, tokenizers, opentelemetry, kubernetes client...). Kurulu versiyon: `chromadb-client` 1.5.5; sunucu imajı `chromadb/chroma:1.5.9` (= chroma sunucu 1.4.4). **DİKKAT:** imaj etiket numarası sunucu sürümünü YANSITMIYOR — `:1.5.5` etiketi daha ESKİ bir sunucu (1.4.1). Pin ederken `chroma --version` çıktısına bak.

**Neden ChromaDB?** Local, ücretsiz, Docker'a kolay eklenir, persistent storage destekler. `IS_PERSISTENT=TRUE` env var ile volume'a yazar.

**Neden hexagonal?** Kurs projesi — kurumsal mimari dersi için. Separation of concerns önemli. Yeni adapter eklemek domain'i bozmaz.

**Database URL:** `DATABASE_URL` env var yok. Ayrı `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` kullanılır. `src/infrastructure/config/database.py`'a bak.

**TextBlob:** Tamamen kaldırıldı. Groq ile değiştirildi. Hiçbir yerde TextBlob kullanma.

---

## MEVCUT DURUM

- **Versiyon:** v2.9 🚀 **CANLIDA: https://nexstreamnews.com** (2 Eylül 2026'da gerçek domain'e taşındı — eski `nexstreamnewsengine.duckdns.org` 13 Eyl 2026'dan beri SERTİFİKADA YOK — origin IP'yi ifşa ettiği için SAN'dan çıkarıldı, DNS kaydını duckdns.org'dan kullanıcı silecek; certbot lineage ADI hâlâ `nexstreamnewsengine.duckdns.org` (dosya yolu değişmesin diye, `certbot certificates` bunu gösterir, şaşırma). İlk canlıya çıkış: 29 Temmuz 2026. E-posta artık Resend üzerinden gidiyor (`bildirim@nexstreamnews.com`, DKIM+SPF+DMARC doğrulandı) — kişisel Gmail/SMTP artık birincil kanal DEĞİL. 2-4 Eylül'de iki ayrı deploy-kesintisi yaşandı (SSM timeout'unun host'ta zombi build süreci bırakması + nginx'in stale upstream IP'si), ikisi de kalıcı düzeltildi (detay: CHANGELOG "2 Eylül"/"3-4 Eylül"). **12 Eylül 2026 güvenlik turu (PR #126-128):** bir "güvenlik araştırmacısı" izinsiz test yapıp ücret karşılığı rapor teklif etti — A'dan Z'ye denetim yapıldı, sızıntı/zarar YOK, 6 bulgu (1 orta, 5 düşük/bilgi) aynı gün düzeltilip deploy edildi, `/security` + `security.txt` eklendi (detay: CHANGELOG "12 Eylül"). 13 Eyl: `security_events` güvenlik günlüğü + `/admin/security` + uçtan uca `request_id` (PR #135-136).
- **Test sayısı:** 1283+ backend (`pytest tests`), 120+ mobil Playwright (`cd frontend; npm run test:mobile`, bkz. KODLAMA KURALLARI), 5 frontend unit (`npm run test:unit`), hepsi yeşil; frontend `next build` temiz (React 19 + Next 16 ile, PR #93).
- **Önceki oturum (29-30 Eyl, 21.):** tek release PR #182 — yayın-tarihi sıralaması, mobil tur + CI Playwright, S1 konu kayıt defteri, S2 tazelik + 11 kaynak. Detay: CHANGELOG "29-30 Eylül".
- **Son oturum (7 Ekim 2026, 22. oturum) — hepsi CANLIDA:** Groq taşma katmanı (`gpt-oss-120b`, PR #197; sonrası ölçüm: 429/saat 43-52→≤13, nötr-fallback 3-6/saat→0); **build EC2'den CI'a taşındı (PR #199, roadmap #28 ✅, deploy ~3,5 dk)**; **RAG tam metin (PR #200)**: soru anında kanıttaki ilk 2 haberin gövdesi çekilir, soruyla en alakalı pasajlar teaser yerine LLM'e gider; **PR #201**: `used_sources` boşsa cevap metnindeki `[n]`'den kaynak listesi + `nexstream_rag_tokens_total`; **PR #202**: cevaptaki 1-2 harflik özel isim hatası (Osimhen→"Osimren") kanıttaki yazıma düzeltilir. Alt-panel modundan yol haritası kaldırıldı. **Hâlâ açık:** disk hijyeni (roadmap #31); CI `frontend` job'u Playwright indirmesinde takılabilir. AWS Free Plan 28 Ocak 2027'de biter (kredi $73,84). Detay: CHANGELOG "7 Ekim".
- **Dependabot (16 Eki 2026):** 14 PR toplu alındı. **Bilerek alınmayan:** SQLAlchemy 2.1 (`psycopg` v3 gerektirir, ayrı geçiş işi), TypeScript 7 ve Tailwind 4 (kapsam dışı). Bu üçüne ait PR'lar açık/kapalı kalabilir; yeni Dependabot PR'ı gelirse pinli paketleri (`==`) mock'lu CI'a güvenmeden gerçek ortamda doğrula.
- **Frontend:** Next.js 16 + React 19. 10 sinematik tema (varsayılan `day`), tam TR/EN i18n, PWA (manifest + service worker). Port **3000**.
- **Mesaj kuyruğu:** Redpanda (Kafka wire-protokolü konuşan tek binary, `aiokafka` client kodu değişmedi).
- **Haber kaynağı:** 28 (tam liste `registry.py`; ilk 17: TR: TRT Haber, BBC Türkçe, Hürriyet, Hürriyet Spor, Sabah, CNN Türk, Sözcü, Habertürk, HT Spor, Anadolu Ajansı, AA Ekonomi; EN: BBC Technology, BBC Sport, Guardian Tech, TechCrunch, Hacker News, The Verge).
- **PROD ARTIK GOOGLE CLOUD (24 Ara 2026):** AWS kredisi bitti, hesap otomatik kapandı; prod Google Cloud ücretsiz denemesine SIFIR veriyle taşındı (VM `nexstream`, `europe-west3-a`, e2-standard-2, 8 GB, sabit IP `34.89.131.210`). Sunucuya **SSH** ile girilir: `ssh -i ~/.ssh/nexstream_deploy ubuntu@34.89.131.210` — bu dosyadaki SSM/EC2/t3.small notları TARİHSELDİR. **Deneme 25 Mart 2027'de biter; "Upgrade / Activate full account"a BASMA** (karttan çekim başlar). Yeni sunucu kurulumu: `infra/scripts/bootstrap_server.sh`.
- **CI/CD:** main'e her push → `.github/workflows/tests.yml` testleri geçirir, imajları GHCR'a push eder, **SSH ile** prod'u redeploy eder (`deploy_images.sh`, localhost health-check). Ayarlar: `production` ortam secret'ı `DEPLOY_SSH_KEY`, `monitoring` ortam secret'ı `MONITOR_SSH_KEY` (sunucuda `restrict,command=` ile yalnız `check_server.sh` çalıştırır; ikisi de sadece main'den okunur), repo değişkenleri `DEPLOY_HOST` + `DEPLOY_KNOWN_HOSTS` (host anahtarı sabitli); `DEPLOY_HOST` boşsa deploy ve izleme ATLANIR. ARM sunucuya geçilirse `IMAGE_RUNNER=ubuntu-24.04-arm`. **Dış izleme:** `uptime.yml` 30 dk'da bir siteyi dışarıdan + sunucuyu içeriden (`check_server.sh`: health, TLS, disk, crash-loop, yedek) denetler, kırmızıysa GitHub mail atar. Her oturumda `gh pr list`'e göz at.
- **Deploy akışı (24 Ağu 2026'dan beri sabit):** main'den kısa ömürlü feature branch aç → PR → merge → (otomatik) SSH ile `git checkout main && git reset --hard origin/main` → `docker compose -f docker-compose.prod.yml up --build -d` → `docker compose -f docker-compose.prod.yml restart nginx` (upstream DNS tazelemek için, 3-4 Eyl dersi). Prod artık doğrudan `main`'den deploy oluyor, ayrı bir deploy dalı YOK. **Branch hijyeni (16 Eki 2026):** repo ayarı `delete_branch_on_merge=true` (PR merge/kapanınca uzak dal otomatik silinir), yerelde `fetch.prune=true`. Squash merge kullanıldığı için `git branch --merged` merge'lü dalları GÖSTERMEZ — durumu `gh pr list --state all --json headRefName,state` ile bak, yerel dalı `git branch -D` ile sil. Kalıcı dal yalnız `main`; açık dal = açık PR.
- **Hedef:** Proje ŞİMDİLİK bilinçli olarak portfolyo olarak kalıyor (24 Ağu 2026 kararı — gerçek ürüne dönüştürme AWS kredisi tükenmeden önce tekrar gözden geçirilecek). Tek VPS mimarisi bilinçli korunuyor (çoklu-bölge/HA yatırımı YOK).
- **Kısıt — bütçe GERÇEKTEN $0/ay:** Google Cloud deneme kredisi ₺15.203, **25 Mart 2027'de biter** (hangisi önce gelirse; sonra kaynaklar durur, 30 gün sonra silinir). Kredi kullanımı %25/50/80/95'te mail atan bütçe uyarısı kurulu. Mart başında karar gerekir: Hetzner (~$9-10/ay) ya da başka ücretsiz seçenek. Oracle A1 (24 Ara: 3 AD'de de yer yok) ve Azure for Students (doğrulama reddedildi) denendi. RAM darsa ilk kapatılacaklar: Prometheus/Grafana/Loki/Promtail → Redis → backup.

---

## YOL HARİTASI (yalnız AÇIK işler)

**Madde numaraları, tamamlananların tam kronolojik metni ve tüm forensic detay `docs/YOL-HARITASI.md`'de**
(18 Eki 2026'ya kadar bu bölüm ~350 satıra şişmişti, 7 Eki 2026'da oraya taşındı). Burada sadece bekleyen
iş + tek satır neden/sonraki adım var; bir madde bitince buradan sil, arşivde ✅ işaretle.

0. **📋 HER OTURUM BAŞINDA `docs/DURUM-DEGERLENDIRMESI.md`'nin EN ALTTAKİ güncel tablosunu kullanıcıyla gözden geçir**
   (eski tablolar silinmez, her oturum sonu altına yeni güncelleme eklenir; tamamlananı orada işaretle).
   Özet (7 Eki 2026):
   - 🔴 **Sunucu/bütçe kararı** — Google Cloud denemesi **25 Mart 2027'de biter**; Mart başında taşınma hedefi seçilmeli (`bootstrap_server.sh` + `DEPLOY_HOST` değişikliği yeterli).
   - 🔴 **R2 offsite yedek** — kullanıcı CF'de bucket `nexstream-backups` + bucket-scope Object R/W token açıp verecek.
   - 🔴 **Yedekten geri yükleme testi** — hiç yapılmadı (Hetzner taşımasıyla birleştir).
   - 🟠 **PR #198** (test geçerliliği/mutasyon denetimi) merge bekliyor; **Dependabot #188-#196** triyaj (Tailwind 4 / TS 7 hâlâ kapsam dışı).
   - 🟡 **#31 Disk/log hijyeni (onay bekliyor):** build cache 16,8 GB sil; `nexstream_loki` container logu 908 MB, rotasyon yok → yalnız Loki'ye `max-size`/`log_level: warn` PR'ı (tüm servislere birden rotasyon KOYMA: 16 container recreate, t3.small riski); nginx logu (62 MB) sonra.
   - 🟡 **CI `frontend` job'u** "Install Playwright Chromium"da asılabiliyor (7 Eki: 44 dk) → `gh run cancel` + `gh run rerun`; kalıcı: adıma `timeout-minutes` / Chromium önbelleği (ayrı PR).
   - 🟡 **#202 isim düzeltmesinin canlı doğrulaması** yapılmadı (aynı soruyu 5-6 kez sor, `nexstream_rag_name_corrections_total`a bak). Sorgu genişletici 120b token'ı hâlâ ÖLÇÜLMÜYOR; RAG ≈2K token/soru ≈ 24 soru/gün.
   - 🟡 **#26 `/contact` maili spam'e düşüyor** — teşhis için kullanıcı Gmail "Orijinali göster" `Authentication-Results` satırını paylaşacak.
   - 🟢 Launch/AdSense/Product Hunt (`docs/launch/`), #18 ingest-anı tam metin (RAG'ın soru-anı çekmesi #200 ile ayrı ve CANLI), #3 özel kaynak, #2 Stripe, #14 clickbait özet — ertelendi/düşük öncelik.
   - **İçerik/tazelik/çok dillilik (B+D, kullanıcı onaylı spec):** S1 ✅ S2 ✅ · **sıradaki S3** (raf ömrü `shelf_life`→`expires_at`, feed filtresi, aciliyet-farkındalıklı arama/RAG) → **S4** (iki dilli başlık/özet, `lang` API) → **S5** (çapraz dilli arama/RAG) · S6 İPTAL · sonra **C** (filtre/liste UI yenilemesi, mobil-önce). Planlar: `docs/superpowers/plans/`.

### Kasıtlı Kapsam Dışı (fayda/maliyet uygun değil)
K8s/Helm, Qdrant migration, CQRS, NTV Playwright scraper, Twitter/X entegrasyonu,
custom (Stripe dışı) billing portalı, App Store/Play Store (sadece PWA)

---

## PRODUCTION DEPLOYMENT NOTLARI (v1.6+)

### İlk deployment adımları
1. VPS'e (DigitalOcean/Hetzner/Oracle Free) Docker + Docker Compose kurulur
2. `.env` dosyası production değerlerle oluşturulur (`API_KEY`, `GRAFANA_PASSWORD` güçlü değerler)
3. SSL sertifikası: `infra/nginx/ssl/` dizinine self-signed cert koy, sonra certbot ile değiştir
4. `docker-compose -f docker-compose.prod.yml up -d`
5. Certbot ilk çalıştırma: `docker-compose -f docker-compose.prod.yml exec certbot certbot certonly --webroot -w /var/www/certbot -d your-domain.com`

### Gözlemlenebilirlik
- Grafana: `https://your-domain/grafana/` (admin/nexstream varsayılan)
- Pre-provisioned datasources: Prometheus + Loki
- NexStream dashboard: request latency, articles/min, Groq latency/rate limits, search latency
- Worker logları: Grafana → Explore → Loki → `{service="worker"}`

### Backup
- Günlük 03:00 UTC: PostgreSQL pg_dump + ChromaDB tar
- `/backups` volume'unda 7 gün retention
- Manuel tetikleme: `docker exec nexstream_backup /usr/local/bin/backup.sh`

---

## KODLAMA KURALLARI

- Port isimleri: `*Port` (AnalysisPort, EmbeddingPort)
- Adapter isimleri: açıklayıcı (`GroqAnalyzer`, `SentenceTransformerEmbedder`)
- Import sırası: stdlib → third party → local (src.*)
- **v1.2 ve öncesi:** env var'lar `os.getenv()` ile okunuyor — `src/infrastructure/config/database.py`'a bak
- **v1.3'ten itibaren:** `from src.infrastructure.config.settings import settings` kullan (Pydantic Settings)
- Exception'ları yut, logla, fallback dön — servis çökmemeli
- Test'lerde gerçek API çağrısı yok, her şey mock
- **i18n/dil dallanması:** `if language == "TR" else "..."` gibi if/else zincirleri YASAK (SOLID Open/Closed ihlali — yeni dil eklemek her seferinde koda dokunmayı gerektirir). Bunun yerine sözlük tabanlı lookup kullan: `_STRINGS: dict[str, dict[str, str]]` + `_t(language, key)` (bkz. `email_adapter.py`, frontend'de zaten `lib/i18n.ts::UI[lang]`). Yeni dil = yeni bir dict bloğu, mevcut fonksiyonlara dokunulmaz. Bu sadece dil için değil, "duruma göre metin/davranış seç" ihtiyacı olan HER yeni kod için varsayılan yaklaşım.
- **Yeni bir UI/bileşen eklerken mobil/responsive kontrolü SONRAKİ bir iş DEĞİL, teslimatın parçası** (kullanıcı isteği, 18 Eylül 2026) — `body`'de global `overflow-x: hidden` (globals.css) var: taşan bir yatay `flex` satırı (tab bar, link listesi, pill/chip grubu) sayfayı kaydırılabilir yapmaz, içeriği SESSİZCE KIRPAR — kullanıcı görmez, hata da fırlamaz (bkz. BİLİNEN NOTLAR). Her yeni yatay `display:flex` satırına `flexWrap:"wrap"` ya da kendi `overflowX:"auto"`'sunu ekle; keyfi uzunlukta metin taşıyan chip/pill'e maxWidth+ellipsis koy (bkz. `NewsCard.tsx` entity chip deseni). Değişiklik sonrası mobil genişlikte (375-390px) gerçekten kontrol et. **29 Eylül 2026'dan beri bu kontrol OTOMATİK:** `cd frontend; npm run build; $env:PW_CHROME="<chrome.exe>"; npm run test:mobile` (backend'siz, 120 test; kurallar `e2e/audit-lib.ts`; CI `frontend` job'unda da koşar). Yeni sayfa eklersen `e2e/mobile-usability.spec.ts` içindeki `GUEST`/`AUTHED` listesine ekle, gerekli API cevabını `e2e/mock-api.ts`'e yaz. Yeni yatay flex/grid'de `minmax(Npx,1fr)` yazma → `minmax(min(Npx,100%),1fr)`; küçük link/butona dokunmatikte `className="tap"`; `100vh` yerine `100dvh` (`.chat-shell` deseni).

---

## ÇALIŞMA KOMUTLARI

```powershell
# Test
venv\Scripts\python.exe -m pytest tests/ -v

# Belirli test dosyası
venv\Scripts\python.exe -m pytest tests/adapters/test_groq_analyzer.py -v

# Frontend (Node v24 host'ta kurulu — PATH yenilenmediyse tam yol gerekebilir)
cd frontend; npm install        # ilk kez / bağımlılık değiştiyse
cd frontend; npm run dev        # http://localhost:3000 (hot reload)
cd frontend; npm run build      # tip kontrolü + prod build doğrulama (DEĞİŞİKLİK SONRASI ÇALIŞTIR)

# Temiz aç/kapa (v1.18'de Redpanda'ya geçildi — tek container, iki-katmanlı
# zookeeper→kafka başlangıç bağımlılığı kalktı, ama yine de temiz aç/kapa iyi pratik)
docker compose down
docker compose up -d

# Docker — kod değiştiyse (volume mount sayesinde build GEREKMEZ)
docker-compose restart worker
docker-compose restart app
docker-compose restart frontend

# Docker — ilk çalıştırma veya requirements/Dockerfile değiştiyse (SADECE bu durumda build)
docker-compose up --build -d

# Docker — sıfırdan (DB + ChromaDB silinir)
docker-compose down -v && docker-compose up --build -d

# Docker — gereksiz image/cache temizliği (buildx cache'i builder prune TEMİZLEMEZ, ayrı komut şart)
docker builder prune -f && docker buildx prune -af && docker volume prune -f

# Loglar
docker logs nexstream_worker --tail 30
docker logs nexstream_chromadb --tail 20
```

**Operasyonel notlar:** `docker compose up -d` ilk çalıştırmada bazen "kafka is unhealthy" diyip çıkabilir — kafka aslında sağlıklıdır, komutu tekrar çalıştırmak yeterli (tek seferlik healthcheck zamanlama yarışı). App container restart sonrası SentenceTransformer modeli sıfırdan yüklendiği için `/health` 200 dönene kadar ~1-2 dakika sürer; canlı test yapıyorsan tek istekle değil polling ile bekle.

**⚠️ `npm run build`'i frontend container ÇALIŞIRKEN host'ta ÇALIŞTIRMA:** `docker-compose.yml` frontend'i `.:/app` volume ile mount ediyor ve container içinde `npm run dev` koşuyor. Host'ta `npm run build` çalıştırmak paylaşılan `.next` klasörünü PROD çıktısıyla eziyor → dev server'ın beklediği chunk dosyaları kaybolur, sayfa HTML 200 döner ama TÜM CSS/JS 404 verir. **Kurtarma:** `docker compose stop frontend` → `rm -rf frontend/.next` → `docker compose start frontend` → tarayıcıda Ctrl+Shift+R. Tip kontrolü gerekiyorsa ya önce container'ı durdur ya da `npx tsc --noEmit` kullan (`.next`'e dokunmaz). Container çalışmıyorsa host'ta build sorunsuz, ama sonrasında `rm -rf frontend/.next` ile prod build kalıntısını temizle (bir sonraki `docker compose up frontend` dev server'ıyla çakışmasın).

**Docker build — pip hash hatası ve uzun build süresi:** `Dockerfile`/`Dockerfile.light`'ta `RUN --mount=type=cache,target=/root/.cache/pip pip install --retries 10 --timeout 120 -r requirements.txt` kullanılıyor (BuildKit cache mount + retry). `--no-cache-dir` ya da tam temiz build denemek `THESE PACKAGES DO NOT MATCH THE HASHES` hatasını (indirme bozulması, hash sorunu DEĞİL) BÜYÜTÜR — her seferinde farklı pakette patlar. Wheel'ler image katmanına girmez ama build'ler arasında saklanır.

**Telefondan/başka cihazdan (aynı hotspot/LAN) erişim:** `.env`'e geçici `NEXT_PUBLIC_API_URL=http://<LAN-IP>:8000` + `CORS_ORIGINS`'e `<LAN-IP>:3000` eklenip `docker compose up -d app frontend` ile uygulanır (Windows "Public" ağ profili gelen bağlantıları engeller — admin PowerShell'de `New-NetFirewallRule` gerekir). **İş bitince mutlaka geri al** — Public profildeki kalıcı bir güvenlik açığı.

---

## BİLİNEN NOTLAR

- **Tanıtım videosu `promo/` (Remotion, 21 Eki 2026):** ana sayfa `#tanitim` (`components/PromoVideo.tsx`) + README; videolar `frontend/public/promo/*-v1.*`. Arayüz belirgin değişince video eskir → yeniden üretim `promo/README.md` (capture → render ~25 dk), sonra dosya adındaki sürümü artır (`PromoVideo.tsx::VERSION`, Cloudflare önbelleği). Playwright'ta `fullPage: true` dokunmatik emülasyonu düşürür (mobilde ~110 px kayma) — uzun sayfayı görünümü büyüterek çek.

Her madde tek bir kalıcı kural — "ne zaman/nasıl bulundu" forensic detayı
`docs/CHANGELOG.md`'de (tarihe göre aranabilir).

- **SSM/CI'ın "Failed"/timeout raporlaması, host'taki alttaki process'in de
  öldüğü anlamına GELMEZ** (özellikle `docker buildx`/BuildKit gibi arka
  planda devam eden async işlerde) — kesilen bir `docker compose up --build`
  host'ta zombi süreç bırakıp kaynak tüketip 504'e yol açabilir. Kaynak
  kısıtlı bir makinede build ARG'ı değiştiren bir deploy'dan sonra
  `uptime`/`free -h` ile MUTLAKA doğrula, sadece CI'ın yeşil/kırmızısına
  güvenme. Kurtarma bounded bir "kill PID" değil `aws ec2 reboot-instances`.
- **`git checkout main` sonrası (PR merge/deploy izleme bitince) yeni bir
  istek gelirse, kod değişikliğine başlamadan ÖNCE `git branch
  --show-current`'ı reflekse çevir** — "main'deyim" hissi ile "main'e commit
  atmak güvenli" hissi karışabiliyor, birden fazla kez yaşandı.
- **Bir worker/consumer N işi SIRAYLA ve HER BİRİNİ TAMAMEN bitirerek
  işliyorsa, biri yavaşlarsa (rate limit/ağ) diğerleri süresiz aç
  kalabilir** — yeni böyle bir desen eklerken kalem başına üst sınır düşün
  (bkz. `worker_max_new_articles_per_run`, `NewsService.
  update_news_from_source(..., max_new_articles=...)`).
- **Groq'un TPM ve TPD limitleri BAĞIMSIZ havuzlar** — biri için proaktif
  throttle eklemek diğerini çözmez; hangi limitin gerçekten bağlayıcı
  olduğunu ölçmeden varsayma. Ayrıca Groq'un rate limit'i "günlük kota" gibi
  görünse de aslında sürekli dolan bir **leaky bucket** (kanıt: `x-
  ratelimit-reset-requests` istek başına tam 86.4s artıyor) — toplam
  tüketim rahat olsa bile BURST halinde istek atmak kovayı boşaltıp
  dakikalarca 429'a yol açar. Tek doğruluk kaynağı: `groq_request_
  interval_seconds`.
- **TPD/token maliyeti tahminini SSM/log analizine hiç dokunmadan (statik
  prompt-uzunluğu hesabıyla) canlı ölçümle çapraz doğrulamak mümkün** —
  hangi lever'ın gerçek kazanç vereceğine dair güvenilir bir ön cevap verir.
  Bir kırpma/limit lever'ının etkisi olup olmadığını, o alanın GERÇEKTE ne
  kadar dolu olduğuna bakmadan varsayma (`text[:1000]` örneği: RSS teaser'ı
  zaten 30-80 kelime, kırpma sınırının çok altında).
- **Yeni bir router/endpoint'te 3. parti bir entegrasyonu (email/Sentry/
  PostHog gibi) tek bir DI noktasında (`get_email_adapter` gibi) mock'lamak
  kırılgan** — bir sonraki endpoint aynı hatayı tekrarlayabilir. Ağ
  SINIRININ kendisini (`smtplib.SMTP`, `requests.post`, `sentry_sdk.init`)
  autouse bir fixture'la kapatmak (bkz. `tests/conftest.py`) daha sağlam.
- **Türkçe "yanlış dost" kök çakışması** (örn. "altın" kökü "alt+ında/ki"
  çekimleriyle harf düzeyinde çakışıyor, `\b`-anchor tek başına yetmiyor) —
  kök→bilinen-çakışan-TAM-KELİME sözlüğü gerekiyor (bkz.
  `subscriber_matching.py::_FALSE_FRIEND_WORDS`). Yeni bir keyword-eşleştirme
  şikayeti gelirse bu sınıfı kontrol et — arama tarafı (`news_service.
  _stem_tr`) AYNI riski taşıyor ama henüz düzeltilmedi.
- **`frontend/lib/api.ts`'teki TÜM `/api/v1/*` çağrıları (`${BASE}/api/v1/
  ...`) nginx'in dedicated `/api/v1/` bloğunu HİÇ kullanmıyor, şans eseri
  çalışıyor** (prod'da `NEXT_PUBLIC_API_URL=/api`, gerçekte istek `/api/api/
  v1/...`'e gidip nginx'in genel `/api/` bloğuna düşüyor, tesadüfen doğru
  yere iniyor). Henüz düzeltilmedi — ya `api.ts`'teki v1 çağrılarını
  `${BASE}/v1/...`'e çevir ya da nginx `/api/v1/` bloğunu güncelle.
- **Site 8 Eyl 2026'dan beri Cloudflare proxy'sinin arkasında** — nginx `set_real_ip_from`+`real_ip_header CF-Connecting-IP` ile Cloudflare'in edge IP'lerini güvenilir sayıp gerçek ziyaretçi IP'sini okuyor (bkz. `infra/nginx/nginx.conf`). Bu YOKSA `$remote_addr` TÜM ziyaretçiler için Cloudflare'in birkaç edge IP'sine düşer — `limit_req_zone`'lar (rate limiting) ve app'e giden `X-Real-IP` (slowapi'nin dayandığı) "ziyaretçi başına" değil "Cloudflare node başına" işlemeye başlar. Cloudflare'in IP aralığı nadiren değişir ama değişirse `nginx.conf`'taki liste `cloudflare.com/ips-v4`+`ips-v6`'dan güncellenmeli.
- **CI/CD'nin kendi sağlık kontrolü, Cloudflare/WAF arkasındaki public domain'e DIŞARIDAN atılmaz** — genel amaçlı CI runner'ları (GitHub Actions, datacenter IP) Cloudflare'in Managed Challenge'ını (`cf-mitigated: challenge`, User-Agent'tan bağımsız, saf IP-reputation bazlı) tetikleyip hep 403 alır; bu User-Agent değiştirerek ÇÖZÜLEMEZ (AA scraper fix'inden farklı sınıf bir sorun). Health-check aynı SSM/SSH oturumunda sunucunun KENDİ `localhost`'undan yapılmalı (bkz. `infra/scripts/wait_for_health.sh`). Detay: CHANGELOG "PR #110-120".
- **18 Eylül 2026 — admin sekme çubuğu (`/admin/layout.tsx`) + anasayfa footer linkleri (`page.tsx`) + `TrendingPills` mobilde taşıyordu, aynı kök nedenden** (yukarıdaki KODLAMA KURALLARI'ndaki `overflow-x: hidden` kırpma deseni): admin panelde İletişim/Güvenlik sekmeleri fiilen DOKUNULAMAZ haldeydi (kullanıcı bulgusu). Fix: sekme çubuğu kendi `overflowX:auto`'suna kavuştu, footer + TrendingPills `flexWrap`/maxWidth aldı. Yeni bir yatay satır eklerken bunu tekrar keşfetme.
- **Haber alımı ile analiz AYRI (24 Ara 2026):** haber LLM'siz hemen kaydedilir (`entities IS NULL` = analiz bekliyor), `kafka_consumer.analysis_loop` 8'li partilerle tamamlar. `entities` kolonu `JSON(none_as_null=True)` olmak ZORUNDA. Kapasite testi: `test_worst_day_fits_the_free_quota` (950 haber/gün ≤ 200 istek).
- **Prod `--root-path /api` ile koşar:** `request.url.path` "/api" önekini İÇERİR; yol kontrolünde `main.app_path(request)` kullan. Günlük kota yalnız `X-User-Key` isteklerine uygulanır (kullanıcı kararı).
- **Mail linkleri `FRONTEND_URL`'den türer;** app, worker ve scheduler'a geçirilmesi zorunlu, localhost ise prod açılmaz.
- **Backend hata metnini kullanıcıya ham gösterme:** `frontend/lib/errors.ts::errorText(err, lang, yedek)`.
- **Bazı RSS sunucuları tarayıcı kimliğini bulut IP'sinden reddeder** (Guardian, CoinDesk) → scraper'da `_USER_AGENT = FEED_READER_USER_AGENT`; AA ise tersine tarayıcı kimliği ister.
- Scraper limit: 25 haber/kaynak/çalışma
- DB duplicate kontrolü var — aynı URL tekrar kaydedilmez
- ChromaDB 1.5.5 kurulu (0.5.23 uvicorn conflict veriyordu)
- `docker-compose down -v` sonrası ChromaDB da sıfırlanır
- Dashboard sidebar kaldırıldı, tüm kontroller üst bar'da
- `prometheus-fastapi-instrumentator` app'e eklendi, `/metrics` endpoint Prometheus format döndürür
- `docker-compose.prod.yml` production için, `docker-compose.yml` dev için kullanılır
- `infra/nginx/nginx.dev.conf` SSL olmadan local test için (nginx.conf SSL gerektirir)
- Worker sıralı işleme: `asyncio.create_task` → `await` + throttle, Groq rate limit patlamasını önler
- Ölü besleme worker'ı çökertmez (scraper exception'ı yutar, [] döner)
- **v1.8 cloud fallback:** `HUGGINGFACE_API_KEY` boşsa fallback devre dışı. Analyzer `factory.build_analyzer()` ile kurulur, `GroqAnalyzer()` doğrudan çağrılmaz. `FallbackAnalyzer.analyze_text` asla fırlatmaz (nötr fallback)
- **v1.8 related:** ilişki grafı ayrı tablo değil, on-the-fly entity overlap (son 500 entity'li haber taranır)
- **v1.8 skorlama:** `quality_score`+`credibility_score`+`corroboration_count` ingest'te `service._enrich_metadata` ile set edilir; saf hesap `domain/scoring/`'de
- **v1.8/v1.9 migration'lar:** `migrations/v1_8_quality_credibility.sql`, `migrations/v1_9_users_sessions_usage_sponsor.sql` — dev'de `create_all` otomatik ekler, prod'da elle çalıştırılmalı
- **v1.9 auth (v1.12'de cookie'ye taşındı):** kimlik birincil olarak HttpOnly `nxs_session` cookie'si; `X-Session-Token` header sadece SSR/test fallback'i. bcrypt direkt kullanılıyor (passlib yerine — 5.x uyumsuzluğu)
- **Dev'de session cookie gotcha:** `session_cookie_secure` varsayılanı `True` — `SESSION_COOKIE_SECURE=false` eklenmezse cookie local HTTP dev'de tarayıcıya hiç gitmez. Dev compose'a zaten eklendi, yeni bir varyant açarsan unutma.
- **v1.9 tier:** `check_tier_limit` dependency v1 router'da, Free=100/gün, Pro=2000/gün, Enterprise=sınırsız
- **v1.9 billing:** Stripe yapılandırılmazsa `/billing/*` → 503. Webhook `stripe-signature` doğrulaması yapılır
- **Tailwind responsive class + inline style çakışması:** `hidden md:flex` gibi responsive display class'ı olan bir elemente inline style'a ASLA `display` ekleme — inline style class'ı ezer, `md:hidden` çalışmamış gibi görünür. Açık/kapalı mobil panellerde ayrıca `matchMedia("(min-width: 768px)")` ile ekran büyüyünce state'i otomatik kapatan bir effect ekle.
- **v1.10 tema/i18n:** Renk token'ları `globals.css`'te `[data-theme="<id>"]`, TÜM string `lib/i18n.ts`'te (`UI[lang]`) — sayfaya hardcoded metin YAZMA. Trending API alanı `name` (eskiden `entity` bekleniyordu, boş isim bug'ıydı).
- **v1.10 kafka dayanıklılığı:** kafka/zookeeper/chromadb'ye `restart: unless-stopped`. `KafkaPublisherAdapter.start()` retry'lı. Temiz aç/kapa: `docker compose down` → `up -d`.
- **v1.10 node lokal:** Node v24 host'ta. Docker `Dockerfile.dev` `npm run dev` (SWC) tam tip kontrolü YAPMAZ — tip hataları sadece `next build`'te görünür.
- **v1.11 admin yetkisi:** `require_admin`/`require_moderator` X-API-Key VEYA rol tabanlı kullanıcı oturumu kabul eder. **`get_current_user` (zorunlu) X-API-Key'i ASLA çözmez** — yeni bir admin-yazma endpoint'i eklerken handler'da `actor: Optional[User] = Depends(get_optional_user)` deseni kullan (`get_current_user` değil), yoksa router X-API-Key'i kabul etse bile handler 401 verir.
- **v1.11 kullanıcı API key:** `nxs_` önekli, `/account/api-key` ile yönetilir, `X-User-Key` header'ı ile. Session ile aynı anda gelirse session kazanır.
- **slowapi + çoklu worker gotcha'sı:** prod `--workers 2` — `storage_uri` (Redis) set edilmezse her worker kendi in-memory sayacını tutar, limit fiilen ~2 katına gevşer. `REDIS_URL` prod'dan kaldırılırsa rate limit SESSİZCE gevşer, hata vermez.
- **Prod deploy öncesi kontrol listesi:** `FRONTEND_URL`, `RESEND_API_KEY`/`EMAIL_FROM`, `ENVIRONMENT=production`, `API_KEY` (rastgele), `CORS_ORIGINS` (gerçek domain, `*` DEĞİL), `GRAFANA_PASSWORD` (compose `:?` ile zorunlu), `SESSION_COOKIE_SECURE=true` — ilk dördü zayıf/eksikse `_reject_unsafe_production_config` uygulamayı açılışta ÖLDÜRÜR (kasıtlı).
- **`ENVIRONMENT=production` guard'ı "hepsi ya da hiçbiri" uygulanır** — worker/scheduler gibi HTTP'siz bir servise bu env var'ı eklersen, guard'ın kontrol ettiği `API_KEY`/`CORS_ORIGINS`/`SESSION_COOKIE_SECURE`/`BILLING_DEV_MODE`'un HEPSİNİ o serviste de gerçek değerleriyle geçirmen gerekir (servisin bunları kullanıp kullanmaması ÖNEMLİ DEĞİL, guard'a görünür olmaları yeterli) — yoksa `Settings()` import anında patlar, container crash-loop'a girer. Deploy sonrası `docker inspect --format '{{.State.Status}}'`/`RestartCount` ile doğrula, sadece `/api/health`'e bakma (app sağlıklı görünürken worker sessizce çökebiliyor).
- **Yerel `.env`'e gerçek bir 3. parti anahtarı (Sentry DSN vb.) eklemeden önce test suite'in onu GERÇEKTEN mock'ladığından emin ol** — "zaten hep boştu, hiç test edilmedi" bir varsayım, garanti değil (bkz. `tests/conftest.py`'deki autouse fixture'lar).
- **`OWNER_EMAILS`/`ADMIN_EMAILS` prod'da BOŞ kalmalı (24 Ara 2026):** `has_owner_role` e-posta DOĞRULANMADAN yetki verir; boş DB'de o adresi ilk kaydeden kişi owner olur (sahip adresi public git geçmişinde). Owner rolü: kaydol → maili doğrula → DB'de `role='owner'`.
- **Yeni bir `DELETE`/`PATCH` endpoint'i body'den bir ID/endpoint/anahtar alıp bir kaynağı hedefliyorsa, o kaynağın `current_user`'a ait olduğunu SORGULAYARAK doğrula** (IDOR varsayılan risk) — sadece "girdi doğru formatta mı" yeterli değil.
- **Senkron/kullanıcı-yüzlü bir HTTP isteğinde çalışan bir LLM adapter'ı, arka plan worker'ının 429/Retry-After bekleme desenini (dakikalarca `time.sleep`) KOPYALAMAMALI** — interaktif yolda 429'da fail-fast (hemen hata döndür), worker/background'da sabırla bekle. Var olan bir adapter'ı kopyalarken çağrıldığı bağlamı da sorgula.
- **Groq'un günlük (TPD) token kotası MODEL BAŞINA ayrı bir havuz** — paylaşılan tek bir sayaç DEĞİL. Yeni bir LLM-tüketen özellik eklerken worker'ın modeliyle (`gpt-oss-20b`) AYNI modeli paylaşıp paylaşmadığını kontrol et, paylaşıyorsa aynı tıkanıklığı miras alır (RAG/query-expansion bu yüzden `gpt-oss-120b`'ye taşındı).
- **nginx container'ında log dosyaları gerçek dosya değil `/dev/stdout`/`/dev/stderr` symlink'i** — `docker exec nginx wc -l ...` SONSUZA kadar asılı kalır. Doğru yol: `docker logs <container>`.
- **Playwright'ın Chromium indirmesi bu ortamda güvenilmez/çok yavaş** (~200KB/s, sık sık timeout) — "exit code 0" indirmenin bittiği anlamına gelmez. Zaman kısıtlıysa canlı tarayıcı doğrulamasından vazgeç, kod incelemesi + build/curl smoke-test'e güven, kullanıcıya açıkça söyle.
- **Bash `git commit -m` mesajında backtick KULLANMA** — shell komut ikamesi sanıp çalıştırır, mesajdan o parça sessizce silinir. Tek tırnak kullan.
- **Dependabot birbirine bağımlı (peer dependency) paketleri bazen YANLIŞ ayrı PR'lara böler** — bir bump PR'ı "peer dependency" hatasıyla kırıksa, yakın bir kardeş paket için ayrı bir PR olup olmadığını kontrol et, elle birleştirmek gerekebilir.
- **Bir Dependabot "majör bump" PR'ının gerçek riskini değerlendirmeden önce `requirements.txt`'te o paketin PİNLİ mi (`==`) yoksa ARALIKLI mı (`>=`) olduğuna bak** — aralıklıysa (`bcrypt>=4.0.0`, `redis>=5.0.0` gibi) her fresh install zaten en son sürümü çekiyordur, PR sadece dokümante edilen alt sınırı gerçeğe eşitler, FONKSİYONEL DEĞİŞİKLİK YOKTUR (10 Eylül 2026'da redis 5→8/bcrypt 4→5 böyle çıktı). Gerçek riski taşıyan sadece pinli paketlerdir (`sentence-transformers==3.3.1` gibi) — onlar için mock'lu CI'a güvenme, gerçek kod yoluyla (örn. gerçek model/gerçek hash) doğrula.
- **Çok sayıda bağımsız Dependabot PR'ını tek deploy'da birleştirirken** her dalı `git merge origin/<dal>` ile ayrı ayrı uygula (aynı satırı değiştiren ardışık bump'larda küçük conflict'ler çıkar, elle çöz) — frontend `package-lock.json` için ise dalları merge ETME, hedef versiyonları `npm install <pkg>@<version>` ile TEK SEFERDE kur (çok-yönlü lockfile merge conflict'inden kaçınır).
- **Roadmap maddesini "sıradaki oturumun İLK işi" diye not düşüp session'ı bitirmek, o işin GERÇEKTEN yapıldığını garanti etmez** — aynı gün başka bir dalda yapılmış olabilir. Başlamadan önce `git log --oneline -S"<anahtar kelime>"` ile doğrula.
- **`docker compose up --build -d` sırasında (özellikle birden fazla image aynı anda rebuild olunca) t3.small'in 1.9GB RAM'i yetersiz kalabiliyor** — `nexstream_embedder` (ML modelini RAM'de tutan servis) ilk kurban oluyor (`OOMKilled=true`, 10 Eylül 2026'da canlıda gözlemlendi). `restart: always` sayesinde birkaç dakikada kendi kendine toparlanıyor ama deploy sonrası SADECE `Up`/`healthy` durumuna değil `docker inspect <container> --format '{{.State.OOMKilled}}'`e de bak.
- **11 Eylül 2026 — bu OOM riski BÜYÜYÜP ÜÇ KEZ instance'ı TAMAMEN tıkadı** (SSM Agent bile "Undeliverable"/"Delayed" döndü, sadece embedder değil TÜM sistem — site 3 kez tamamen erişilemez oldu, 3 `aws ec2 reboot-instances` gerekti). Tetikleyici: art arda birden fazla main merge'i (kısa aralıklarla, hatta CONCURRENCY LOCK varken bile TEK BAŞINA bir deploy). **Reboot CPU credit'i DOLDURMAZ** — sadece o anki donmuş process state'ini temizler, kök nedeni çözmez. Ara-önlem (build+health-check penceresinde Prometheus/Grafana/Loki/Promtail'i geçici durdurmak, PR #124) yeterli göründü ama garanti değil — gerçek kalıcı çözüm build'i EC2 dışına taşımak (bkz. YOL HARİTASI madde 28). Deploy sonrası site'ın gerçekten dış dünyadan erişilebildiğini (`curl` timeout DEĞİL) doğrulamadan "deploy başarılı" deme — GitHub Actions'ın "Success" demesi bile SSM komutunun tamamlandığı anlamına gelir, reboot ARADA gerçekleşmişse container'lar ESKİ image'da kalmış olabilir (`docker exec <container> grep <yeni-kod-izi> <dosya>` ile doğrula).
- **"Güvenlik araştırmacısı" / beg-bounty maili gelirse (12 Eyl 2026'da yaşandı):** panik yok, önce nginx logunda (`docker logs nexstream_nginx --since 336h`) `/api/auth/login` 401/429 yığını, `/api/docs` referer'lı denemeler, negatif ID'ler, `source=%27` gibi SQLi tırnakları ve `/api/subscriptions/` POST'larıyla IP'yi bul; DB'de o IP'nin açtığı hesapları (`users.created_at` nginx zaman damgasıyla birebir eşleşir) ve `contact_messages`'ı kontrol et. Mail kalıbı: detay yok + aciliyet + "daha önce yazmıştım" (form boşsa yalan) + "teslim sürecini netleştirelim" (=ücret). Cevap: ödül programı yok (`/security`), rapor gönderirse değerlendirilir, pazarlığa girilmez. Repo PUBLIC olduğu için "statik kod analizi" iddiası normaldir.
- **`gh pr merge --auto` main'de zorunlu status check OLMADIĞI için ANINDA merge eder, testlerin bitmesini BEKLEMEZ** — 12 Eyl 2026'da 3 PR'da bu yüzden 2 deploy art arda kuyruğa girdi (concurrency lock çakışmayı önledi ama t3.small'da art arda deploy riskli, bkz. CHANGELOG 11 Eylül dersi). `--auto` KULLANMA; dal testinin yeşil olduğunu gördükten sonra elle `gh pr merge --squash` çalıştır ve bir sonraki PR'ı bir öncekinin deploy'u bitmeden merge etme.
- **Bülten uçları artık kimlik doğrulamalı (12 Eyl 2026):** `POST /subscriptions/` ve `DELETE /subscriptions/{email}` → X-API-Key VEYA e-postası eşleşen oturum (POST ayrıca `email_verified` ister, owner muaf). Mail içindeki iptal linki `email`+`token` (HMAC-SHA256, `adapters/api/subscription_tokens.py`, secret `UNSUBSCRIBE_TOKEN_SECRET` boşsa `API_KEY`) — imzasız link aboneliği KAPATMAZ. `API_KEY` rotasyonu eski maillerdeki iptal linklerini kırar; önce `UNSUBSCRIBE_TOKEN_SECRET`'ı eski API_KEY değerine sabitle.
- **Kullanıcı API anahtarı DB'de SHA-256 hash olarak saklanıyor (12 Eyl 2026)** — `UserRepository.set_api_key` ham anahtarı hash'ler, `get_by_api_key` ham anahtarı hash'leyip arar, `GET /account/api-key` ham değeri ASLA dönmez (sadece `has_api_key`). Anahtar üretim yanıtında BİR KEZ görünür. Yeni bir "anahtarı göster" özelliği eklemeye kalkma — elimizde yok.
- **`/api/metrics` nginx'te `location = /api/metrics { return 404; }` ile dışarıya KAPALI** — Prometheus iç ağdan `app:8000/metrics` okuyor. Yeni bir iç-servis endpoint'i (health hariç) eklerken aynı soruyu sor: dışarıdan görünmesi gerekiyor mu?
- **`frontend/public/.well-known/security.txt` `Expires: 2027-09-01`** — RFC 9116 geçmiş tarihi geçersiz sayar, `tests/infrastructure/test_security_txt.py` o tarihten sonra KIRMIZIYA döner; Ağustos 2027'de tarihi ileri al. Politika metni `frontend/lib/legal-content.ts::SECURITY_POLICY`, sayfa `/security`.
- **nginx sertifikayı yalnız açılış/reload'da okur — certbot'un diskte yenilemesi TEK BAŞINA yetmez (16 Ara 2026, site ~5 gün 526).** nginx compose `command`'ı 6 saatte bir `nginx -s reload` yapar; bu döngüyü kaldırma/`command`'ı değiştirirken koru. Cloudflare **526** görürsen önce sunulan ↔ diskteki sertifikayı karşılaştır (`echo | openssl s_client -connect localhost:443 -servername nexstreamnews.com | openssl x509 -noout -enddate` host'ta; nginx imajında `openssl` YOK). İzleme: `nexstream_tls_cert_days_remaining` (-1 = geçersiz) + Grafana alert < 14 gün.
- **Origin artık SADECE Cloudflare IP'lerinden erişilebilir (GCP güvenlik kuralı `allow-web-cloudflare`)** — `curl https://34.89.131.210` timeout NORMAL, bug değil. Cloudflare'i devre dışı bırakırsan (gri bulut) site ölür; önce SG'ye `0.0.0.0/0` 80/443 eklemen gerekir. `set_real_ip_from` sadece IP'yi doğru okumak içindir, erişimi kısıtlayan SG'dir (bkz. YOL HARİTASI madde 29).
- **Sahip e-postası public repo'da 267 commit'in author alanında açık (`git log --format=%ae`, GitHub commits API)** — "güvenlik araştırmacısı" adresi büyük ihtimalle buradan aldı. 12 Eyl 2026'dan itibaren bu repo'da `git config user.email 76664196+MaviMakumba@users.noreply.github.com` (yeni commit'ler noreply ile gider); GitHub → Settings → Emails'te "Keep my email addresses private" + "Block command line pushes that expose my email" KULLANICI tarafından açılmalı. Geçmişteki 267 commit'i temizlemek `git filter-repo --mailmap` + force push + tüm SHA'ların değişmesi demek (21 Ağu'daki gibi) — kullanıcı kararı, henüz YAPILMADI. Tracked dosyalarda düz metin adres YASAK (`test_owner_email_not_in_tracked_docs`), Grafana alert adresi `.env`'deki `GRAFANA_ALERT_EMAIL`'den gelir (prod'da zorunlu, `:?`).
- **Sadece `.md`/`docs/**` değişen main push'ları CI'ı ve deploy'u HİÇ tetiklemez** (`paths-ignore`, 12 Eyl 2026) — dokümantasyon PR'ı merge edince "deploy olmadı" diye şaşırma; PR tetikleyicisi paths-ignore'suz, testler PR'da yine koşar.
- **Prod diskini BuildKit build cache sessizce doldurur** — 12 Eyl 2026'da 77GB diskin %80'i doluydu, `docker system df` 50GB build cache (49GB reclaimable) gösterdi; `docker builder prune --filter until=48h -f` ile 31GB geri alındı (%42), son deploy'ların katmanları korundu (tam `prune -af` sonraki build'i sıfırdan yapar, t3.small'da RAM/süre riski + pip hash gotcha'sı). Her birkaç haftada bir SSM ile `df -h /` + `docker system df` kontrol et, %70'i geçtiyse aynı filtreli prune'u çalıştır.
- **Grafana nginx arkasında sub-path'te: `proxy_pass $grafana_upstream;` URI PARÇASIZ olmalı ve `GF_SERVER_ROOT_URL=${FRONTEND_URL}/grafana/` sabit domain'li olmalı** (13 Eyl 2026'da iki bug üst üste bulundu: `%(domain)s` yer tutucusu localhost'a çözülüyordu, sonra sondaki `/` öneki silip sonsuz 301 döngüsü yaratıyordu). `curl -sI https://nexstreamnews.com/grafana/` → 302 `/grafana/login` beklenir; `localhost` ya da kendine 301 görürsen bu ikisine bak. Regresyon testleri `tests/infrastructure`.
- **"Adam GitHub'ı nereden buldu?" → `/api/docs` (Swagger) sayfasının açıklaması ve `openapi.json` `contact`/`license` alanları repo linkini içeriyor** (footer "API Docs" → oraya). Bilinçli (self-serve API portalı) — kaldırılmadı, ama repo linki = commit e-postası zinciri olduğunu bil.
- **Güvenlik günlüğü `security_events` (13 Eyl 2026, PR #135-136):** her auth/admin/access/abuse olayı IP + user-agent + nginx `request_id` ile tek satır (`domain/models/security_event.py`, yazma noktası `adapters/api/security_audit.py::record_security_event` — fail-open, gizli bilgi taşımaz). Yeni bir güvenlikle ilgili olay eklerken ŞEMA DEĞİŞMEZ: `EventType`'a sabit ekle + ilgili handler'a tek satır. Okuma `GET /admin/security-events` + `/admin/security` sayfası (e-posta/IP/olay/pencere filtreleri). 90 gün sonra retention job siler (`SECURITY_EVENTS_RETENTION_DAYS`). Bir dahaki "bu hesabı kim açtı?" sorusu: sayfada e-postayı yaz, `register` satırındaki IP'ye tıkla → o IP'nin tüm olayları.
- **`request_id` uçtan uca:** nginx `$request_id` → `X-Request-ID` header (istemcininki EZİLİR) → `RequestContextMiddleware` (ContextVar) → JSON log `request_id` alanı + `security_events.request_id` + yanıt header'ı. nginx access log satırında `rid=<id> cf=<CF-Ray>`. Bir olayı takip etmek için: `docker logs nexstream_nginx | grep rid=<id>` ve `docker logs nexstream_engine | grep <id>`.
- **slowapi anahtarı artık `client_ip` (X-Real-IP), `get_remote_address` DEĞİL** — uvicorn `--proxy-headers`/`--forwarded-allow-ips` ile başlatılmadığı için `request.client.host` prod'da NGINX'in iç IP'siydi: 13 Eyl 2026'ya kadar TÜM ziyaretçiler her endpoint'te tek rate-limit kovasını paylaşıyordu (bir kötüye kullanan herkesi 429'a düşürebilirdi). Yeni bir yerde istemci IP'si gerekiyorsa `request_context.client_ip` kullan, `request.client.host` KULLANMA.
- **`src/infrastructure/*` ASLA `src/adapters/*` import etmez — ihlali prod'u düşürür (13 Eyl 2026):** `logger.py` request_id için `adapters/api/request_context`'i import edince `fastapi` de geldi; scheduler `Dockerfile.light` (requirements-light, fastapi YOK) ile çalıştığı için `setup_logging` import'unda crash-loop'a girdi (restarts=10, ~8 dk scrape tetiklenmedi). ContextVar artık `infrastructure/logging/request_id.py`'de, regresyon testi `tests/infrastructure/test_logger_no_web_deps.py` (subprocess ile "bu modül fastapi çekiyor mu?"). **Yeni bir paylaşılan modüle import eklerken sor: light image'da (scheduler) o paket var mı?** `requirements-light.txt` ile karşılaştır.
- **Deploy sonrası doğrulama `docker ps`'te "Up" saymak DEĞİL, her container için `RestartCount`'a bakmaktır** — `restart: always` bir crash-loop'u "running/restarting" gibi gösterir; 13 Eyl'de app/nginx/worker sağlıklıyken scheduler 10 kez restart olmuştu ve `/api/health` bunu göstermez (scheduler'ın HTTP'si yok). Tek satır: `for c in $(docker ps -q); do docker inspect --format '{{.Name}} restarts={{.RestartCount}} oom={{.State.OOMKilled}}' $c; done | grep -E 'restarts=[1-9]|oom=true'`.
- **Otomatik saldırgan engelleme kapsamı:** nginx `limit_req_zone` + slowapi endpoint limitleri sadece YAVAŞLATIR/429 döner, kalıcı bir IP ban/WAF/fail2ban YOK (Cloudflare geçişi bunu değiştirebilir, bkz. YOL HARİTASI madde 6). Kullanıcı bazlı banlama AYRI ve VAR (`PATCH /admin/users/{id}/active`) ama IP değil hesap seviyesinde.
- **busybox `crond` (alpine) root'a ait OLMAYAN crontab dosyalarını SESSİZCE yok sayar** — host'tan bind-mount edilen crontab uid 1000'e aitti, 2 ay boyunca tek yedek alınmadı (28 Eyl 2026). Crontab'ı imaja `COPY` et, iş çıktısını `/proc/1/fd/1`'e yönlendir ki `docker logs`'ta görünsün. Yedeğin gerçekten alındığını dosya listesiyle doğrula: `docker exec nexstream_backup ls -la /backups`.
- **ChromaDB 1.x veriyi `/data`'ya yazar (0.x: `/chroma/chroma`)** — prod'da volume eski yola bağlıydı, 27k vektör container katmanında duruyordu (28 Eyl'de taşındı). Veri yolunu değiştiren bir major bump'tan sonra `docker inspect <c> --format '{{range .Mounts}}{{.Name}} -> {{.Destination}}{{println}}{{end}}'` ile verinin GERÇEKTEN named volume'da olduğunu doğrula; "healthy + veri var" bunu göstermez.
- **Groq 429 teşhisi: log'daki limit türüne bak** (`Groq rate limit (<model>, TPD)`) — 28 Eyl'de bağlayıcı kova TPD'ydi. `PooledGroqAnalyzer` 429'da modeli soğumaya alıp diğerine geçer; havuza yeni model eklerken önce gerçek bir analiz çağrısıyla JSON çıktısını doğrula (`<think>` gömen modeller parser'ı kırar). Prometheus metrikleri `nexstream_` önekli.
- **Haber konusu listesi TEK yerde: `src/domain/topics.py::TOPICS` (29 Eyl 2026, S1).** Yeni konu = oraya bir `Topic` satırı + `python scripts/gen_frontend_topics.py` (frontend `lib/topics.ts` ÜRETİLİR; kayarsa `test_frontend_topics_sync.py` CI'ı kırar). Başka hiçbir yerde konu listesi tutma (prompt, e-posta etiketleri, filtre, bülten hepsi oradan türer). Konu KİMLİKLERİ (`Technology`…) DB'de saklandığı için asla yeniden adlandırılmaz. Prompt şablonu bütçesi 1000 karakter (`test_analysis_common.py`); her ipucu her Groq çağrısına token bindirir.
- **Deploy artık EC2'de BUILD ETMEZ (7 Eki 2026, PR #199, roadmap #28):** imajlar CI'da (`tests.yml::build-images`) build edilip `ghcr.io/mavimakumba/nexstream-{backend,scheduler,embedder,frontend,backup}`'a push edilir (etiket `main` + commit sha); deploy `infra/scripts/deploy_images.sh` = `compose pull` + `up -d --no-build` + nginx restart + localhost health. Build DETERMİNİSTİK (`SOURCE_DATE_EPOCH` + `rewrite-timestamp`, `images-check.yml` bunu önbelleksiz kanıtlar): içeriği değişmeyen servis aynı digest alır, compose onu recreate etmez. Embedder yalnız kendi import kapanışını kopyalar (backend değişince yeniden build/recreate olmaz; `test_embedder_image_closure.py` yeni import'u yakalar). **Geri alma:** `IMAGE_TAG=<eski-sha> bash infra/scripts/deploy_images.sh` (host son 3 başarılı sha'yı tutar). `build:` blokları prod compose'ta acil yerel yedek olarak durur. Yeni build servisi eklersen: compose `image:` + `tests.yml` matrisi + betikteki `SERVICES` (test_image_pipeline.py üçünün senkronunu zorlar). Frontend build-arg'ları repo `vars`'ında (`NEXT_PUBLIC_POSTHOG_*`, `..._VAPID_PUBLIC_KEY`).
- **Yeni haber kaynağı kontrol listesi (29 Eyl 2026, S2):** scraper sınıfı (`rss_scrapers.py`; `language`, `focus_topic` ∈ `topics.py` veya `None`, `daily_cap`) + `registry.py` + `credibility.py` + `settings.scrape_sources` + İKİ compose dosyası. `tests/adapters/test_source_portfolio.py` toplam tavanı **≤ 950/gün** ve her odaklı konunun ≥1 kaynağını zorlar — kırılırsa BAŞKA kaynağın tavanı düşürülür, testin tavanı gevşetilmez. URL'yi eklemeden önce canlı doğrula (Windows'ta `cointelegraph.com` TLS hatası verir, prod IP'den 200). Alım sırası EN YENİ önce, 48 saatten eski haber analiz edilmez; tavan `SOURCE_DAILY_CAPS` env JSON'uyla ayarlanır, `nexstream_source_capped_total`'a bak.
- **Anahtar kelime eşleşmesi kelime-başı önek DEĞİL, çekim eki dizisidir (29 Eyl 2026):** `tren` → `Trendyol`'u yakalıyordu. `is_inflection_of` kökten sonra kalan parçanın geçerli TR/EN ek zinciri olmasını ister; yeni kelime için HİÇBİR liste güncellenmez. İstisna listesi (`_FALSE_FRIEND_WORDS`) yalnız gerçek eş-yazımlı çakışmalar (`altın`/`altında`) içindir. Yeni ek/bileşik kuralı gerekirse `turkish_morphology.py`'ye dilbilgisi sınıfı olarak ekle (örn. `-spor`), kelime değil.
- **RAG kanıtı soru anında makale gövdesiyle zenginleşir (7 Eki 2026):** `EvidenceEnricher` kanıt paketinin ilk `rag_fetch_top_n` haberinin metnini çeker, `select_passages` ile haber başına ~450 token pasaj seçer; tam metin DB'ye YAZILMAZ (yalnız Redis'te 1 saat, başarısızlık 5 dk). Her adım fail-open — çıkmayan kaynak teaser'a düşer. Dış siteye giden yeni bir HTTP istemcisi eklersen `assert_public_http_url` + `BROWSER_USER_AGENT` kullan (SSRF; HN keyfi sitelere link verir). Metrik: `nexstream_article_fetch_total{result}`; host etiketi KOYMA (host bazlı bakış Loki'den). Kapatma: `RAG_FETCH_ENABLED=false`. Tasarım: `docs/superpowers/specs/2026-10-07-rag-tam-metin-design.md`.
- **RAG cevabı iki yerde DOĞRULANIR/TAMAMLANIR (7 Eki 2026):** (1) `parse_rag_json` — model `used_sources`'u boş bırakıp numaraları yalnız metne gömerse (`...[1,3,4]`) kaynak listesi metindeki `[n]`'den çıkarılır (JSON doluysa ona dokunulmaz; `"2"` gibi string'ler bilerek hâlâ elenir). (2) `domain/services/name_verification.py::correct_names` — kanıtta/soruda AYNEN geçmeyen büyük harfli kelime, kanıttaki bir ismin 1-2 harf farklısıysa kanıttaki yazıma çevrilir (5+ harf; eşit uzaklıkta birden çok aday, kanıtta küçük harfle geçen sıradan kelime ve soruda geçen yazımda DOKUNMAZ). Yalnız yazım hatasını yakalar, uydurma isimleri (Icardi yerine Mertens) yakalamaz. Metrik `nexstream_rag_name_corrections_total` — beklenmedik yükselme yanlış-pozitif işaretidir. Prompt'a eklenen "isimleri AYNEN kopyala" kuralı tek başına YETMEDİ (aynı soruda bir deneme doğru, biri yanlış; kaynak metinde hata yoktu).
- **Doğal dilli soruda arama = konu terimi (anchor) + soru çerçevesi ayıklaması (16 Eki 2026):** `_query_anchor_terms` büyük harfli sözcükleri VE son 72 saatin haberlerindeki tek sözcüklü varlık adlarını (küçük harfle yazılsa da) konu terimi sayar; kapsama skorunda 3× ağırlık, ayrı havuz sorgusu ve RAG grounding'i bunlardan çalışır. Soru çerçevesi sözcükleri (`kaçıncı`, `hangisi`...) `turkish_morphology.is_question_word` ile (kök+ek sınıfı, liste değil) elenir — yeni soru kalıbı için kelime ekleme, kök/ek kuralını genişlet. Prompt'ta `coverage`: `partial` = AYNI konu + eksik ayrıntı, `none` = konu hiç yok; model `none` seçip bildiğini söylemiyorsa önce bu tanıma bak. "Soru Sor cevap vermiyor" şikayetinde sıra: (1) Groq 429/metrik, (2) `_retrieval_candidates` skorları, (3) ham `qa_port.answer` kararı — Groq'u suçlamadan ÖNCE ölç. Groq 120b TPM=8000: art arda >3-4 soru 429 verir (test yaparken burst atma). Detay: CHANGELOG "16 Ekim".
- **Canlıda RAG'ı Pro hesapla elle denemek (7 Eki deseni):** `POST /api/auth/register` ile Resend'in test adresi `delivered+<etiket>@resend.dev` (gerçek adrese doğrulama maili gitmez, domain itibarı zarar görmez); kullanıcı admin panelinden Pro yapar; ben giriş yapıp `/api/v1/news/ask` çağırırım (JSON'u Türkçe karakterli `--data-binary @dosya.json` ile gönder — bash `-d` Windows'ta bozar); işim bitince `DELETE /account` ile hesabı silerim.
- **Test sayısı değil GEÇERLİLİK önemli (7 Eki 2026):** yeşil test "kod doğru" demek değildir — kritik bir modülü değiştirince `python scripts/mutation_check.py <kaynak.py> <test dosyaları...>` çalıştır (kodu tek tek bozar, testlerin yakalamadığı "hayatta kalan" mutantları listeler; `mutmut` Windows'ta çalışmaz, bu araç çalışır). Hayatta kalan = eksik/zayıf test; eşdeğer mutantlar (önbellek boyutu, sıralama yönü, `return False`→`None`) testle yakalanamaz, geç. Config/doküman/frontend ile senkron kalmayı zorlayan testlere `pytestmark = pytest.mark.drift` ekle (`pytest -m drift`). Coverage: `pytest --cov=src` (pytest-cov).
- **Groq havuzu artık 3 modelli:** `gpt-oss-20b`+`qwen3.8-27b` birincil, `gpt-oss-120b` TAŞMA (yalnız ikisi de soğumadayken; worker payı `groq_overflow_daily_token_budget`=150K/24sa, kalanı RAG'a). Bütçe sayacı süreç-içi: worker yeniden başlayınca sıfırlanır.
- **Groq günlük kotası akşamları iki modelde de tükeniyor** (28 Eyl, 29 Eyl: `gpt-oss-20b` 199.373/200.000 ve `qwen`) — yerel duman testi 429 alır; bu prod'un ortak anahtarıdır. Yerelde uzun Groq testi yapma; gerçek doğrulamayı deploy sonrası DB sorgusuyla (konu dağılımı, boş özet, nötr-yedek) yap.
- **Konu listesi TEK yerde: `src/domain/topics.py::TOPICS`** (S1). Yeni konu = satır + `python scripts/gen_frontend_topics.py` (`frontend/lib/topics.ts` ÜRETİLİR, senkron testi CI'da). Konu KİMLİKLERİ DB'de olduğu için asla yeniden adlandırılmaz. Prompt şablonu bütçesi 1000 karakter.
- **Deploy sonrası doğrulamada `docker inspect --format '{{.State.Health.Status}}'` Health'i olmayan container'da şablon hatası verir ve `grep`'i yanıltır** — restart/OOM için `{{.RestartCount}} {{.State.OOMKilled}} {{.State.Status}}` kullan. Sunucunun kendi kendine `https://nexstreamnews.com`'a curl'ü Cloudflare'den 403 alır (bilinen, sorun değil); dış erişimi kendi makinenden doğrula.
- **`git add -A frontend` Playwright'ın `test-results/` çıktısını commit'e sokar** (dal `.gitignore`'u taşımıyorsa) — `git status` ile bak. Birden çok PR'ı tek deploy'a toplarken: birleştirme dalı aç, `git merge origin/<dal>` ile sırayla birleştir, `package.json`'da çakışırsa lockfile'ı ELLE birleştirme (ours al, hedef sürümleri `npm install` ile kur), ekleme-çakışmalı test/CHANGELOG dosyalarında iki tarafı da tut.
- **Kullanıcı hesabı ilk 5 sn'de API anahtarı üret/iptal döngüsüne girerse (28 Eyl #18 örneği) saldırı olmayabilir:** giriş başarılı, tek IP, gerçek tarayıcı UA, GitHub referer'ı, 10/dk rate limit tuttu, veri erişimi yok = meraklı geliştirici/araştırmacı. Ölçüt: başarısız giriş, SQLi/negatif ID probe'u, başka hesaba erişim, toplu kazıma var mı? Yoksa izle, engelleme.
- **v1.11 sonrası yeni env var'lar:** güncel/tam liste `docker-compose.prod.yml` + `settings.py`'de — hangi versiyonda eklendiğinin kronolojisi CHANGELOG'da.
- **v2.0 nginx dersi:** `upstream` blokları AÇILIŞTA çözülür — tek bir upstream host'u ayakta değilse nginx HİÇ açılmaz. Opsiyonel/ikincil upstream'ler (grafana gibi) değişkenli `proxy_pass` + `resolver 127.0.0.11` ile lazy çözümlenmeli. `app`/`frontend` bilinçli olarak sabit upstream (zaten zorunlu).
- **v2.0 Next.js standalone dersi:** Docker'ın otomatik koyduğu `HOSTNAME=<container-id>` Next.js standalone `server.js`'i TEK bir ağ arayüzüne bind eder — container iki ağdaysa nginx diğer ağdan ulaşamaz (502). `frontend/Dockerfile`'da `ENV HOSTNAME=0.0.0.0` şart.
- **v2.0 ChromaDB imaj dersi:** bu imajda `curl`/`wget`/`python`/`nc` YOK, sadece `bash` — healthcheck `/dev/tcp` ile elle kurulmalı. `/api/v1` kaldırıldı, `/api/v2` kullan.
- **Resend sandbox kısıtı:** doğrulanmış bir domain yoksa sadece hesap sahibinin KENDİ e-postasına gönderim yapılabilir (403, sessizce loglanır).
- **Prod DB adı `nexstream`, `nexstream_db` DEĞİL** — `docker exec nexstream_db psql -U nexstream -d nexstream`.
- **Rol ve tier BAĞIMSIZ eksenler:** `ADMIN_EMAILS` bootstrap'i sadece `role`'ü etkiler, `tier`'a dokunmaz — "admin ama Ücretsiz kullanıcı" normaldir.
- **Sessiz veri kaybı deseni:** "kaydet → sonra ID'ye ihtiyaç duyan bir şey yap" akışı eklerken ORM nesnesinin PK'sının domain nesnesine gerçekten geri yazıldığını (`refresh()`+atama) doğrula — exception fırlatmaz, sadece alan `None` kalır (`user_repository.py::create_user` doğru pattern).
- **Env-var tabanlı yetki bootstrap'ı (`ADMIN_EMAILS`/`OWNER_EMAILS`) sadece kayıt sırasında email normalize edilirse güvenlidir** — `register()`'ın da lookup ile AYNI normalizasyonu (strip+lowercase) uniqueness kontrolünden ÖNCE yapması gerekir, yoksa case-varyantı farklı bir satır yaratıp yine de env eşleşmesinden geçebilir.
- **Bir dosyada `user.tier`'ı `effective_tier`'a çeviren bir görev bittiğinde, o dosyada kalan TÜM `user.tier` okumalarını grep'le taramadan "bitti" deme** — final whole-branch review'a kadar unutulabilir.
- **Local ve prod AYNI paylaşılan `GROQ_API_KEY`'i kullanıyor** — local'de worker/scheduler'ı uzun süre açık bırakmak prod'un GÜNLÜK bütçesini paylaşıp tüketir. Uzun local test yapacaksan ayrı bir key kullan ya da test kısa tut, sonra **mutlaka `docker compose down`**.
- **Türkçe ek kırpma (`_stem_tr`) substring bug'ı:** eşleşme kelime BAŞINA sabitli olmalı (`\bterim` regex) — ham `in`/substring kontrolü "Adana" aramasının "havadan"ın ortasında eşleşmesi gibi alakasız sonuçlar verir.
- **Tek instance'lık background task + çoklu uvicorn worker = sessiz duplikasyon:** `lifespan`'de `asyncio.create_task` ile başlatılan HER job prod'da `--workers 2` yüzünden İKİ AYRI PROCESS'te kopyalanır. Yeni bir "günde bir kez, yan etkili" job eklerken idempotent olduğunu KANITLAMADIKÇA `pg_try_advisory_lock` deseni gerektiğini varsay (bkz. `newsletter_job.py`).
- **Bir metrik/rozet iki farklı yerde iki farklı ALGORİTMA ile hesaplanırsa tutarsızlık garanti** — aynı veriyi gösteren iki UI elemanı (sayı + liste, özet + detay) varsa altlarındaki hesaplamanın AYNI fonksiyonu paylaştığını doğrula.
- **Entity-overlap tabanlı bir eşleştirmede "kaç entity paylaşılıyor" tek başına yeterli sinyal değil — HANGİ entity'ler paylaşılıyor da önemli.** Bir yerde bulunan entity-overlap sinyal-kalitesi bug'ı, aynı mekanizmayı kullanan kardeş modüllerde de neredeyse KESİN vardır — kod genelinde tara (`grep _entity_name_set/_entity_name_map`), "orada kanıt yok" diye atlama. Ortak yardımcı: `_distinguishing_entity_keys`.
- **Emoji glifin rengi CSS `color` ile kontrol edilemez** — ikon-only/az metinli aksiyon butonlarında `.icon-chip` class'ını kullan (hafif zemin+kontur+`var(--text2)`), çıplak emoji + inline renk KULLANMA.
- **Resmi olmayan/üçüncü parti bir API'ye yeni bir sembol/endpoint eklerken mock testler geçse bile en az bir kez gerçek bir çağrı (curl/WebFetch) ile doğrula** — mock'lu testler geçersizliği YAKALAMAZ.
- **Bash aracının otomatik izin sınıflandırıcısı artık `gh`/`aws ssm`/`aws ec2` komutlarını engellemiyor** (24 Ağu 2026'da düzeldi) — önceki bir oturumda engellenmiş olması bir daha engelleneceği anlamına gelmez, önce dene.
- **Public bir endpoint'in "cache miss" yolu pahalıysa (dış API çağrısı), negative-cache-on-failure şart** — başarısızlıkta son iyi değeri kısa TTL'li olarak TAZE cache anahtarına da yaz, yoksa dış kaynak kesikken her istek yeniden pahalı çağrı dener.
- **🔒 21 Ağu 2026'da git geçmişi mahremiyet gerekçesiyle yeniden yazıldı** (Claude attribution satırları kaldırıldı, SHA'lar değişti) — rewrite'tan önce klonlayan biri varsa onun kopyasında eski SHA'lar kalıcı olarak durur. Global `~/.claude/settings.json`'da attribution artık kapalı, tekrar gerekmiyor. Detay: CHANGELOG.
- **24 Ağu 2026 telif hakkı değerlendirmesi — düşük risk, tek şart:** her kartta kaynak gösterimi (isim+tarih+link) doğru/görünür kalmalı, tam makale metni saklama kararına (madde 18) SADIK kalınmalı. Detay/hukuki gerekçe: CHANGELOG.
