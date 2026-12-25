"""Merkezi uygulama yapılandırması (Pydantic Settings).

Tüm ortam değişkenleri TEK noktadan okunur — `os.getenv()` kullanımı yasaktır.
Değerler `.env` dosyasından veya ortam değişkenlerinden gelir; alan adları
büyük/küçük harf duyarsız eşleşir (örn. `DB_HOST` → `db_host`).

Kullanım:
    from src.infrastructure.config.settings import settings
    settings.groq_api_key
"""

from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _is_public_url(url: str) -> bool:
    """Dışarıdaki bir kullanıcının açabileceği adres mi (boş/localhost değil)?"""
    return bool(url.strip()) and urlsplit(url).hostname not in (None, "localhost", "127.0.0.1")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Prod deploy'da docker-compose.prod.yml ENVIRONMENT=production set eder —
    # dev'de varsayılan "development" kalır, aşağıdaki güvenlik guard'ı devre dışı.
    environment: str = "development"

    # ── Database (PostgreSQL) ──────────────────────────────────────────────
    db_host: str = "localhost"
    db_port: int = 5432
    db_user: str = "nexstream"
    db_password: str = "nexstream"
    db_name: str = "nexstream_db"

    # ── LLM analiz (Groq birincil, HuggingFace opsiyonel yedek) ────────────
    groq_api_key: str = ""
    huggingface_api_key: str = ""    # boşsa fallback zinciri devre dışı kalır
    huggingface_model: str = "mistralai/Mistral-7B-Instruct-v0.3"

    # ── ChromaDB (vektör arama) ────────────────────────────────────────────
    chroma_host: str = "localhost"
    chroma_port: int = 8001

    # ── Embedder servisi (v2.0 RAM optimizasyonu) ──────────────────────────
    # Model app/worker içinde DEĞİL, ayrı bir serviste tek kopya durur.
    # "local" mod modeli süreç içine yükler — yalnızca Docker'sız geliştirme için.
    embedder_mode: str = "http"                    # "http" | "local"
    embedder_model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"
    embedder_url: str = "http://embedder:8000"
    embedder_connect_timeout: float = 2.0          # aynı Docker ağı; aşılıyorsa servis yok
    embedder_read_timeout: float = 5.0             # tek embedding CPU'da ~10-30ms
    embedder_batch_read_timeout: float = 30.0      # toplu indeksleme partileri
    embedder_retries: int = 1                      # toplam 2 deneme — asılı servis
                                                   # worker döngüsünü uzun bloklamamalı

    # ── Kafka-uyumlu mesajlaşma (Redpanda broker, v1.18'de Kafka+Zookeeper'ın
    # yerine geçti — arm64 destek için, bkz. DEPLOY.md). Alan adları wire-
    # protokolü tanımlıyor, broker yazılımını değil; bu yüzden korundu.
    kafka_bootstrap_servers: str = "redpanda:29092"
    kafka_host: str = "redpanda"
    kafka_port: int = 29092

    # ── Scheduler — taranacak kaynaklar (registry isimleriyle eşleşmeli) ───
    scrape_sources: str = (
        "TRT Haber,BBC Türkçe,Hürriyet,Hürriyet Spor,Sabah,"
        "CNN Türk,Sözcü,Habertürk,HT Spor,Anadolu Ajansı,AA Ekonomi,"
        "BBC Technology,BBC Sport,Guardian Tech,TechCrunch,Hacker News,The Verge,"
        "Dünya,CoinDesk,Cointelegraph,ScienceDaily,AA Bilim-Teknoloji,AA Kültür,Al Jazeera,DW,BBC Health,BBC Entertainment,BBC Science & Environment"
    )
    # Worker kaynakları SIRAYLA işler (bkz. kafka_consumer.py) — Groq rate limit
    # ağırlaşınca tek bir yoğun kaynak (ör. TRT Haber) TÜM yeni haberlerini
    # bitirmeden sıradaki kaynağa geçilemiyor, bu da diğer 16 kaynağı (CNN Türk
    # dahil) saatlerce aç bırakabiliyordu (31 Ağu 2026'da canlıda bulundu).
    # Bu limit kaynak başına çalıştırma başına en fazla kaç YENİ haber analiz
    # edileceğini sınırlar; kalanlar bir sonraki taramada (10dk'da bir) işlenir.
    # 0 = sınırsız (eski davranış).
    worker_max_new_articles_per_run: int = 5

    # Tazelik-öncelikli alım (S2, 29 Eyl 2026): bu yaştan (saat) eski haber HİÇ analiz
    # edilmez — Groq kotası darken bütçe dünün haberine değil bugünküne gitsin.
    max_article_age_hours: int = 48
    # Kaynak başına günlük tavan geçersiz kılma, JSON: {"CNN Türk": 80}. Boş = sınıf
    # varsayılanları (rss_scrapers.py `daily_cap`). Bkz. adapters/scrapers/source_policy.py.
    source_daily_caps: str = ""

    # Bu yaştan (saniye) eski scrape emirleri worker tarafından atlanır — emir
    # "bu kaynağı ŞİMDİ tara" demek, aynı kaynak sonraki scheduler turunda
    # zaten yeniden istenir. Bu olmadan worker'ın işleme hızı (Groq beklemeleri
    # yüzünden kaynak başına ~12 dk) scheduler'ın üretim hızının (10 dk'da 17
    # emir) çok altında kaldığı için kuyruk hiç erimiyordu (28 Eyl 2026: 38.881
    # mesajlık backlog). 0 = kapalı (her emir işlenir).
    worker_stale_command_seconds: int = 900

    # İki ardışık Groq isteği arasındaki minimum bekleme (saniye) — TEK doğruluk
    # kaynağı, hem update_news_from_source'un makale döngüsünde hem
    # reanalyze_missed'in kendi döngüsünde hem de kafka_consumer._process'in
    # kaynaklar-arası/reanalyze-öncesi-sonrası boşluklarında kullanılır.
    # 1 Eyl 2026'da canlıda bulundu: eski sabit 2sn RPM=30'u hedefliyordu ama
    # Groq'un openai/gpt-oss-20b için asıl darboğazı TPM=8000 (token/dk) —
    # ölçülen ortalama ~514 token/istek ile güvenli hız dakikada ~15.6 istek
    # (60/15.6≈3.85s), 2sn bunun ~2 katı hızlıydı. ÜSTELİK throttle SADECE
    # update_news_from_source'un KENDİ döngüsü içindeydi — reanalyze_missed'in
    # 3 çağrısı arasında VE bir kaynağın işi bitip sıradakine geçilirken hiç
    # bekleme yoktu (17 kaynak art arda, hiç boşluksuz). Groq'un rate limit'i
    # gerçek bir "günlük kota" değil sürekli dolan bir kova (leaky bucket) —
    # canlı ölçümle doğrulandı (x-ratelimit-reset-requests, kullanılan istek
    # başına 86.4s artıyor: 86400s/1000 RPD). Günlük toplam tüketim (TPD/RPD)
    # rahat ama burst'ler kovayı anlık boşaltıp dakikalarca 429'a çarpıyordu.
    groq_request_interval_seconds: float = 4.0

    # Ana analiz pipeline'ının dağıtıldığı Groq modelleri (virgülle ayrılmış).
    # Her modelin TPM kovası BAĞIMSIZ (10 Eyl 2026 canlı ölçümle doğrulandı,
    # ikisi de 8000 TPM) - tek modelin tüm 17 kaynağı karşılayamaması
    # (bkz. groq_pool.py docstring) buradan çözülür. Kaynak->model statik
    # ataması YOK, PooledGroqAnalyzer her çağrıda dinamik seçer. qwen/
    # qwen3.6-27b BİLİNÇLİ OLARAK YOK - content içine <think> gömüyor,
    # mevcut JSON parser'ı kırar (eski llama-3.1-8b-instant felaketiyle aynı
    # sınıf hata). Tek eleman verilirse eski tek-model davranışı korunur.
    groq_model_pool: str = "openai/gpt-oss-20b,qwen/qwen3.8-27b"
    # Taşma katmanı (7 Eki 2026): iki birincil model günlük kotada (TPD) tükenince
    # devreye girer. Birincillerin TPD'si ~200K/model, günlük talep ~440K+ idi ->
    # haberlerin ~%13'ü nötr-fallback'e düşüyordu. gpt-oss-120b AYRI bir TPD
    # havuzu (RAG/sorgu genişletmeyle paylaşılır, o yüzden yalnız taşmada
    # kullanılır). Boş bırakılırsa taşma kapanır.
    groq_overflow_model_pool: str = "openai/gpt-oss-120b"
    # Worker'ın taşma modelinde kayan 24 saatte harcayabileceği token üst sınırı.
    # 120b TPD ~200K ve RAG ile paylaşılıyor; kalan ~50K RAG'a bırakılır ki
    # üç model de dolsa bile soru-cevap hata vermesin (bu aşılırsa haberler
    # nötr-fallback'e düşer, RAG değil).
    groq_overflow_daily_token_budget: int = 150_000
    # Groq ücretsiz planı 24 Ara 2026 itibarıyla model başına 100 İSTEK/gün (10/dk,
    # 200K token/gün). Taşma modeli Soru Sor + arama genişletmeyle ortak: worker
    # en çok bu kadarını kullanır, kalanı kullanıcı özelliklerine kalır.
    groq_overflow_daily_request_budget: int = 20
    # Tek LLM isteğinde analiz edilen haber. 2 birincil model x 100 istek x 8 =
    # 1600 haber/gün; günlük alım tavanı 950 (test_source_portfolio.py).
    analysis_batch_size: int = 8
    # Parti dolmadıysa sıradaki deneme için bekleme (sn). En kötü günde bile (950 haber,
    # araya serpilmiş kısmi partiler) 200 isteklik birincil kota aşılmaz —
    # test_worst_day_fits_the_free_quota bu hesabı zorlar.
    analysis_max_wait_seconds: int = 1080

    # ── API güvenliği ──────────────────────────────────────────────────────
    # Paylaşımlı makine-makine anahtarı (X-API-Key). İnsan kullanıcılar için
    # v1.13'ten itibaren rol tabanlı yetki (users.role) tercih edilir.
    api_key: str = "dev-key-change-me"
    # Virgülle ayrılmış e-posta listesi; eşleşen kullanıcılar otomatik admin
    # sayılır (DB'ye yazmadan, okuma anında). Örn: "ben@mail.com,sen@mail.com"
    admin_emails: str = ""
    # Virgülle ayrılmış e-posta listesi; eşleşen kullanıcılar owner sayılır
    # (DB'ye dokunmadan). Owner rolü API'den ASLA atanamaz — tek kaynak bu env
    # (veya DB'ye elle yazılan role='owner'). Bkz. auth_utils.has_owner_role.
    owner_emails: str = ""
    # Bülten iptal linki HMAC secret'ı (12 Eyl 2026 güvenlik turu, bkz.
    # adapters/api/subscription_tokens.py). Boşsa api_key kullanılır — ayrı
    # tutmanın tek faydası API_KEY rotasyonunda eski maillerdeki iptal
    # linklerinin kırılmaması.
    unsubscribe_token_secret: str = ""

    # ── Logging ────────────────────────────────────────────────────────────
    log_level: str = "INFO"
    log_format: str = "json"            # "json" | "text"

    # ── CORS ───────────────────────────────────────────────────────────────
    cors_origins: str = "*"             # virgülle ayrılmış origin listesi

    # ── Email (newsletter / keyword alert / doğrulama) ─────────────────────
    # email_provider: auto (varsayılan) SMTP kimlikleri doluysa SMTP → RESEND_API_KEY
    # doluysa Resend → Console. Açık değerler (smtp/resend/console) test/hata
    # ayıklama için zorlama sağlar. Resend'in aksine SMTP domain doğrulaması
    # istemez ve TÜM alıcılara ulaşır (Resend sandbox'ı sadece hesap sahibine izin verir).
    email_provider: str = "auto"
    resend_api_key: str = ""            # boşsa (auto modda) SMTP'ye, o da boşsa console'a düşer
    email_from: str = "NexStream <no-reply@nexstream.news>"
    newsletter_hour_utc: int = 6        # günlük digest saati (06:00 UTC = 09:00 TR)
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""                 # boşsa email_from kullanılır
    smtp_starttls: bool = True
    # /contact formunun (genel + telif itirazı) ulaştığı hedef adres. Boşsa
    # POST /contact 503 döner (billing_router'ın "yapılandırılmazsa 503"
    # deseniyle aynı — sessizce console'a düşüp mesajın kaybolmasındansa).
    contact_recipient_email: str = ""

    # ── Auth / Sessions ────────────────────────────────────────────────────
    session_ttl_days: int = 30
    # Oturum cookie'sinin Secure bayrağı — prod'da HTTPS üzerinden True olmalı;
    # dev'de HTTP olduğu için False (Secure cookie HTTP'de hiç gönderilmez).
    session_cookie_secure: bool = True
    # Şifre sıfırlama linkinin hedeflediği frontend origin'i (mail içindeki link).
    frontend_url: str = "http://localhost:3000"
    password_reset_ttl_minutes: int = 60
    # E-posta doğrulama linkinin geçerlilik süresi (v1.15) — şifre sıfırlamadan
    # daha uzun: kullanıcı kayıttan hemen sonra tıklamak zorunda değil (yumuşak
    # gating, Free tier zaten tam erişimli).
    email_verification_ttl_minutes: int = 1440
    # Backend API'nin dışarıdan erişilebilir kök adresi — mail içindeki "aboneliği
    # iptal et" linki gibi doğrudan API'ye giden bağlantılar için. Prod'da nginx
    # /api/ altında proxy'lediği için gerçek domain + /api olmalı (örn. https://nexstream.news/api).
    # Prod'da ayrıca verilmezse FRONTEND_URL'den türetilir (bkz. `_reject_unsafe_production_config`).
    api_base_url: str = "http://localhost:8000"

    # ── Billing (Stripe) ───────────────────────────────────────────────────
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_pro_price_id: str = ""
    stripe_enterprise_price_id: str = ""
    # v1.11: Stripe yapılandırılmadan lokal demo için tier yükseltme simülasyonu.
    # True iken /billing/checkout ödeme almadan tier'ı anında günceller.
    # PRODUCTION'DA ASLA AÇILMAMALIDIR.
    billing_dev_mode: bool = False

    # ── Redis (cache) ──────────────────────────────────────────────────────
    redis_url: str = ""                 # örn. redis://localhost:6379/0; boş = NullCache

    # ── Piyasa ticker'ı (BİST/USD/EUR/gram altın, v2.3) ─────────────────────
    # Yahoo Finance'e her istekte gidilmesin diye CachePort üzerinden TTL'li
    # tutulur (bkz. market_router.py). Redis yoksa (NullCache) fiilen devre dışı.
    market_cache_ttl_seconds: int = 300

    # ── Arama sıralaması (recency) ──────────────────────────────────────────
    # hybrid_search skoru relevance * decay_factor olarak hesaplanır (çarpımsal
    # — additive bonus skor tavanına (1.0) takılan tam eşleşmeleri etkilemiyordu).
    # decay_factor: bugün 1.0, window_days sonra decay_floor'a lineer iner.
    search_recency_decay_floor: float = 0.5
    search_recency_window_days: int = 30

    # Sorgudaki hiçbir kelime haberlerde geçmiyorsa anlamsal sonuç ancak bu skorun üstündeyse
    # gösterilir. 25 Ara 2026'da canlı veride ölçüldü: anlamsız sorgular en çok 0,557 aldı,
    # yabancı dildeki gerçek sorgular ("minimum wage", "terremoto") 0,58 ve üstü.
    search_semantic_only_min_score: float = 0.57

    # ── Sorgu genişletme (LLM ile ilişkili terim üretme) ──────────────────────
    # false → sorgu genişletme komple kapanır; worker/haber analizi etkilenmez,
    # sadece arama eski (genişletmesiz) haline döner.
    search_query_expansion_enabled: bool = True
    search_query_expansion_daily_budget: int = 10   # süreç başına; gpt-oss-120b hakkı 100 istek/gün ve "Soru Sor" ile ortak

    # ── RAG soru-cevap (roadmap #13) ────────────────────────────────────────
    # Kanıt kapısı eşiği: hybrid_search/get_story_cluster skoru bu değerin
    # altındaki adaylar Groq'a hiç gönderilmez (NewsService.answer_question).
    # 0.5 varsayımıydı, 27 Ağu 2026'da canlı QA'da İLK gerçek kalibrasyon
    # verisiyle 0.4'e indirildi: "İsrail Türkiye savaşı çıkar mı?" sorusuna
    # doğrudan ilgili bir haber ("İsrailli bakandan Türkiye açıklaması!")
    # arama sayfasında %46 (0.46) skorla listeleniyordu — gerçekten ilgili
    # olduğu halde 0.5 eşiği yüzünden RAG'a hiç girmiyor, "bilgim yok"
    # dönüyordu. Hâlâ TEK bir veri noktasına dayanıyor — daha fazla gerçek
    # soruyla (özellikle alakasız adayların ne skorla geldiğini de gözlemleyip
    # yanlış-pozitif riskini kontrol ederek) yeniden kalibre edilmeli.
    rag_retrieval_threshold: float = 0.4

    # RAG tam metin zenginleştirmesi (7 Eki 2026, spec 2026-10-07-rag-tam-metin-design.md).
    # Kanıt paketindeki en iyi `rag_fetch_top_n` haberin makale gövdesi soru anında çekilir,
    # soruyla en alakalı pasajlar (haber başına `rag_passage_token_budget` token) LLM'e verilir.
    # 120b'de RAG payı ~50K token/gün: ham tam metin günde ~10 soruya mal olurdu, o yüzden pasaj
    # seçimi şart. Metin DB'ye YAZILMAZ (telif kararı), yalnız kısa TTL'li cache'te yaşar.
    rag_fetch_enabled: bool = True                 # kapatma anahtarı (RAG_FETCH_ENABLED=false)
    rag_fetch_top_n: int = 2
    rag_passage_token_budget: int = 450            # haber başına
    rag_fetch_timeout_seconds: float = 4.0         # haber başına
    rag_fetch_total_timeout_seconds: float = 6.0   # soru başına toplam
    rag_fetch_cache_ttl_seconds: int = 3600
    rag_fetch_failure_ttl_seconds: int = 300       # engelleyen kaynak her soruda yeniden denenmesin
    rag_fetch_max_bytes: int = 1_500_000

    # ── Retention (eski haber temizliği) ────────────────────────────────────
    # ChromaDB'den eski vektörleri kaldırır (Postgres etkilenmez, reindex ile geri gelir).
    chroma_retention_days: int = 90      # 0 = kapalı
    # Postgres'ten KALICI silme — yıkıcı, varsayılan kapalı, bilinçli açılmalı.
    db_retention_days: int = 0           # 0 = kapalı
    retention_hour_utc: int = 4          # newsletter'dan (05:00 UTC) önce çalışır
    # Güvenlik günlüğü (security_events) saklama süresi — IP/e-posta/UA içerir,
    # KVKK gereği sonsuz tutulmaz (13 Eyl 2026). 0 = temizleme kapalı.
    security_events_retention_days: int = 90
    usage_logs_retention_days: int = 90  # 0 = kapalı

    # ── TLS sertifika izleme (16 Ara 2026) ──────────────────────────────────
    # nginx'in SUNDUĞU sertifikanın kalan gününü ölçer (bkz. tls_expiry_job.py).
    # Boş = kapalı (dev'de nginx yok); prod compose `nginx` verir. SNI adı
    # FRONTEND_URL'nin host'undan türetilir.
    tls_probe_host: str = ""
    tls_probe_port: int = 443
    tls_probe_interval_seconds: int = 6 * 3600
    tls_probe_retry_seconds: int = 120   # bağlantı hatasında (nginx henüz açılmadı)
    tls_probe_timeout_seconds: float = 10.0

    # ── Ham veri export (v1.16, Enterprise özelliği) ────────────────────────
    # Tek istekte döndürülen üst satır sınırı — runaway sorgudan/yanıttan korur.
    export_max_rows: int = 20000

    # ── WebSocket bağlantı tavanı (v1.18 güvenlik denetimi) ─────────────────
    # Tek bir Pro+ hesabın (veya toplamda tüm istemcilerin) sınırsız /ws/feed
    # bağlantısı açıp belleği/CPU'yu tüketmesini engeller.
    ws_max_connections_per_user: int = 5
    ws_max_total_connections: int = 500

    # ── Hata takibi (v2.4, tek-operatörlük) ─────────────────────────────────
    # Sentry'nin ücretsiz hosted katmanı — VPS'e YENİ bir servis/RAM eklemiyor
    # (SaaS), diğer opsiyonel entegrasyonlarla (Redis/HuggingFace/Resend) aynı
    # desen: boş = devre dışı, kod hiç Sentry'ye dokunmaz. `sentry_traces_sample_rate`
    # düşük tutuldu (performans izleme, tek-operatörlük bir projede ikincil öncelik,
    # sadece hata event'leri asıl değerli olan).
    sentry_dsn: str = ""
    sentry_traces_sample_rate: float = 0.05

    # ── Web push bildirimleri (VAPID, v2.5) ─────────────────────────────────
    # Kriptografik anahtar çifti — 3. parti hesap gerektirmez (`npx web-push
    # generate-vapid-keys` ile üretildi). Boşsa build_web_push() None döner,
    # NewsService push adımını tamamen atlar (diğer opsiyonel entegrasyonlarla
    # aynı desen: boş = devre dışı, kod hiç dokunmaz).
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:no-reply@nexstream.news"

    @property
    def admin_email_set(self) -> set[str]:
        """ADMIN_EMAILS değerini normalize edilmiş (küçük harf) set'e çevirir."""
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    @property
    def owner_email_set(self) -> set[str]:
        """OWNER_EMAILS değerini normalize edilmiş (küçük harf) set'e çevirir."""
        return {e.strip().lower() for e in self.owner_emails.split(",") if e.strip()}

    @model_validator(mode="after")
    def _reject_unsafe_production_config(self) -> "Settings":
        """`ENVIRONMENT=production` iken bilinen dev-only/zayıf değerlerle açılmayı reddeder.

        Güvenlik denetiminde bulunan dört madde tek yerde toplandı: unutulmuş
        varsayılan API_KEY, açık kalmış billing dev-mode simülasyonu, wildcard
        CORS ve HTTP üzerinden gönderilen session cookie. Dev/test ortamında
        `environment` varsayılanı "development" olduğu için bu kontrol hiç
        çalışmaz — sadece prod compose'un açıkça set ettiği ortamda devrededir.
        """
        if self.environment != "production":
            return self
        problems = []
        if self.api_key in ("", "dev-key-change-me"):
            problems.append("API_KEY varsayılan/boş bırakılmış")
        if self.billing_dev_mode:
            problems.append("BILLING_DEV_MODE açık kalmış (ücretsiz sınırsız yükseltme)")
        if self.cors_origins.strip() == "*":
            problems.append("CORS_ORIGINS wildcard (*) — gerçek domain'e sabitlenmeli")
        if not self.session_cookie_secure:
            problems.append("SESSION_COOKIE_SECURE=false — prod'da True olmalı")
        if not _is_public_url(self.frontend_url):
            # 24 Ara 2026: worker'a FRONTEND_URL hiç geçilmemişti, maillerdeki
            # "siteye git"/"aboneliği iptal et" linkleri localhost'a gidiyordu.
            problems.append("FRONTEND_URL boş/localhost — mail linkleri kırık olur")
        if problems:
            raise ValueError(
                "Production güvenlik kontrolü başarısız, uygulama başlatılmıyor: "
                + "; ".join(problems)
            )
        if not _is_public_url(self.api_base_url):
            self.api_base_url = f"{self.frontend_url.rstrip('/')}/api"
        return self


settings = Settings()
