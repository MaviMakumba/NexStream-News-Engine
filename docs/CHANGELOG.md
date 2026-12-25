# Changelog

Yeniler üstte, madde başına bir iki satır. Ayrıntılı eski günlük: [arsiv/changelog-tam.md](arsiv/changelog-tam.md). Koddaki eski olay anlatımları: [arsiv/kod-anilari.md](arsiv/kod-anilari.md).

## 26 Aralık 2026: temizlik

- Sunucu adresi repodan ve herkese açık Actions loglarından çıktı, artık ortam secret'ında.
- Bitmiş uygulama planları, eski Streamlit paneli ve kullanılmayan fonksiyonlar silindi.
- Koddaki tarihli olay anlatımları kısaltıldı, özgün hâlleri arşive taşındı. Site davranışı değişmedi.
- Testlerde tekrar eden kurulum/temizlik kodu ortaklaştırıldı (`tests/support.py`).

## 26 Aralık 2026: arama ve hesap

- Hesap sayfasından isim ve şifre değiştirilir. Şifre değişince diğer cihazlar çıkış yapar, API anahtarı iptal olur.
- Anlamsız arama ("asdfgh") artık boş döner: haberlerde hiçbir kelimesi geçmeyen sorguda yalnız güçlü anlam eşleşmesi gösterilir. Eşik canlı veride ölçüldü.
- Türkçe karaktersiz arama çalışır: "fenerbahce maci" → "fenerbahçe maçı".
- Arama kartında konu ve duygu etiketi.

## 24 Aralık 2026: tam tarama

**Haber hattı**
- Akış yavaştı: Groq ücretsiz sınırı model başına 100 istek/güne inmişti, worker haber başına bir istek atıyordu. Haber artık hemen kaydedilir, analiz 8'li partiyle sonradan gelir (PR #276).
- Analiz döngüsü kısmi partiden sonra 18 dakika uyuyordu; parti dolunca uyanır.
- Guardian ve CoinDesk sunucudan reddediliyordu, yeniden çekiliyor. CNN Türk saatleri 3 saat ileriydi, düzeltildi.

**Güvenlik ve izleme**
- Şifre sıfırlama ve doğrulama maillerine alıcı başına saatlik sınır; anonim aramaya günlük yapay zeka bütçesi.
- Mail linklerindeki token ve e-postalar loglara yazılmaz. Ölçüm (PostHog) çerezsiz çalışır ve sayfa açıldıktan sonra yüklenir.
- Frontend imajından npm çıkarıldı (tarayıcının bulduğu açıklar onun paketlerindeydi), Node 24'e geçildi, uygulama container'larına `no-new-privileges`.
- İzleme imajları sabit sürüme bağlandı. nginx ve yedek logları Loki'ye gider; analiz kuyruğu için ölçüm ve alarm.
- PostHog'a giden adreslerden token'lar silinir. Belgelerdeki gerçek IP ve e-postalar maskelendi. Git geçmişi gitleaks ile tarandı: anahtar sızıntısı yok.

**Arayüz**
- Mail linkleri localhost'a gidiyordu, düzeldi. Geçici hatada oturum kapanması, filtre yarışı, boş/hata mesajları, 404 sayfası, Geri tuşu, çift tıklama, 20 mesajlık sohbet sınırı, piyasa yüzdesi.
- 10 temada kontrast; klavye, tema ve davranış testleri CI'da.

**Tarama sonrası kalanlar**
- Anlık uyarı, plan düşünce ya da hesap kapanınca kesilir; bildirim metni abonenin dilinde.
- Eski haberde "N kaynak" rozeti ile panel aynı sayıyı gösterir; "İran" araması iki kelimeye bölünmez.
- Mail bağlantısı token'ları DB'de hash'li; CSV'de formül çalışmaz; IPv6 ziyaretçi ağ başına sayılır; giriş sonrası dış siteye yönlendirme ve bildirim adresi süzgeci sıkılaştırıldı.
- Kolona sığmayan girdi 500 yerine 400; admin kullanıcı listesi 100 kişiden sonrasını da yükler.
- Bülten günde tam bir kez gider; gönderim saatinde sunucu yeniden başlıyorsa 6 saat içinde telafi edilir.
- Kafka, Chroma ya da embedder kapalıyken API yine açılır, onlar gelince kendiliğinden bağlanır.
- Bağımlılıklar güncellendi; sürümü açık bırakılan paketler sabitlendi.

