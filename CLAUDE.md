# NexStream News Engine

Her oturumda okunur; **kısa tut (hedef ≤ 170 satır)**. Buraya yalnız "bundan sonra böyle yap" kuralı girer.
Olay anlatımı → `docs/CHANGELOG.md`. Bir kuralın gerekçesi → `docs/arsiv/proje-notlari.md` (aramada atlanır, dosyayı adıyla aç).

| Belge | Ne zaman |
|---|---|
| `docs/DURUM-DEGERLENDIRMESI.md` | **Oturum başında** kullanıcıyla gözden geçir |
| `ARCHITECTURE.md` | Akış, puanlama, API, ayarlar |
| `DEPLOY.md` | Sunucu, sertifika, geri alma |

## Durum

- Canlı: https://nexstreamnews.com · portfolyo projesi, **bütçe $0**, tek sunucu.
- Prod: Google Cloud VM (`europe-west3-a`, 8 GB). Bağlantı: `ssh -i ~/.ssh/nexstream_deploy ubuntu@$(gh variable get DEPLOY_HOST)`, repo `~/NexStream-News-Engine`.
- **Deneme 25 Mart 2027'de biter. "Upgrade / Activate full account"a BASMA** (kart çekimi başlar). AWS/EC2/SSM notları tarihseldir.
- 28 kaynak, 10 tema, TR/EN, PWA. Next.js 16 + React 19; FastAPI; Redpanda; PostgreSQL; ChromaDB; Redis.

## Mimari

Hexagonal: Adapter → Application → Domain, tersi yasak. `src/{domain,application,adapters,infrastructure}`.

- `src/infrastructure` asla `src/adapters` import etmez. Scheduler hafif imajla koşar (`requirements-light.txt`, fastapi yok).
- `QuestionAnsweringPort` ≠ `AnalysisPort`; `WebPushPort` ≠ `NotificationPort`. Birleştirme.
- Embedding modeli yalnız `embedder` servisinde; app/worker HTTP ile sorar.
- DB ayarı `DB_HOST/PORT/USER/PASSWORD/NAME` (`DATABASE_URL` yok). Prod'da DB adı `nexstream`.

## Haber hattı ve Groq

- **Ücretsiz sınır model başına 100 istek/gün, 200K token/gün**; hak 14,4 dakikada bir istek dolar. Günlük haber tavanı **950**, aşma.
- Haber LLM'siz hemen kaydedilir (`entities IS NULL` = analiz bekliyor), `kafka_consumer.analysis_loop` 8'li partiyle tamamlar. Haber başına istek atan kod yazma. `entities` kolonu `JSON(none_as_null=True)` kalmalı.
- Havuz: `gpt-oss-20b` + `qwen` birincil; `gpt-oss-120b` taşma, "Soru Sor" ve arama genişletme için ortak (taşma ve genişletmenin ayrı bütçesi var).
- Groq modelleri kaldırıyor: 404 `model_not_found` görürsen `GET /openai/v1/models`. Yeni modeli gerçek çağrıyla dene.
- Yerel ve prod aynı Groq anahtarını kullanır: yerelde uzun test yapma, bitince `docker compose down`.
- Kullanıcı bekleyen istekte 429'da hemen hata dön; sabırla bekleme yalnız worker'da.
- Konular tek yerde: `src/domain/topics.py` + `python scripts/gen_frontend_topics.py`. Konu kimlikleri değişmez.
- Yeni kaynak: scraper + `registry.py` + `credibility.py` + `settings.scrape_sources` + iki compose. `test_source_portfolio.py` kırılırsa başka kaynağın tavanını düşür, testi gevşetme.
- Bazı RSS sunucuları bulut IP'sinde tarayıcı kimliğini reddeder → `FEED_READER_USER_AGENT`; AA tersine tarayıcı kimliği ister. URL'yi sunucudan doğrula.
- Dış siteye giden yeni istemci: `assert_public_http_url` (SSRF).
- Türkçe eşleşme `turkish_morphology.py` ek kurallarıyla çalışır; kelime listesi büyütme, kural ekle.

## Güvenlik kuralları