**Kod**
- `hybrid_search` ve `answer_question` küçük adımlara bölündü (karmaşıklık 41 → 15 altı); eski ve yeni sürüm 14.500 sonuçta birebir aynı.

**Depo**
- README ve CLAUDE.md kısaltıldı, eski planlar ve günlükler `docs/arsiv/` altına taşındı. Dependabot ayda bir, gruplu.

## Ekim - Aralık 2026

- Prod Google Cloud'a taşındı, SSH ile otomatik deploy ve dış izleme (PR #275).
- nginx yenilenen sertifikayı kendisi yükler, süre alarmı (PR #268). Log rotasyonu (PR #226).
- Tanıtım videosu (PR #225). "Soru Sor" konu terimi ve soru kalıbı düzeltmesi (PR #210).
- İmajlar CI'da üretilir (PR #199). "Soru Sor" makalenin tamamını okur, isimleri doğrular (PR #200-202).

## Sürümler

| Sürüm | Odak |
|---|---|
| v1.2 | Hibrit arama, 11 kaynak, dashboard, health |
| v1.3 | Sertleştirme: Settings, logging, auth, rate limit, CORS |
| v1.4 | Performans: async scrape, batch, index'ler, pub_date |
| v1.5 | AI: NER, konu, trending, semantik dedup, reanalyze |
| v1.6 | Production: Nginx + HTTPS, Prometheus + Grafana + Loki, backup |
| v1.7 | WebSocket, bülten + keyword alert, public API v1, RSS, abonelik |
| v1.8 | 17 kaynak, ilişki grafı, kalite + güvenilirlik skoru, LLM fallback |
| v1.9 | Kullanıcı hesapları, katmanlı API, analytics, Stripe, Redis, sponsor |
| v1.10 | Sinematik tema Next.js frontend (9 tema), tam i18n, Kafka dayanıklılığı |
| v1.11 | Billing dev mode, rol tabanlı admin, self-service kullanım paneli, kişisel API anahtarları, proje geneli clean-code |
| v1.12 | Responsive UI, WCAG AA erişilebilirlik, SEO, tema performans profilleri |
| v1.13 | Rol hiyerarşisi (user / moderator / admin) |
| v1.14 | Tier-gating sunucu tarafında gerçekten kilitli (arama tavanı, ilişki grafı, canlı akış) |
| v1.15 | E-posta doğrulama akışı |
| v1.16 | Ham veri export (Enterprise), canlı dashboard liste enjeksiyonu |
| v1.17 | Kapsamlı güvenlik denetimi & sertleştirme (auth, injection, secrets, DoS, bağımlılıklar) |
| v1.18 | Kafka→Redpanda geçişi (ARM-uyumlu), kurulabilir PWA, Dependabot, şifreli/offsite yedek, WebSocket bağlantı tavanı |
| v1.19 | Public arama endpoint'indeki son bilinen rate-limit boşluğu kapatıldı |
| v2.0 | Public launch: RAM optimizasyonlu deploy, ücretsiz katman bulut VPS + gerçek domain + TLS |
| v2.1 | Owner rolü, kademeli rol yönetimi, gerçek e-posta gönderimi (SMTP) |
| v2.1.1 | Canlı güvenlik incelemesi: Groq model değişimi, WebSocket düzeltmesi, nginx header düzeltmesi, Türkçe arama skoru düzeltmesi, `main` senkronizasyonu |
| v2.2–v2.3 | Arama sorgu genişletme (Groq ile ilişkili terimler), kaydet/sonra oku, corroboration rozeti, tarayıcı-yerel TTS, story cluster, moderatör kullanıcı banlama, sıralanabilir admin tabloları |
| v2.4 | Hata takibi + ürün analytics: Sentry (backend) ve PostHog (frontend), ikisi de tamamen opsiyonel |
| v2.5 | Web push bildirimleri — mevcut keyword-alert eşleşmesinin ikinci teslimat kanalı |
| v2.6 | Kanıta dayalı RAG soru-cevap (`/api/v1/news/ask`) — deterministik kanıt kapısı, soru başına en fazla 1 Groq çağrısı |