- Gövdeden kimlik alan her `DELETE`/`PATCH`: kaynağın `current_user`'a ait olduğunu sorgula.
- Admin yazma uçlarında `get_optional_user` kullan (`get_current_user` X-API-Key'i çözmez).
- İstemci IP'si: `request_context.client_ip`. `request.client.host` kullanma.
- Prod `--root-path /api` ile koşar: yol kontrolünde `main.app_path(request)`.
- Yeni güvenlik olayı: `EventType`'a sabit + `record_security_event`. Panel: `/admin/security`. Bir isteği izlemek: `request_id` (nginx `rid=`, app logu, olay kaydı).
- `OWNER_EMAILS`/`ADMIN_EMAILS` prod'da boş kalır. `user.tier` yerine `effective_tier`.
- `ENVIRONMENT=production` koruması ayarların hepsini ister; worker/scheduler'a eklerken eksiksiz geçir. Mail linkleri `FRONTEND_URL`'den türer.
- API anahtarı DB'de hash'li, yalnız bir kez gösterilir. Günlük kota yalnız `X-User-Key` isteklerine uygulanır.
- `API_KEY` değişirse eski maillerdeki iptal linkleri kırılır; önce `UNSUBSCRIBE_TOKEN_SECRET`'ı eski değere sabitle.
- **Repo herkese açık:** gerçek IP, e-posta, anahtar ya da yamalanmamış açık ayrıntısı yazma. Örnek IP `203.0.113.10`, e-posta `ali@example.com`.
- Sızan anahtarı git'ten silmek yetmez, değiştir.
- "Güvenlik araştırmacısı" maili: önce log + `/admin/security`; ödül yok, pazarlık yok (`/security`).
- `security.txt` tarihi Ağustos 2027'de ileri alınmalı (test kırılır).

## Kod kuralları

- SOLID, sade kod; yara bandı yok. Tek doğruluk kaynağı: aynı değeri iki yerde hesaplama.
- Ayarlar `settings` üzerinden. Port `*Port`; adapter açıklayıcı isim. Import: stdlib → üçüncü taraf → `src.*`.
- Dil/duruma göre metin: `if/else` değil sözlük (`lib/i18n.ts::UI[lang]`, backend `_STRINGS`). Sayfaya gömülü metin yazma.
- Backend hatasını ham gösterme: `lib/errors.ts::errorText(err, lang, yedek)`.
- Dış servis hatası servisi çökertmez: logla, yedek değer dön. Pahalı dış çağrıda başarısızlığı da kısa süre önbellekle.
- Prod'da 2 uvicorn worker var: `lifespan`'de başlatılan yan etkili iş `pg_try_advisory_lock`, günde bir koşan iş `claim_daily_run` ister.
- Testte ağ yok (`tests/conftest.py`). Kritik modülden sonra: `python scripts/mutation_check.py <kaynak> <testler>`.

**Arayüz**

- Mobil kontrol teslimatın parçası. `body` yatay taşmayı sessizce kırpar: yatay `flex`'e `flexWrap` ya da kendi `overflowX:auto`'su, uzun metne `maxWidth` + ellipsis.
- `minmax(min(Npx,100%),1fr)`, `100dvh`, küçük hedefe `className="tap"`, ikon düğmesine `.icon-chip`.
- Renkler `globals.css` tema değişkenlerinden; girdi zemini `--chip`. Her form alanına `htmlFor`/`id`.
- `hidden md:flex` olan elemana inline `display` yazma.
- Yeni sayfa: `e2e/mobile-usability.spec.ts` listesi + `e2e/mock-api.ts` cevabı.

## Komutlar

```powershell
venv\Scripts\python -m pytest tests -q             # venv bozuksa: py -3.12 -m venv venv
cd frontend; npx tsc --noEmit; npm run test:unit
cd frontend; npm run build; $env:PW_CHROME="<chrome.exe>"; npm run test:mobile
docker compose up -d                               # kod değişince: docker compose restart <servis>; --build yalnız bağımlılıkta
```

- Frontend container'ı çalışırken host'ta `npm run build` çalıştırma (`.next` bozulur). Kurtarma: container'ı durdur, `frontend/.next`'i sil, başlat.
- `docker compose down -v` tüm veriyi siler.
- Windows: Türkçe JSON'u `curl --data-binary @dosya` ile gönder; commit mesajında ters tırnak kullanma.

## Git ve deploy

- `main`'den kısa dal → PR → CI yeşil → **elle** `gh pr merge --squash`. `--auto` kullanma (beklemeden merge eder). İşleri tek deploy'da topla.
- Merge sonrası otomatik: imajlar GHCR'a, sonra SSH ile `deploy_images.sh` (~8 dk). Yalnız `.md`/`docs` değişirse deploy olmaz.
- Commit'ten önce `git branch --show-current`; yalnız istenince commit/push.
- Deploy sonrası: dışarıdan siteyi aç + her container'da `docker inspect --format '{{.Name}} {{.RestartCount}} {{.State.OOMKilled}}'` + iş çıktısı (yeni haber geliyor mu). `/health` tek başına kanıt değil.
- Yeni prod servisi: `restart: always`, bellek sınırı, `logging: promtail` etiketi, sabit imaj sürümü.
- Dependabot ayda bir, gruplu PR. Kapsam dışı: SQLAlchemy 2.1, TypeScript 7, Tailwind 4.
- `uptime.yml` siteyi dışarıdan + `check_server.sh` ile içeriden denetler.

## Sunucu tuzakları

- Origin yalnız Cloudflare IP'lerine açık: `curl https://<IP>` zaman aşımı normal. CI'dan siteye istek 403 alabilir; sağlık kontrolü sunucunun `localhost`'undan yapılır.
- nginx sertifikayı yalnız reload'da okur; compose'daki 6 saatlik reload döngüsünü koru. 526 = sunulan ile diskteki sertifika farklı.
- nginx `upstream` açılışta çözülür: opsiyonel servisleri değişkenli `proxy_pass` ile yaz; `/grafana/` için sonuna `/` koyma.
- nginx logu dosyada değil `docker logs nexstream_nginx`'te.
- Frontend imajında `HOSTNAME=0.0.0.0` şart. Chroma imajında curl yok, verisi `/data`'da.
- Grafana datasource uid'ini sonradan değiştirme (açılmaz).
- busybox cron, root'a ait olmayan crontab'ı sessizce atlar: imaja `COPY` et. Yedeği `ls /backups` ile doğrula.

## Kapsam dışı

K8s, Qdrant, CQRS, Playwright scraper, X entegrasyonu, mağaza uygulaması. Tam makale metni DB'ye yazılmaz (telif); her kartta kaynak adı ve link görünür kalır.
