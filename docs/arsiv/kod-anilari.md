# Kod anıları

Kodun içinde duran olay anlatımlarının özgün hâli: hangi hata ne zaman, nasıl bulundu.
26 Aralık 2026'da yorumlar kısaltılırken buraya taşındı. Güncel kural için koda bak; burası yalnız tarihçe.

## `frontend/app/account/page.tsx`

Anahtar kelime chip'leri (26 Ağu 2026) — eskiden tek bir virgülle-ayrılmış
free-text input'tu ("gram altın" yazarken yanlışlıkla araya virgül kaçması
"gram" ve "altın"ı AYRI iki anahtar kelimeye bölüyordu, "altın" tek başına
da alakasız haberlerle eşleşiyordu — bkz. subscriber_matching.py). Şimdi
her kelime/ifade kendi atomik chip'i, birbirine karışmıyor.

Bülten tercihleri (v2.1.1) — id: anasayfadaki "Bülten" özellik kartı
(18 Eylül 2026) buraya #newsletter ile geliyor, sayfanın en
üstünde bırakmak yerine doğrudan bu karta kaydırır.

12 Eyl 2026: backend doğrulanmamış adresle aboneliği 403 ile reddediyor
(başkasının adresiyle hesap açıp digest spam'i başlatmak mümkün olmasın)
— kullanıcı "Kaydet"e basıp hata görmek yerine nedenini baştan görsün.

Ham veri export (v1.16, Enterprise) — id: anasayfadaki "Ham Veri
Export" kartı #export ile buraya kaydırır (18 Eylül 2026). Sadece
Enterprise kullanıcıda render edilir — diğerlerinde hedef element
yok, tarayıcı sayfanın tepesinde kalır (mevcut davranışla aynı,
regresyon değil).

## `frontend/app/admin/contact-messages/page.tsx`

Admin iletişim mesajları sayfası (roadmap madde 26, 11 Eylül 2026).
/contact formundan gelen mesajlar artık DB'ye de yazılıyor — e-posta
spam'e düşse/gecikse/başarısız olsa bile mesaj burada kaybolmadan görülür.
Erişim: sponsors sayfasıyla aynı desen — moderator+admin session'ı ile
otomatik yüklenir, session'sız kullanıcı için paylaşımlı API anahtarı.
Okundu işaretleme hassas bir mutasyon değil, moderator da yapabilir
(backend'de sponsor CRUD'un aksine require_admin yok).

## `frontend/app/admin/layout.tsx`

Tabs — dar ekranda 5 sekme (Kullanıcılar..Güvenlik) yan yana
container'dan taşıyordu; `body`'deki global `overflow-x: hidden`
(globals.css) bu taşmayı sayfa kaydırmasına çevirmek yerine
SESSİZCE KIRPIYORDU — İletişim/Güvenlik sekmeleri mobilde hiç
görünmüyor, dokunulamıyordu (18 Eylül 2026, kullanıcı bulgusu).
Fix: sekme çubuğunun KENDİSİ yatay kaydırılabilir (yatay scroll
page'e değil bu div'e hapsedilir), her sekme flexShrink:0 ile
sabit genişliğini korur.

## `frontend/app/admin/security/page.tsx`

Admin güvenlik günlüğü (13 Eylül 2026) — backend `GET /admin/security-events`.
12 Eylül olayında "bu IP hangi hesapları açtı / bu hesap hangi IP'lerden
girdi / kim brute force yedi" soruları nginx logu + DB zaman damgası
eşleştirerek cevaplandı; artık tek ekran. Erişim deseni contact-messages
sayfasıyla aynı: moderator+ oturumu otomatik, yoksa paylaşımlı API anahtarı.

## `frontend/app/dashboard/ask/page.tsx`

"Haberdar et" önerisi için takip edilecek konu SOHBETİN İLK sorusundan
gelir, o an kanıtsız kalan son mesajdan DEĞİL — 27 Ağu 2026'da canlıda
bulundu: çok turlu bir sohbette "sence tekrar yükselir mi?" gibi bir
takip sorusu tek başına hiçbir konu bilgisi taşımıyor, keyword olarak
eklenince tamamen işlevsiz kalıyordu. İlk soru genelde asıl konuyu
taşır, takipler ona atıfla devam eder.

İlk mount'ta messages.length zaten 0'dan değişir (effect dependency
array'i ilk render'da da bir kere çalışır) — boş bir sohbette "en alta
kaydır" yapılacak bir şey yokken sayfa navigasyonunda kullanıcıyı
hafifçe aşağı kaydırıyordu (18 Eylül 2026, kullanıcı bulgusu: "Soru
Sor"a basınca sayfa normalden aşağı atıyor). `block: "nearest"` ayrıca
sadece mesaj listesinin kendi scroll container'ını kaydırır, sayfanın
geri kalanını etkilemez.

## `frontend/app/globals.css`

── Day (clean / readable, DEFAULT) ─────────────────────────────────
18 Eylül 2026: "çok AI/generic duruyor" geri bildirimi üzerine paleti
editoryal bir kimliğe (gazete kırmızısı vurgu + Newsreader serif başlık
fontu) yenilendi. Bilinçli olarak sayfa-özel bir sınıfa DEĞİL — doğrudan
bu temaya yazıldı, kullanıcı "temalar değiştikçe sayfanın değişmesi güzel
bir özellik, kalsın" dedi (yani anasayfa da dashboard/admin gibi
diğer 9 tema seçiliyken kendi kimliğini korur, sadece Day aktifken bu
editoryal görünüm devreye girer).
Arka plan: sıcak/glare'siz beyaz — pure white'ın telefon ekranında "buz
parlaması" yaptığı 21 Ağu 2026 kullanıcı testinde bulunmuştu, o sıcaklık
seviyesi korunuyor (bkz. eski #f3f1ec), sadece ton tazelendi. Text/accent
kontrastı WCAG AA'yı koruyacak şekilde ayarlandı.

overflow-x burada da tekrarlandı (1 Eyl 2026) — body'deki tek başına
çoğu tarayıcıda yeterli (spec'e göre viewport'a "propagate" ediyor) ama
mobil Safari'nin bu konuda bilinen tutarsızlıkları var. İkisi birden,
ileride benzer bir taşma (bkz. NewsCard.tsx entity chip düzeltmesi) tekrar
sızarsa bile sayfanın yatay kaymasına karşı ek bir güvenlik katmanı.

Kart footer aksiyonları (İlgili / Kaynaklar / Dinle / Kaydet). Eskiden
çıplak emoji + var(--text3), arka plan/kontur yoktu — 9 temanın hiçbirinde
"buton" gibi okunmuyordu, kaydet ikonu özellikle küçük ve fark edilmezdi
(20 Ağu 2026'da kullanıcı bulgusu). Emoji glifin kendi rengi CSS `color`
ile değiştirilemediği için görünürlük emoji rengine değil bu chip'in
zemin+kontur+boyutuna dayanıyor. Zemin opaklığı bilinçli olarak DÜŞÜK
(.10) tutuldu: koyu temalarda zaten yüksek kontrast var (text2 zemine
göre 6.5–9:1), gündüz temasında ise yüksek opaklık tam tersi etki yapıp
kontrastı düşürüyordu (relative-luminance ile doğrulandı — bkz. CLAUDE.md
"WCAG Kontrast Yöntemi").

MOBİL / DOKUNMATİK SERTLEŞTİRME (29 Eylül 2026 mobil kullanılabilirlik turu)
Tek noktadan, bileşenlere dokunmadan: yeni bir input/buton/link eklendiğinde
de otomatik uygulanır. Doğrulama: `npm run test:mobile` (e2e/mobile-usability).

## `frontend/app/layout.tsx`

Her sayfa kendi (sorgu parametresiz) URL'ini canonical ilan eder — Search Console
"standart sayfa olmadan kopya" uyarısı (7 Eki 2026, anasayfa). "./" metadataBase
ile sayfanın kendi yoluna çözülür.

Day temasının --bg'siyle senkron (18 Eylül 2026 yenilemesi) — mobil
tarayıcı chrome/status bar rengi. Diğer 9 sinematik temanın ayrı ayrı
bir themeColor'ı yok (bilinçli basitleştirme), bu yüzden sadece
varsayılan (Day) ile eşleşmesi yeterli.

## `frontend/app/page.tsx`

"825+" idi — bu bir ölçüm değil, çok eski (v1.11 öncesi) bir hata anındaki
ChromaDB indeks sayısıydı, koda sabit yazılmış kalmıştı (18 Ağu 2026'da
kullanıcı "bu sayılar ne zamandan kalma" diye sorunca fark edildi). İkisi de
public/auth'suz uçlar — kayıt/giriş gerektirmiyor.

Hero — sol: manşet + CTA, sağ: GERÇEK verilerle beslenen canlı akış
(LiveWireStrip) — ürünün "sürekli canlı besleme" farkını süsle değil
fonksiyonla gösteriyor (18 Eylül 2026 yenileme). auto-fit grid: dar
ekranda tek sütuna düşer, sabit bir breakpoint gerekmez (Features/
Pricing bölümleriyle aynı, kanıtlanmış desen).

Kayıt/giriş gerektirmez — sayfanın altındaki canlı arama demosuna kaydırır.
Önceden ikisi de /dashboard'a gidiyordu (giriş yapmış kullanıcıda hem
birincil hem ikincil buton aynı yere), "Demo Görüntüle" fiilen "Panele
Git"in kopyasıydı — 18 Ağu 2026'da kullanıcı bulgusu.

"Bir haber kartında neler var" — kullanıcıların Kaydet/güvenilirlik
skoru/Sor'u fark etmediği geri bildirimi üzerine eklendi (18 Eylül
2026). Gerçek bir kartın statik kopyası + numaralı pin'ler.

Bülten/Export/İletişim gerçek bir hedefe gidiyor (/account,
/contact) — kullanıcı bunları "sadece anlatmakla kalmayıp
faydalanabilsinler" istedi, o yüzden tıklanabilir (18 Eylül
2026). İlk üç özellik tek bir sayfa değil, tüm deneyime yayılan
davranışlar — onlar statik kart olarak kalıyor.

## `frontend/app/security/page.tsx`

/terms ve /privacy ile birebir aynı iskelet — içerik lib/legal-content.ts'te
(12 Eyl 2026 güvenlik turu: sorumlu ifşa kanalı + izinsiz test yasağı,
/.well-known/security.txt'nin Policy alanı buraya işaret eder).

## `frontend/components/CardSpotlight.tsx`

Anasayfa — "bir haber kartında neler var" bölümü (18 Eylül 2026 yenileme,
18 Eylül 2026'da kullanıcı geri bildirimiyle genişletildi: Dinle/İlgili
haberler/Habere git de eklendi, üst meta satırı — kaynak/haber tipi/duygu
durumu/anahtar kelimeler — tek bir açıklama cümlesiyle kapsandı, Sor için
minik bir örnek diyalog eklendi). Gerçek bir kartın statik bir kopyasını
gösterip her butonu numaralı pin'lerle işaretliyoruz — pin'ler
işaretledikleri düğmeye/rozete göreceli konumlandığı için (page-wide bir
bağlantı çizgisi değil) herhangi bir genişlikte kırılmadan çalışır.

## `frontend/components/Footer.tsx`

Paylaşılan footer — 18 Eylül 2026'ya kadar sadece anasayfada (page.tsx
içine gömülü) vardı, kullanıcı bulgusu: /privacy, /terms, /contact gibi
arama motorundan doğrudan gelinebilecek public sayfalarda site keşfi için
hiçbir yol yoktu. Bilinçli olarak dashboard/hesabım/admin gibi giriş
gerektiren "app" sayfalarına EKLENMEDİ — yoğun/işlevsel ekranlarda footer
eklemek çoğu profesyonel SaaS'ta (Gmail, Notion, Linear) yapılmayan bir
şey, gereksiz kalabalık.

flexWrap: dar ekranda 7 link tek satıra sığmıyordu, body'deki
global overflow-x:hidden taşan kısmı sayfa kaydırmasına
çevirmek yerine kırpıyordu (18 Eylül 2026).

## `frontend/components/LiveWireStrip.tsx`

Anasayfa hero'sunun sağ paneli — ürünün asıl farkını (sürekli canlı
besleme) süs olarak değil GERÇEK veriyle gösterir (18 Eylül 2026 yenileme).
Gerçek WebSocket canlı akışı (/ws/feed, bkz. useLiveFeed.ts) Pro-özel —
anonim ziyaretçide "kilitli" ekranı gösterirdi, bu da pazarlama sayfasının
tam anlatmaya çalıştığı şeyi (ürünün ne yaptığını) baştan kilitlerdi. Onun
yerine tamamen public olan /feed.xml'i periyodik çekiyoruz (footer'daki
"RSS" linkiyle aynı uç) — dürüst, kota/oturum gerektirmez.

## `frontend/components/NavbarImpl.tsx`

Basit prefix-match ("/dashboard/search" de "/dashboard"ı prefix olarak
içerir) "Haberler" ile "Arama"/"Soru Sor"un AYNI ANDA aktif görünmesine
yol açıyordu — bu üç link kardeş sayfalar, hiyerarşi değil (18 Eylül
2026, kullanıcı bulgusu). En UZUN (en spesifik) eşleşen href kazanır;
"/admin/users" gibi tek link altında gerçekten alt sayfaları olan
(ileride eklenebilecek) durumlar için davranış aynı kalır.

OPAK arka plan (glass DEĞİL): yarı saydam panelde arkadaki sayfa içeriği
yazıların üstüne biniyordu (29 Eyl 2026 mobil tur). Yükseklik/scroll
kuralları .mobile-menu-panel'de (100dvh — iOS adres çubuğu payı).

## `frontend/components/NewsCard.tsx`

Güven rozeti hover metni — 31 Ağu 2026'da kullanıcı fark etti: eskiden HER
haberde AYNI statik yüzdeleri yazıyordu ("%45 kaynak güvenilirliği" gibi),
o haberin GERÇEKTEN kaç puan aldığını göstermiyordu. Artık backend'in
gönderdiği gerçek dökümü (`trust_breakdown`) kullanıyor — hesabın kendisi
tek doğruluk kaynağı olan `domain/scoring/trust.py::trust_score_breakdown`'da,
burada sadece MAX puanlar (35/45/20, ağırlıkların kendisi) elle senkronize.
`trust_breakdown` eksikse (ör. deploy öncesi cache'lenmiş eski bir yanıt)
eski statik metne düşülür — kart hiç kırılmasın diye.

"Kaynaklar" panelini kaynak ADINA göre tekilleştirir (24 Ağu 2026, kullanıcı
geri bildirimi: panel İlgili Haberler'in bir kopyası gibi duruyordu). Aynı
kaynaktan birden fazla makale eşleşirse (semantik + entity-overlap birleşimi)
sadece EN YÜKSEK skorlu olan gösterilir — backend zaten skora göre azalan
sıralı döndürüyor, o yüzden ilk görülen kazanır.

Entity chips — tıklayınca arama sayfasına gider (TrendingPills'in
kullandığı aynı router.push deseni, 25 Ağu 2026).
maxWidth+ellipsis (1 Eyl 2026, kullanıcı bulgusu — iPhone 12, dikey
mod): .badge class'ı white-space:nowrap + flex-shrink:0 kullanıyor
(kısa sabit metinli rozetler — "71/100" gibi — için doğru davranış).
Ama entity isimleri KEYFİ uzunlukta olabiliyor (uzun kişi/kurum/yer
adı) — chip hiç kırılmadığı/küçülmediği için doğal genişliğinde
kalıp kartın dışına taşıyordu, bu da SAYFAYI viewport'tan geniş
yapıp yatay kaydırmaya yol açıyordu. Global .badge class'ı yerine
(diğer kısa-metinli rozetleri bozmamak için) SADECE burada bir üst
sınır + kısaltma ekleniyor.

Footer — flexWrap (1 Eyl 2026, kullanıcı bulgusu): dar ekranda
İlgili+Kaynaklar+Sor+Dinle+Kaydet+Habere git tek satıra sığmıyor,
taşıyordu (entity chip taşmasıyla AYNI sınıf bug — bkz. yukarıdaki
not — ama bu sefer .icon-chip'in kendisi değil, kapsayan satırın
hiç flexWrap'ı yoktu). Habere git linki marginLeft:auto ile hangi
satıra düşerse o satırın sonuna yaslanmaya devam ediyor.

Story cluster — "bu haberi kim nasıl anlatıyor" (v2.2). 24 Ağu 2026'da
tam makale kartı listesinden kaynak-adı rozetlerine (pill) çevrildi —
eski hali İlgili Haberler panelinin görsel bir kopyası gibi duruyordu.
Her pill hâlâ o kaynaktaki spesifik makaleye link veriyor, sadece
görünüm karttan pill'e indi.

## `frontend/components/TrendingPills.tsx`

maxWidth+ellipsis: NewsCard'daki entity chip taşma düzeltmesiyle
(24 Ağu/1 Eyl 2026) aynı sınıf risk — trending isimleri de
keyfi uzunlukta olabiliyor (uzun kurum/yer adı), sabit
genişlik olmadan pill kartın dışına taşıp yatay kaydırmaya
yol açabiliyordu (18 Eylül 2026).

## `frontend/lib/api.ts`

v2.6 — RAG soru-cevap (roadmap #13). article_id null ise genel mod.
`language` opsiyonel — arayüzün kesin bildiği dil, backend'in kanıt-yok
şablonu için kullandığı karakter-sezgisi yerine geçer (27 Ağu 2026 bug'ı:
aksansız Türkçe soruda TR sitede İngilizce cevap geliyordu).

## `frontend/lib/auth-context.tsx`

bfcache (back-forward cache) düzeltmesi: tarayıcı geri/ileri tuşuyla bu
sayfaya dönerse, sayfa yeniden mount OLMADAN önceki JS durumu dondurulup
aynen geri getiriliyor — yani logout() sonrası `user`'ı null yapıp
localStorage'ı temizlesek bile, kullanıcı çıkış yapıp başka bir sayfaya
gidip GERİ tuşuna basınca bfcache eski (giriş yapılmış) React durumunu
aynen gösteriyordu; mount effect'i tekrar çalışmadığı için `/auth/me`
hiç yeniden sorulmuyordu (18 Ağu 2026'da kullanıcı bulgusu). Gerçek bir
yetki açığı değil — çerez sunucuda zaten geçersiz, herhangi bir API isteği
401 alır — ama kullanıcıya YANLIŞ ŞEKİLDE hâlâ giriş yapılmış gösteriyordu.
`pageshow`'un `persisted` bayrağı tam bu durumu (bfcache restore) yakalar.

## `frontend/lib/i18n.ts`

── Admin: iletişim mesajları (roadmap #26, 11 Eylül 2026) ──
contactCategoryGeneral/contactCategoryTakedown zaten yukarıda ("Contact
/ Telif itirazı" bölümü) tanımlı — /contact formuyla PAYLAŞILIYOR.

## `frontend/lib/legal-content.ts`

Güvenlik politikası / sorumlu ifşa (12 Eyl 2026 güvenlik turu). Bir "güvenlik
araştırmacısı" prod'da izinsiz test yapıp (brute force, başkası adına
abonelik) bulgularını ücret karşılığı "teslim etmek" için mail attı. Bu sayfa
+ /.well-known/security.txt: (1) iyi niyetli bulgular için tek kanalı
tanımlar, (2) ödül programı olmadığını açıkça söyler, (3) izinsiz testin
yasak ve loglandığını belirtir — hem caydırıcı hem gerekirse kanıt.

## `frontend/lib/types.ts`

v2.10 — /contact formundan gelen mesajlar (roadmap #26). E-posta spam'e
düşse/gecikse bile mesaj burada (admin panelde) görülebilir kalır.
Güvenlik günlüğü satırı (13 Eyl 2026) — backend security_events.

## `frontend/lib/useLiveFeed.ts`

BASE prod'da göreli bir yol olabilir (`/api`, bkz. NEXT_PUBLIC_API_URL —
nginx aynı origin üzerinden proxy'liyor). Göreli bir string doğrudan
`new WebSocket()`'e verilirse tarayıcı sayfanın şemasını (https) miras
alır ve "scheme ws/wss olmalı" SyntaxError'ı ATAR (senkron, try/catch'siz
yakalanmazsa efekt sessizce çöker) — 18 Ağu 2026'da canlıda böyle bulundu,
/ws/feed hiç bağlanamıyordu. BASE mutlak (http/https) değilse
window.location'dan ws(s):// açıkça inşa ediyoruz.

## `src/adapters/analysis/common.py`

Analyzer'lar arası paylaşılan prompt + JSON ayrıştırma + nötr fallback.
Groq ve HuggingFace analyzer'ları aynı sözleşmeyi üretsin diye tek noktadan beslenir.
31 Ağu 2026 (roadmap #25, TPD maliyeti düşürme): şablon metni ~278 token'dan
~192 token'a sıkıştırıldı — aynı alan sözleşmesi, aynı sentiment kalibrasyon
örnekleri (breakthrough/victory, disaster/death/crisis vb.), sadece madde
işaretleri ve tekrarlayan kelimeler kırpıldı. Bu, makale içeriğinden BAĞIMSIZ
sabit ek yük olduğu için her tek Groq çağrısında garanti tasarruf — haber
başına ~86 token, günlük ~206 haber hacminde ~%9 TPD kazancı (bkz. CLAUDE.md
BİLİNEN NOTLAR "TPD kotası" notu). Daha fazla sıkıştırma denenmedi: JSON
şema uyumunun bozulma riski (yeniden deneme = daha FAZLA token) kazancı
aşabilir, bu yüzden bilinçli olarak dengeli bir noktada durduruldu.

Tek istekte N haber. Groq'un bağlayıcı sınırı artık token değil İSTEK
sayısı (model başına 100/gün, 24 Ara 2026) — şablon da N habere bölünür.
Metinler JSON dizgesi olarak gider: haber metni sınırlayıcı taklit edemez.

## `src/adapters/analysis/groq_analyzer.py`

Groq LLM adapter'ı — birincil analyzer (openai/gpt-oss-20b, v2.1.1'de değişti).
Tek prompt'ta sentiment + entities + topic + summary üretir (maliyet: 1 istek/haber).
Rate limit (429) yanıtında Retry-After header'ına uyar; 5 deneme sonrası
AnalysisError fırlatır (FallbackAnalyzer yedeğe geçsin diye).
v2.1.1 (18 Ağu 2026): `llama-3.1-8b-instant` Groq'un model listesinden tamamen
kaldırılmış (`model_not_found`, HTTP 404) — canlıda 17 Ağustos ~08:35 UTC'den
beri her haber sessizce nötr fallback'e düşüyordu (bkz. CLAUDE.md). Yerine
`openai/gpt-oss-20b` geçti: Groq'taki reasoning modelleri `content`'i
`reasoning`'den AYRI bir alanda döner (qwen3.6 gibi `<think>` etiketini content
içine gömen modellerin aksine), bu yüzden JSON parse'ı bozmuyor.
`reasoning_effort="low"` reasoning token bütçesini küçük tutuyor (~50 token);
`max_tokens` bu yüzden 350'den 600'e çıkarıldı (reasoning + JSON çıktısı için).
31 Ağu 2026: `openai/gpt-oss-20b`'nin RPM=30 limiti VAR ama asıl darboğaz
TPM=8000 (token/dakika) — çağıran taraftaki sabit 2sn throttle SADECE RPM'i
hedefliyordu, TPM'i hiç hesaba katmıyordu (2sn ile dakikada 30 istek deneniyor,
istek başına ~700-1000 token ile bu ~25-30K token/dk demek, TPM tavanının
~3 katı). Sonuç: bir kaynağın birikmiş haberlerinde ilk birkaç istekte hemen
429'a çarpılıyor, Groq dakikalarca bekleme dayatıyor, pipeline saatlerce geri
düşüyor. Sabit bir "daha uzun bekle" tahmini yerine Groq'un HER yanıtta
döndürdüğü `x-ratelimit-remaining-tokens`/`x-ratelimit-reset-tokens`
header'ları okunuyor — kalan bütçe güvenlik payının altına düşünce, 429
gelmesini BEKLEMEDEN, Groq'un kendi bildirdiği süre kadar proaktif bekleniyor
(bkz. `_throttle_for_remaining_budget`). Kendi kendini kalibre eder, prompt
uzunluğu/model davranışı değişse de sabit bir sayıya bağlı kalmaz.
31 Ağu 2026 (roadmap #25, TPD maliyeti düşürme, 1. adım): şablon prompt'u
(`common.py::build_analysis_prompt`) sıkıştırıldı VE Groq yanıtındaki gerçek
`usage.prompt_tokens`/`completion_tokens` artık `nexstream_groq_tokens_total`
metriğine işleniyor (bkz. `_record_token_usage`) — TPD kısıtı bundan sonra
tahmine değil Grafana'daki gerçek veriye dayanabilir. Near-duplicate haberlerin
`is_near_duplicate` kontrolünden ÖNCE (news_service.py) tam Groq analizi
alması bilinçli olarak bugün kapsam dışı bırakıldı — `is_duplicate` şu an
feed'den filtrelenmiyor, analizi atlamak görünür bir kalite regresyonu
(boş/nötr kart) demek, ayrı bir ürün kararı gerektiriyor.

## `src/adapters/analysis/groq_pool.py`

Groq ana analiz pipeline'ı için havuz bölme — TPM darboğazını iki bağımsız
model kovasına dağıtır (spec: docs/superpowers/specs/2026-09-10-groq-darbogazi-design.md).
10 Eylül 2026'da canlıda ölçüldü: openai/gpt-oss-20b TEK BAŞINA 17 kaynağın
trafiğini karşılayamıyordu (TPM=8000, tek bir istek 184s'lik proaktif
beklemeye takıldı). qwen/qwen3.8-27b AYRI bir 8000 TPM kovasına sahip
(gerçek Groq header'larıyla doğrulandı) ve gpt-oss ailesi gibi content/
reasoning ayrımı temiz (qwen3.6-27b'nin aksine - o <think> etiketini content
içine gömüyor, KULLANILMADI).
Kaynak->model statik ataması YOK: her çağrıda hangi modelin bütçesi daha
rahatsa oraya gidilir (GroqAnalyzer'ın zaten okuduğu x-ratelimit-remaining-
tokens header'ının doğal bir uzantısı). Yeni bir kaynak eklenince hiçbir ek
karar/config gerekmez.

Her çağrıda soğumada OLMAYAN modeller arasından en rahatını seçer.
28 Eyl 2026: seçim sadece TPM'e bakıyordu, bağlayıcı limit ise günlük
token kovası (TPD) çıktı — 20b 429 alınca aynı modelde ~200 sn uyunuyor,
qwen'in kotası boş kalıyordu (24 saatte 248K'ya 1.3K token). Artık 429
alan model Retry-After kadar soğumaya alınır ve istek hemen diğer modele
gider; sadece HEPSİ soğumadaysa en erken açılacak olan beklenir.
7 Eki 2026: iki birincil model akşamları günlük kotada (TPD) birlikte
tükeniyordu (24 saatte ~437K token, kapasite ~400K) ve haberlerin ~%13'ü
nötr-fallback'e düşüyordu. `overflow_models` ayrı bir TPD havuzu açan ama
başka tüketicilerle (RAG/sorgu genişletme) paylaşılan modelleri taşır:
yalnız birincillerin HEPSİ soğumadayken kullanılır, böylece interaktif
özellikler bu kotayı gereksiz yere yememiş olur.

## `src/adapters/analysis/groq_query_expander.py`

src/adapters/analysis/groq_query_expander.py
Groq tabanlı sorgu genişletme adapter'ı — arama sorgusuyla ilişkili ek
terimler üretir ("istanbul" → ilçeleri, "futbol" → büyük takımlar).
Spike'ta (20 Ağu 2026, bkz. spec) doğrulandı: "istanbul" için gerçek ilçe
isimleri üretti (Fatih, Beyoğlu, Kadıköy...), 0.8sn. Her hata yolu
(429/timeout/bozuk JSON/model kaldırılmış) boş liste ile sonuçlanır —
arama ASLA bu adaptör yüzünden bozulmaz (projenin "Exception'ları yut,
logla, fallback dön" kuralı).
27 Ağu 2026'da canlı QA diagnostiğinde bulundu: GroqAnalyzer (worker, 17
kaynak sürekli akış) ile AYNI modeli (openai/gpt-oss-20b) paylaşıyordu —
GroqQuestionAnswerer için doğrulanan model-başına-ayrı-TPD-havuzu bilgisiyle
(roadmap #23) `openai/gpt-oss-120b`'ye taşındı. Fail-open olduğu için
paylaşımlı kota dolunca arama ASLA bozulmuyordu ama genişletme özelliği
sessizce hep boş dönüyordu (canlıda art arda 6 sorguda 6'sı da 429).

GroqAnalyzer'dan (openai/gpt-oss-20b) BİLİNÇLİ olarak farklı — bkz.
modül docstring'i "27 Ağu 2026" (GroqQuestionAnswerer'daki aynı
düzeltmeyle tutarlı, ayrı bir TPD havuzu açar).

## `src/adapters/analysis/groq_question_answerer.py`

src/adapters/analysis/groq_question_answerer.py
RAG soru-cevap adapter'ı — kanıt paketinden TEK bir Groq çağrısıyla
yapılandırılmış bir sentez üretir (coverage/answer/used_sources).
GroqAnalyzer'daki rate-limit/retry HTTP deseninin (429 → Retry-After bekle,
5 deneme) birebir aynısı, ayrı bir prompt/parse mantığıyla (rag_common.py).
AnalysisPort'un aksine SESSİZ NÖTR FALLBACK YOK: tüm denemeler başarısız
olursa QuestionAnsweringError fırlatılır — bir soruya "kibarca uydurulmuş"
bir cevap vermek, açık bir hata vermekten daha kötü (bkz. spec "Amaç").
26 Ağu 2026'da canlıda bulunan bug: bu adapter ilk halinde GroqAnalyzer'ın
429 → Retry-After bekle deseni birebir kopyalanmıştı. GroqAnalyzer arka plan
worker'ında çalıştığı için bu doğru — ama bu adapter SENKRON bir kullanıcı
HTTP isteğinin (POST /api/v1/news/ask) içinde çalışıyor. Groq'un TPD rate
limit'i gözlemlenen Retry-After değerleri 3-7+ dakika (bkz. CLAUDE.md) —
bunu olduğu gibi `time.sleep()` ile beklemek kullanıcıyı dakikalarca
"Düşünüyor..." ekranında askıda bırakıyordu (canlıda doğrulandı). Bu yüzden
429'da BEKLEMEDEN hemen QuestionAnsweringError fırlatılır (fail-fast) —
kullanıcı birkaç saniye içinde net bir hata görüp isterse tekrar dener.
27 Ağu 2026'da canlıda bulunan İKİNCİ bug (roadmap #23'ün spike'ı buradan
çözüldü): bu adapter GroqAnalyzer (worker, 17 kaynak sürekli akış) ile AYNI
modeli (openai/gpt-oss-20b) kullanıyordu. Groq'un günlük token kotası (TPD)
MODEL BAŞINA ayrı bir havuz — resmi rate-limit dokümantasyonundaki tabloda
her model farklı bir TPD sayısıyla listeleniyor (aynı sayı olsa bile ayrı
sayaçlar — canlı ortamda iki modele art arda istek atılıp
`x-ratelimit-remaining-requests` header'ının HER model için BAĞIMSIZ
azaldığı doğrulandı, bkz. CLAUDE.md). Worker'ın sürekli tükettiği paylaşımlı
havuz RAG'a neredeyse hiç pay bırakmıyordu (canlıda aynı gün içinde 3 ayrı
429→503 gözlemlendi — "soru sor" kullanıcıya kalıcı bozuk gibi görünüyordu).
Çözüm: RAG'ı `openai/gpt-oss-120b`'ye taşımak — AYRI bir TPD havuzu açıyor,
aynı gpt-oss ailesinde kalındığı için `message.reasoning`/`content` ayrımı
korunuyor (qwen ailesi `<think>`'i content'e gömüp JSON parse'ı bozuyor,
bkz. CLAUDE.md "Groq modelleri" notu — o yüzden qwen'e GEÇİLMEDİ).

GroqAnalyzer'dan (openai/gpt-oss-20b) BİLİNÇLİ olarak farklı — aynı
modeli paylaşmak worker'ın sürekli tükettiği TPD havuzunu RAG'la
paylaştırıp aç bırakıyordu, bkz. modül docstring'i "27 Ağu 2026".

Fail-fast: Retry-After'ı BEKLEME (bkz. modül docstring'i,
26 Ağu 2026 canlı bug'ı). Interaktif bir istek dakikalarca
askıda kalamaz — kullanıcı hemen net bir hata görmeli.

## `src/adapters/analysis/rag_common.py`

src/adapters/analysis/rag_common.py
RAG soru-cevap adapter'larının paylaştığı prompt inşası + JSON ayrıştırma —
common.py'nin (analiz hattı) Q&A karşılığı. Tek implementasyon (Groq) olsa
bile prompt/parse mantığını adapter sınıfından ayrı tutmak, common.py ile
aynı disiplini korur (test edilebilirlik, gelecekte ikinci bir LLM sağlayıcı
eklenirse paylaşılabilirlik).
Kanıt olarak prompt'a gömülen haber başlıkları/içerikleri RSS'ten geliyor — teorik
olarak güvenilmeyen/dış içerik (indirect prompt injection riski: kötü
niyetli bir başlık modele "talimat" gibi görünmeye çalışabilir).
`build_rag_prompt` kanıt bloğunu modele DATA olarak işaretleyen açık bir
kural içeriyor; bu prompt-seviyeli bir en-iyi-çaba önlemi, küçük/açık
kaynaklı modellere karşı KESİN bir garanti değil.
7 Eki 2026: kanıt artık yalnız kendi RSS beslemelerimizden değil, o haberlerin LİNK VERDİĞİ
sayfaların gövdesinden de geliyor (Hacker News keyfi sitelere link verir) — bu yüzden saldırgan
kontrollü metin riski gerçek. Her alan (başlık, içerik) bu SINIRDA tek satıra düzleştirilir ve
çift tırnak tek tırnağa çevrilir ki tırnaklı biçimi kapatıp sahte kanıt/kural satırı
uyduramasın. Serbest biçimli talimatları yalnız "DATA, not instructions" kuralı tutar.

## `src/adapters/api/auth.py`

Sabit zamanlı string karşılaştırması, ASCII dışı girdide ÇÖKMEZ.
`secrets.compare_digest(str, str)` ASCII dışı karakterde TypeError atar
(15 Ekim 2026, Sentry PYTHON-FASTAPI-19: iptal linkindeki token → 500).
Dışarıdan gelen değerleri bytes'a çevirip karşılaştırmak hem bunu önler
hem de zamanlama özelliğini korur.

## `src/adapters/api/limiter.py`

slowapi rate limiter singleton'ı — tüm router'lar bu instance'ı paylaşır.
Storage backend (19 Ağu 2026 güvenlik denetiminde bulundu): prod
`uvicorn --workers 2` ile çalışıyor, ama storage_uri hiç set edilmemişti —
slowapi'nin varsayılanı in-memory'dir ve her worker AYRI bir process olduğu
için kendi sayacını tutar. Sonuç: kodda "15/minute" yazsa da istekler iki
worker'a round-robin dağıtıldığı için limit fiilen ~2 katına kadar gevşiyordu
(canlıda art arda 18 login denemesiyle doğrulandı — hiç 429 gelmedi).
REDIS_URL zaten prod'da dolu (cache için, bkz. adapters/cache/factory.py) —
aynı env var'ı paylaşmak worker'lar arası tek bir sayaç sağlar. `redis_url`
boşsa (dev/tek-worker) None döner, slowapi bunu in-memory'e yorumlar — dev
davranışı değişmez. `in_memory_fallback_enabled=True`: Redis kısa süreli
erişilemez olursa istekler 500 ile çökmek yerine in-memory'e düşer (projenin
genel "exception yut, fallback dön" ilkesiyle tutarlı).

key_func (13 Eyl 2026): eskiden slowapi'nin get_remote_address'i —
request.client.host — kullanılıyordu; uvicorn proxy header'larını kabul
etmediği için bu prod'da NGINX'in iç IP'siydi, yani TÜM ziyaretçiler tek
kovada sayılıyordu (bir kötüye kullanan herkesi 429'a düşürebilirdi).
client_ip nginx'in yazdığı X-Real-IP'yi (Cloudflare düzeltmeli) okur.

## `src/adapters/api/metrics.py`

v2.1.1 (18 Ağu 2026) — Groq'un modeli tamamen kaldırması bir gün boyunca fark
edilmedi çünkü FallbackAnalyzer'ın nötr fallback'i (bilinçli tasarım: servis
hot-path'i çökmesin) hiçbir sinyal bırakmıyordu. Bu sayaç artık Grafana
alerting'in "analiz kalitesi sessizce bozuldu mu" sorusuna cevap vermesini
sağlıyor — bkz. infra/grafana/provisioning/alerting/.

v2.3 (20 Ağu 2026) — arama sorgu genişletme de fail-open bir Groq yolu:
hata durumunda sessizce boş liste dönüyor, arama çalışmaya devam ediyor, hiçbir
sinyal kalmıyor. `analysis_fallback_total` ile AYNI kör noktayı (yukarıdaki
"Groq sessizce bozuldu" deseni) bu yeni yol için de kapatır. `result` etiketi:
hit (cache — Groq'a hiç gidilmedi) / expanded (≥1 terim) / empty (başarılı ama
0 terim, geçerli bir sonuç) / error (istek veya parse başarısız).

31 Ağu 2026 (roadmap #25, TPD maliyeti düşürme) — o zamana kadar Groq'un
GERÇEK token tüketimi hiç yakalanmıyordu, TPD kısıtı sadece rate-limit
header'larından/canlı gözlemden TAHMİN ediliyordu (bkz. CLAUDE.md BİLİNEN
NOTLAR). Groq'un OpenAI-uyumlu yanıtındaki `usage` alanı artık burada
sayılıyor — Grafana'da gerçek prompt/completion oranı ve model başına
günlük toplam görülebilir, bir sonraki maliyet-azaltma turu tahmine değil
ölçüme dayanabilir. `kind`: "prompt" | "completion".

7 Eki 2026 — RAG tam metin çekme (spec 2026-10-07-rag-tam-metin-design.md). `result`:
hit (cache) / hit_failed (olumsuz cache isabeti) / fetched / failed (ağ, HTTP, ayrıştırma) / blocked (SSRF koruması ya da kaynak
401/403/429 ile reddetti) / too_short (çıkarılan metin kullanılamayacak kadar kısa).
Host etiketi KASITLI yok: Hacker News gibi kaynaklar keyfi sitelere link verir (sınırsız
kardinalite). Kaynak bazlı bakış için `failed`/`blocked` loglarındaki host'a (Loki) bak.

16 Ara 2026 — nginx yenilenmiş sertifikayı reload etmediği için süresi dolmuş
sertifika sundu, site ~5 gün 526 verdi ve hiçbir alarm çalmadı. Ölçüm nginx'in
SUNDUĞU sertifikadan yapılır (disk değil) — bkz. scheduling/tls_expiry_job.py.
-1 = sertifika doğrulanamadı (süresi dolmuş/isim uyuşmuyor).

## `src/adapters/api/request_context.py`

İstek bağlamı: gerçek istemci IP'si + uçtan uca request_id (13 Eylül 2026).
Güven sınırı — neden `X-Real-IP`/`X-Request-ID` header'larına güveniyoruz:
prod'da app iç ağda, sadece nginx ulaşıyor (SG: origin'e yalnızca Cloudflare);
nginx her iki header'ı da KENDİ değerleriyle yazar (`proxy_set_header X-Real-IP
$remote_addr`, `X-Request-ID $request_id`), istemcinin gönderdiğini ezer;
`$remote_addr` da Cloudflare `set_real_ip_from` düzeltmesinden geçmiştir.
Header yoksa (dev, doğrudan 8000 portu) bağlantı adresine / kendi ürettiğimiz
id'ye düşeriz.
Bulgu: uvicorn `--proxy-headers`/`--forwarded-allow-ips` ile başlatılmadığı
için `request.client.host` prod'da NGINX'in iç IP'siydi — slowapi
`get_remote_address` ile tüm ziyaretçileri tek kovada sayıyordu. `client_ip`
artık limiter'ın da anahtarı (limiter.py).
`request_id` bir ContextVar'da tutulur: JSON logger her satıra ekler, güvenlik
günlüğü (`security_audit.py`) satıra yazar, yanıt header'ında geri döner.

## `src/adapters/api/routers/account_router.py`

Kişisel API anahtarı üretir; mevcut anahtar varsa üzerine yazar (rotate).
Ham anahtar YALNIZCA bu yanıtta görünür — DB'de hash'i saklanır (12 Eyl
2026, bkz. user_repository.hash_api_key), GET geri veremez.

Sadece anahtarın var olup olmadığını döner.
12 Eyl 2026: anahtar hash'lenmiş saklanıyor (bkz. user_repository.hash_api_key)
— ham değer üretim yanıtında BİR KEZ görünür, sonra ne biz ne kullanıcı geri
okuyabilir (GitHub/Stripe ile aynı model). `api_key` alanı geriye dönük
uyumluluk için duruyor, her zaman None.

v2.1.1 (18 Ağu 2026): /subscriptions/{email} GET/PATCH X-API-Key (paylaşımlı
admin anahtarı) gerektiriyor — normal bir kullanıcının TARAYICIDAN kendi
abonelik durumunu okuyamaması anlamına geliyordu. Hesap sayfası kendi
oturumuyla çalışsın diye burada, /account'un "kendi verin" desenini izleyen
ayrı bir salt-okunur uç. Kaydetme/güncelleme için hâlâ mevcut PUBLIC
`POST /subscriptions/` kullanılıyor (zaten upsert, admin anahtarı istemiyor,
e-posta gövdede geliyor) — burada sadece ÖN-DOLDURMA için okuma eklendi.

── Kaydet / Sonra Oku (bookmarks, v2.2) ────────────────────────────────────
Rakip taraması sonrası quick-win paketi (bkz. CLAUDE.md YOL HARİTASI, 19 Ağu
2026) — hemen hemen her rakip agregatörde olan tablo-stakes bir özellik.

## `src/adapters/api/routers/admin_router.py`

include_in_schema=False: /docs kimlik doğrulaması gerektirmeden herkese açık
(bkz. main.py — self-serve /api/v1 geliştirici portalı için bilinçli).
Admin uçları çağrı anında require_moderator/require_admin/require_owner ile
zaten korunuyor (bu satırdaki dependency DEĞİŞMEDİ) — bu sadece anonim bir
ziyaretçinin Swagger UI'da tüm admin path+schema yüzeyini (rol/tier
değiştirme, sponsor CRUD) görüp "Try it out" ile keşfetmesini engelliyor
(1 Eyl 2026, kullanıcı bulgusu).

Kayıtlı tüm kullanıcılar — tier, aktiflik ve gerçek ödeme durumu.
`is_paying`, `stripe_customer_id`'nin dolu olup olmadığından türetilir:
BILLING_DEV_MODE'daki tek-tık tier yükseltmeleri bu alanı hiç YAZMAZ
(bkz. billing_router.py), sadece gerçek Stripe checkout/webhook yazar —
yani bu alan "dev-mode'da yükseltilmiş" ile "gerçekten ödeyen" ayrımını verir.
`email_verified` bilinçli olarak `is_active`'ten AYRI alan (18 Ağu 2026) —
hesabın devre dışı bırakılmış olması ile e-posta doğrulanmamış olması
bağımsız eksenler, admin tablosunda tek bir "durum" rozetine sıkıştırılmaz.

── Kullanıcı banlama / aktifleştirme (v2.2) ────────────────────────────────
Kullanıcı 19 Ağu 2026'da sordu: admin panelinde "Aktif/Pasif" rozeti vardı
ama hiçbir endpoint bunu False yapamıyordu — `is_active` + login guard'ı
hazırdı, sadece tetikleyici eksikti (bkz. CLAUDE.md YOL HARİTASI madde 14).
Yetki deseni `update_user_role` ile birebir aynı (kademeli: hedefin rolü
actor'dan KESİNLİKLE düşük olmalı); owner hiçbir şekilde hedef olamaz.
`actor` Optional (get_optional_user) — `update_user_tier` ile aynı gerekçe:
X-API-Key `get_current_user`'a hiç çözülmez (sadece session/X-User-Key
tanır), zorunlu tutulursa makine-makine erişimi 401 alır (19 Ağu 2026'da
canlı testte yakalandı — router-level require_moderator X-API-Key'i kabul
ediyordu ama handler içindeki get_current_user reddediyordu).

── Contact mesajları (roadmap madde 26, 11 Eylül 2026) ─────────────────────────
/contact formundan gelenler artık DB'ye de yazılıyor (bkz. contact_router) —
e-posta spam'e düşse/gecikse/başarısız olsa bile mesaj burada görülebilir
kalıyor. Sponsor listesiyle aynı seviyede: görüntüleme require_moderator
(router geneli) yeterli, yazma (okundu işaretleme) için ekstra require_admin
istenmiyor — hassas bir mutasyon değil, moderatör de işaretleyebilir.

── Güvenlik günlüğü (13 Eylül 2026) ─────────────────────────────────────────
"Bu IP hangi hesapları açtı? Bu hesap hangi IP'lerden girdi? Kim brute force
yedi?" — 12 Eylül olayında nginx logu + DB zaman damgası eşleştirerek
cevaplanan sorular artık tek sorgu. Görüntüleme require_moderator (router
geneli) yeterli; yazma ucu YOK (olaylar sadece uygulama tarafından üretilir).

## `src/adapters/api/routers/feed_router.py`

Sabit bir domain yerine FRONTEND_URL — önceden bize ait olmayan
"https://nexstream.news"e işaret ediyordu (28 Eyl 2026). Feed nginx
arkasında /api/feed.xml'de yayınlanıyor.

## `src/adapters/api/routers/subscription_router.py`

Newsletter abonelik endpoint'leri (/subscriptions).
Yetki modeli (12 Eylül 2026 güvenlik turu — önceden kayıt VE iptal tamamen
kimliksizdi; canlıda üçüncü bir kişi site sahibinin adresine abonelik açıp
bunu "zafiyet raporu" olarak mail attı):
POST /              → X-API-Key VEYA e-postası body'dekiyle eşleşen ve
e-postası DOĞRULANMIŞ oturum (owner doğrulamadan muaf,
diğer doğrulama kapılarıyla tutarlı). Doğrulama şartı
çift-onay (double opt-in) yerine geçer: kurbanın
adresiyle hesap açıp günlük digest spam'i başlatmak
mümkün olmasın.
DELETE /{email}     → X-API-Key VEYA e-postası eşleşen oturum.
GET /unsubscribe    → mail linki: email + HMAC imzalı token
(bkz. adapters/api/subscription_tokens.py).
GET/PATCH /{email}  → X-API-Key (admin, değişmedi).
Tek çağıran frontend hesap sayfası (kendi oturumu, kendi e-postası) — anonim
bir abonelik formu hiç yoktu, public olması sadece bir ihmaldi.

## `src/adapters/api/security_audit.py`

Güvenlik günlüğüne olay yazan tek yardımcı (13 Eylül 2026).
Router'lar bir satırla çağırır; IP / user-agent / request_id / path istekten
otomatik alınır. Fail-open: yazılamazsa (tablo henüz yok, DB hatası) istek
bozulmaz, sadece loglanır — projenin "exception yut, logla, fallback" ilkesi.
İmza gizli bilgi (parola, token, anahtar) taşımaya izin vermez: sadece
e-posta, kullanıcı id'si ve kısa bir `detail` metni.

## `src/adapters/api/subscription_tokens.py`

Bülten iptal linki imzası (12 Eylül 2026 güvenlik turu).
`GET /subscriptions/unsubscribe?email=...` eskiden sadece adresi alıyordu —
adresi bilen herkes başkasını abonelikten çıkarabiliyordu (canlıda denendi ve
mail ile "zafiyet raporu" olarak ihbar edildi). Link artık adrese bağlı bir
HMAC-SHA256 imzası (`token`) taşır:
sunucu secret'ı olmadan üretilemez,
adres değişince geçersizleşir,
KASITLI olarak süresiz — aylar önceki bir digest'teki link de çalışmalı
(RFC 2369 List-Unsubscribe deneyimi), bu yüzden DB'de token tablosu YOK,
tamamen stateless.
Secret: `settings.unsubscribe_token_secret`, boşsa `settings.api_key` (prod
guard'ı zaten varsayılan/boş API_KEY ile açılmayı reddediyor). E-posta imza
öncesi lowercase normalize edilir — eski abone kayıtları karışık harfli olabilir.

## `src/adapters/messaging/kafka_consumer.py`

Tam parti birikene ya da azami bekleme dolana dek bekler.
Tek uzun uyku kullanılmaz: başta 2 haberlik partiden sonra uyuyan döngü, arkasından
gelen 370 haberi 18 dakika görmemişti (24 Ara 2026).

Tek bir kaynak Groq rate-limit beklemeleriyle 10+ dk sürebiliyor;
varsayılan 5 dk'lık poll aralığı worker'ı her mesajda gruptan
attırıyordu (28 Eyl 2026, rpk: STATE Empty / MEMBERS 0).

v2.1.1 (18 Ağu 2026): worker'ın kendi HTTP sunucusu yoktu (kafka_consumer
ASGI değil, düz bir Python script) — `articles_processed_total` gibi asıl
pipeline sayaçları BURADA artıyor ama Prometheus SADECE app:8000/metrics'i
tarıyordu, worker'ın sayaçlarına HİÇ erişemiyordu. Bu, bugün eklenen
"1 saattir yeni haber işlenmedi" alert kuralının ilk kez tetiklenmesiyle
(yanlış pozitif — DatasourceNoData) bulundu: metrik prod'da HİÇ VERİ
ÜRETMEMİŞ, muhtemelen v1.6'dan beri. prometheus_client'ın kendi hafif
HTTP sunucusu (uvicorn/FastAPI gerekmez) 9100'de açılıyor; prometheus.yml
yeni bir scrape job'u ile tarıyor.

## `src/adapters/notifications/email_adapter.py`

Gönderilen HTML gövdesinden kaba bir plain-text alternatifi türetir.
Gerçek bir render motoru değil — sadece multipart/alternative'in bir
text/plain kısmı olmasını sağlamak için (SMTP'de HTML-only gövde yaygın
bir spam sinyali; 18 Ağu 2026'da doğrulama maili kendi gönderenin
Gmail'inde bile spam'e düşünce bulundu, bkz. CLAUDE.md). Blok elemanlarını
satır sonuna çevirip etiketleri atar, HTML entity'lerini çözer.

Kullanıcıya-görünen TÜM maillerin paylaştığı marka kabuğu (18 Eylül 2026,
kullanıcı geri bildirimi: "bülten mailleri gibi maillerden mailin içine
mail aboneliğini iptal etme, siteye direkt gitme gibi işe yarar linkler
koyabiliriz... atılan bülten, şifre yenileme, anlık gibi maillerin içeriği
eski ve sade kaldı"). Eskiden her şablon kendi <html>/<body>'sini ayrı ayrı
açıyordu — eski mavi (#1a73e8), link'siz, marka kimliği yok. Artık hepsi
aynı NexStream başlığı (siteye link) + footer'da her zaman "Siteye git" +
(sadece toplu/abonelik maillerinde — digest/alert) "Aboneliği iptal et"
paylaşıyor. Renkler CSS var() DEĞİL, düz hex — e-posta istemcileri custom
property okumaz, `frontend/app/globals.css`'teki Day teması paletiyle
(18 Eylül anasayfa yenilemesi) elle senkron tutulmalı.

RFC 2369 List-Unsubscribe header'ı — toplu/bildirim maillerine has.
Transactional maillerde (welcome/reset/verification) KULLANILMAZ, sadece
digest+alert'te — Gmail/Outlook bu header'ı bulk-sender sinyali olarak
okur, Promotions/Updates sekmesine yönlendirmeye ve spam skorunu
düşürmeye yardımcı olur (2 Eyl 2026, kullanıcı bulgusu: bildirimler
Primary'ye düşüyordu — kök neden SMTP'nin kişisel Gmail hesabından
gönderilmesiydi, bkz. CLAUDE.md/roadmap madde 5, ama bu header ücretsiz
ek bir sinyal, hangi sağlayıcı kullanılırsa kullanılsın faydalı).

## `src/adapters/repositories/news_repository.py`

Ana akış — YAYIN tarihine göre sıralanır, kayıt zamanına göre DEĞİL.
31 Ağu 2026 öncesi `created_at.desc()` kullanıyordu: worker bir kaynağın
TÜM yeni haberlerini art arda kaydettiği için created_at kaynak bazında
kümeleniyordu (aynı kaynağın 20+ haberi arka arkaya görünüyordu, kullanıcı
bulgusu). `published_at` NULL ise (v1.4 öncesi scrape'ler) `created_at`e
düşer — `get_articles_for_export`'taki coalesce deseniyle aynı disiplin.

YAYIN tarihine göre (yeni → eski), eşitlikte id.desc. `before` = önceki
sayfanın son satırının (etkin tarih, id) çifti.
Eskiden `id.desc()` idi: id kayıt sırasıdır, worker backlog'daki eski bir
haberi sonradan kaydedince yüksek id alıp listenin tepesine çıkıyordu
(kullanıcı bulgusu, 29 Eyl 2026).

## `src/adapters/repositories/security_event_repository.py`

security_events tablosu erişimi (13 Eylül 2026).
Yazma tek noktadan (`record`), okuma admin paneli için filtreli (`query`),
silme retention job için (`delete_older_than`). Uzun alanlar burada kırpılır
ki çağıran tarafların hiçbiri kolon sınırını düşünmek zorunda kalmasın.

## `src/adapters/repositories/user_repository.py`

Kullanıcı API anahtarının saklama biçimi (12 Eyl 2026 güvenlik turu).
`users.api_key` düz metin tutuluyordu — DB sızıntısı/yedek dosyası tüm
anahtarları doğrudan kullanılabilir kılardı. Anahtar zaten rastgele 24 byte
(`secrets.token_urlsafe`), tahmin/sözlük saldırısı anlamsız; bu yüzden
bcrypt gibi yavaş bir hash gereksiz, SHA-256 yeterli ve String(64) kolona
tam sığar (64 hex). Eski düz-metin anahtarlar bu değişiklikle geçersizleşir,
kullanıcı hesap sayfasından yeniden üretir.

## `src/adapters/scheduling/tls_expiry_job.py`

TLS sertifika süresi izleme — nginx'in GERÇEKTEN sunduğu sertifikayı ölçer.
16 Ara 2026 dersi: certbot sertifikayı 11 Kasım'da diskte doğru yeniledi ama
nginx 25 Ekim'den beri reload görmediği için hafızadaki eski sertifikayı
sunmaya devam etti; 11 Aralık'ta süresi doldu, Cloudflare 526 verdi ve site
~5 gün kimse fark etmeden kapalı kaldı. Diskteki dosyaya bakan bir kontrol bunu
YAKALAMAZDI (dosya doğruydu) — bu yüzden nginx'e TLS el sıkışmasıyla bağlanıp
sunulan sertifikanın kendisini okuyoruz.
Sonuç `nexstream_tls_cert_days_remaining` gauge'una yazılır; Grafana alert'i
(`infra/grafana/provisioning/alerting/rules.yml`) 14 günün altında uyarır.
Doğrulanamayan (süresi dolmuş/yanlış isimli) sertifika -1 olarak raporlanır.
Bağlantı hatası (nginx kapalı) değeri DEĞİŞTİRMEZ, sadece sayaç artar — "ağ
sorunu" ile "sertifika geçersiz"i karıştırmamak için.
main.py lifespan'inde background task olarak çalışır; prod'da `--workers 2`
yüzünden iki kopya koşar — salt okunur ve idempotent olduğu için zararsız
(her process kendi /metrics'ini doldurur).

## `src/adapters/scrapers/http_identity.py`

Dış sitelere giden tüm HTTP istemcilerinin paylaştığı tarayıcı kimliği.
Bare "Mozilla/5.0" klasik bot imzasıdır — gerçek tarayıcılar hiçbir zaman tek başına
göndermez; AA'nın WAF'ı bunu TLS seviyesinde reddediyordu (9 Eylül 2026). RSS çekicisi ve
makale metni çekicisi AYNI sabiti kullanır ki UA bir yerde güncellenip ötekinde unutulmasın.

## `src/adapters/scrapers/rss_scrapers.py`

Bare "Mozilla/5.0" klasik bot imzasıdır — gerçek tarayıcılar hiçbir zaman
tek başına göndermez. AA'nın WAF'ı bunu tanıyıp bağlantıyı TLS seviyesinde
reddediyor (9 Eylül 2026'da AA/AA Ekonomi'nin 9 gündür sessiz kaldığı
bulunduğunda doğrulandı). Gerçekçi tam bir Chrome UA'sı kullan.

31 Ağu 2026: eski URL (feed/rss/guncel/rss.xml) CNN Türk'ün KENDİ
tarafında donmuş — 1 Temmuz 2026'dan beri hiç güncellenmiyor (200
dönüyor ama içerik ~2 ay eski), bu yüzden CNN Türk hiç haber
kazandırmıyordu (dedup her seferinde aynı eski URL'leri görüyordu).
feed/rss/all/news canlı doğrulandı (güncel pubDate), aynı yapı.

## `src/adapters/scrapers/source_policy.py`

Kaynak başına günlük tavan çözümleme (29 Eylül 2026, S2).
Varsayılan tavan scraper sınıfında (`daily_cap`) yaşar; operasyonel ayar için ortam
değişkeni `SOURCE_DAILY_CAPS` (JSON: {"CNN Türk": 80}) bunu geçersiz kılar — kod
değişmeden, Grafana'daki `nexstream_source_capped_total`'a bakarak ayarlanır.
Bozuk ayar uygulamayı ASLA düşürmez: uyarı loglanır, varsayılanlara dönülür.

## `src/adapters/search/chroma_search_repository.py`

is_near_duplicate ile AYNI sorgu/eşik, ama eşleşirse komşunun id'sini
döner (None = near-duplicate değil). Groq analizinden ÖNCE çağrılabilsin
diye ayrı bir metod — update_news_from_source bu id ile komşunun zaten
var olan analizini kopyalar, Groq'a hiç gitmez (bkz. spec, 10 Eyl 2026).

Belirtilen ISO tarihinden eski vektörleri koleksiyondan kaldırır.
Postgres'e dokunmaz — geri dönüşü `reindex_all()` ile mümkündür.
NEDEN `where={"published_at": {"$lt": ...}}` DEĞİL: ChromaDB `$lt`
operatörünü yalnızca int/float için kabul eder, ISO tarih string'i
verilince `ValueError` fırlatır. Eski kod bunu yapıyor, hata da
aşağıdaki `except`'te yutuluyordu — retention job'ı her gece sessizce
0 vektör siliyordu (29 Tem 2026'da gerçek ChromaDB'ye karşı yakalandı;
mock'lu test geçersiz `where`'i sorunsuz kabul ettiği için gizlenmişti).
Doğru yol: metadata taranır, eskiler Python'da seçilir, id ile silinir.

## `src/application/services/news_service.py`

Doğal dilli sorularda (RAG) hiçbir konu bilgisi taşımayan Türkçe soru
parçacıkları — 27 Ağu 2026'da canlı QA'da bulundu: "israil türkiye savaşı
çıkar mı" gibi bir soruda "mı" tek başına coverage bölenini şişirip
gerçekten ilgili bir haberin skorunu yapay olarak düşürüyordu. `_TR_SUFFIXES`
İSİM çekim ekleri içindir, "-dir/-dır" (ek-fiil/copula) burada YOK — bu
yüzden "nedir"/"kimdir" gibi bileşik formlar stemlemeyle küçülmüyor,
AYRICA literal olarak listelenmesi gerekiyor. Sadece `_canonical_terms`
(relevans skoru) etkilenir, `_tokenize` (SQL aday havuzu) etkilenmez —
oraya girmesi zararsız, aday kümesini daraltmaz sadece biraz genişletir.

Cümle başında büyük harfle yazılıp özel isim OLMAYAN soru/zaman sözcükleri —
`_distinguishing_query_terms` bunları özel isim sanıp "dün" geçen alakasız bir
haberi kanıt paketinde tutuyordu (RAG #13, 29 Eyl 2026). Küçük, elle bakımı yapılan liste.

Sorgudaki "konu terimi" (anchor: bilinen bir varlığı adlandıran ya da büyük harfle yazılmış
sözcük) kapsama skorunda sıradan bir terimin bu kadar katı sayılır. "beşiktaş avrupa liginde
kaç gol attı" gibi doğal dilli sorularda konu terimi "gol/lig" gibi genel kelimelerin
arasında seyreliyor, yalnız onlarla eşleşen haberler öne geçiyordu (16 Eki 2026).

Tek kaynağı alır: çek → tekilleştir → kaydet → indexle. LLM BEKLEMEZ.
Haber analizsiz (`entities=None`) yayına girer; duygu/özet/konu alanlarını
`analyze_pending` arkadan toplu doldurur. Eskiden analiz bu döngünün
içindeydi: Groq kotası dolunca (24 Ara 2026: model başına 100 istek/gün)
her haber ~14 dk bekletiyor, tüm kaynakların akışını durduruyordu.
ChromaDB hataları kaydı engellemez (PostgreSQL tek doğruluk kaynağı).
max_new_articles: bu turda en fazla kaç YENİ haber alınsın (None =
sınırsız). Kalanlar kaydedilmediği için sonraki taramada yine "yeni"dir.
Tazelik önceliği (S2): analiz sırası EN YENİ yayın tarihinden başlar,
`max_article_age_hours`'tan eski haber hiç analiz edilmez (bkz.
`domain/policies/ingest_policy.py`). `daily_cap`: bu kaynağın son 24 saatte
kaydedebileceği toplam haber; dolunca tur atlanır (Groq kotası korunur).

Semantik (ChromaDB) ve keyword (PostgreSQL) aramayı birleştirir.
Skor = (max(semantik, keyword) + double-hit bonus) * recency çarpanı
(`_decay_factor` — bugün 1.0, `search_recency_window_days` sonra
`search_recency_decay_floor`'a iner). Additive bonus yerine çarpımsal
decay kullanılır: skor tavanına (1.0) takılan tam eşleşmeler artık
tazelikten etkilenmeye devam eder, sadece toplama ile maskelenmez.
Taraflardan biri hata verirse diğeri tek başına sonuç döndürür.
`query_expander` (opsiyonel) — LLM ile ilişkili ek terimler üretir
("İstanbul" → "Beykoz"). SADECE keyword tarafına, düşük ağırlıkla
(`_EXPANSION_WEIGHT`) eklenir; semantik taraf hiç etkilenmez (embedding
sorgusunu genişletilmiş terimlerle şişirmek orijinal sorgunun anlamını
sulandırma riski taşır). Genişletilmiş terimler için AYRI ve daha küçük
bütçeli bir keyword sorgusu atılır — birincil sorgunun LIMIT'ini
paylaşmasınlar diye (bkz. aşağıdaki yorum). Genişletme başarısız olursa
(exception/boş liste) arama sessizce orijinal sorguyla devam eder —
bkz. spec "arama ilişkisel genişletme" (20 Ağu 2026).

Python'un varsayılan `.lower()`'ı Türkçe büyük "İ"yi (U+0130) tek
bir "i" değil "i" + birleşen nokta işaretine (U+0307) çeviriyor —
bu da `\\b`-anchor'lı bir regex eşleşmesinin başlangıç noktasını
bozup KAÇMASINA yol açıyor ("İsrailli".lower() metninde "israil"
hiç eşleşmiyordu, 27 Ağu 2026'da RAG canlı QA'sında bulundu).
`subscriber_matching._tr_lower`'ın AKSİNE düz ASCII "I"ya
DOKUNMUYORUZ — kaynakların 6'sı İngilizce (BBC Technology, TechCrunch
vb.), "Israel"/"Iran"/"Instagram" gibi kelimelerin baş harfi düz ASCII
"I" ve Python'un varsayılan davranışı (I→i) bunlar için zaten DOĞRU.
Türkçe'nin büyük noktasız I'sını (İngilizce'de hiç yok) "ı"ya çeviren
ek dönüşüm SADECE tek-dilli (TR) bir korpus için güvenli — burada
TR+EN karışık bir korpus var, o dönüşüm İngilizce içeriği bozardı.

Sorguyu kelimelere böler ve her kelimenin TR kökünü de havuza ekler.
SADECE SQL aday havuzunu genişletmek içindir (`keyword_search(terms=...)`)
— hem çekimli hem kök haliyle OR koşulu kurmak zarar vermez, aday
kümesini büyütür. Coverage/relevans skoru için BUNU KULLANMA, bkz.
`_canonical_terms` (18 Ağu 2026'da bulunan skor seyreltme bug'ı).

Coverage/relevans skoru için TEK terim/kelime — `_tokenize`'ın aksine
kelimeyi VE kökünü ayrı ayrı tutmaz, sadece kökü (varsa) kullanır.
Neden: `_stem_tr` bir SUFFIX kırpması olduğu için kök her zaman orijinal
kelimenin bir ÖN EKİdir — kökle eşleşen her metin, orijinal kelimeyle de
potansiyel eşleşir (substring ilişkisi). İkisini de ayrı terim sayıp
`_keyword_relevance`'daki coverage bölenine (n) eklemek hiçbir ek bilgi
katmadan böleni şişiriyordu: "beşiktaşın" gibi tek kelimelik ekli bir
sorgu 2 terime (["beşiktaşın","beşiktaş"]) genişliyor, metinde SADECE
kök eşleştiği için kapsama %50'de kalıp skor yapay olarak yarıya
düşüyordu (0.9 yerine ~0.45) — bu da embedding aramasının ürettiği
alakasız ama görece yüksek skorlu (~0.5) sonuçların altına düşmesine,
yani aramanın komple alakasız sonuçlarla dolmasına yol açıyordu
(18 Ağu 2026'da canlıda `"beşiktaşın"` ile bulundu — bkz. CLAUDE.md).
Ayrıca Türkçe soru parçacıklarını (`_TR_QUESTION_STOPWORDS`) eler —
RAG'ın doğal dilli sorularında ("... çıkar mı?", "... nedir?") bunlar
hiçbir konu bilgisi taşımadan böleni şişirip skoru yapay düşürüyordu
(27 Ağu 2026'da canlı QA'da bulundu).

Coverage tabanlı keyword skoru: terimlerin yüzde kaçı hangi alanda geçiyor.
Alanlar ayrı puanlanır ve en iyisi alınır — başlıkta tam eşleşme,
içerikte kısmi eşleşmeden her zaman üstündür (_FIELD_WEIGHTS).
`query_terms` burada `_canonical_terms()`'ın çıktısı olmalı (bir orijinal
kelime = bir terim) — `_tokenize()`'ın çıktısını (kelime+kök ayrı ayrı)
VERME, coverage bölenini yapay şişirir (bkz. `_canonical_terms` docstring).
Eşleşme kelimenin BAŞINDA aranır (`\\bterim`), metnin herhangi bir yerinde
geçen ham bir alt dizi olarak DEĞİL — kök bir SUFFIX kırpması olduğu için
orijinal kelimenin çekimli hallerini yakalamak ister ("adana" → kök "ada",
metinde "adanada" gibi bir çekimi yakalasın), ama ham `t in text` bunu
kelime sınırı gözetmeden yapıyordu: "ada" kökü "havadan" kelimesinin
ORTASINDA da eşleşiyor, alakasız haberleri en üst sıraya taşıyordu
(20 Ağu 2026'da canlıda "Adana" aramasıyla bulundu).
`secondary_terms` (opsiyonel) — LLM sorgu genişletmesinden gelen
ilişkili terimler ("İstanbul" → "Beykoz"). Bunlar AYRI bir coverage
hesabıyla skorlanır ve `_EXPANSION_WEIGHT` (0.4) ile küçültülerek asıl
skora eklenir. Verilen GARANTİ şudur: ikincil katkı tavanı
`0.9 * _EXPANSION_WEIGHT = 0.36`, birincil tavanın (0.9) belirgin
altındadır — yani sadece-ikincil bir eşleşme, güçlü bir birincil
eşleşmenin ulaştığı skora ASLA ulaşamaz. Bunun ötesinde bir sıralama
garantisi YOKTUR: zayıf/kısmi bir birincil eşleşme (örn. üç terimden
biri, sadece içerikte → ~0.167) güçlü bir ikincil eşleşmenin (başlıkta
tam kapsama → 0.36) altında kalabilir. Bu KASITLIDIR — gerçekten ilgili
genişletilmiş-terim haberlerinin yüzeye çıkabilmesini sağlar, aksi halde
kalıcı olarak gömülü kalırlardı (20 Ağu 2026, bkz. spec "arama ilişkisel
genişletme").

Hedefin entity'lerinden bu pencerede "ayırt edici" (jenerik OLMAYAN)
olanları döner — bkz. `_GENERIC_ENTITY_SOURCE_FLOOR`. Hem entity-overlap
corroboration'da (`_find_corroborating_articles`) HEM semantik eşleşme
doğrulamasında (`get_story_cluster`) kullanılan TEK ortak fonksiyon —
iki sinyal "ayırt edicilik"i farklı şekilde tanımlarsa yine tutarsızlık
garantidir (24 Ağu 2026'da canlıda bulundu, bkz. CLAUDE.md).
Bir entity ne kadar çok FARKLI kaynakta geçiyorsa o kadar az ayırt
edicidir (ör. "Türkiye" gibi ülke adları). `candidates` çağıran tarafından
geçirilir — aynı pencerenin (ör. `get_recent_articles_with_entities`)
birden fazla amaç için tekrar sorgulanmasını önlemek içindir.

`_count_corroboration` ile TAM AYNI kriteri uygular ama sadece sayı değil
gerçek (Article, skor) çiftlerini döner — skor = paylaşılan entity oranı (0,1].
Bu ikisinin ortak bir yardımcıda birleşmesinin nedeni: `get_story_cluster`
eskiden tamamen farklı bir sinyal (ChromaDB semantik embedding, eşik 0.72)
kullanıyordu — rozet "2 kaynak doğruluyor" derken panel "kaynak bulunamadı"
gösterebiliyordu, çünkü ikisi asla aynı şeyi ölçmüyordu (20 Ağu 2026'da
canlıda bulundu). Artık `get_story_cluster` bu listeyi semantik sonuçlarla
BİRLEŞTİRİYOR — rozetin saydığı kaynaklar panelde HER ZAMAN görünür.
Kriter: >=2 ortak entity, farklı kaynak, haberin ±`hours` saati İÇİNDE (şimdiye göre
değil: yoksa rozeti "3 kaynak" diyen eski haberin paneli boşalıyordu) — AMA
paylaşılan entity'lerden en az biri bu pencerede "ayırt edici" olmalı
(bkz. `_distinguishing_entity_keys`). Aksi halde sadece "Türkiye" +
"İstanbul" gibi neredeyse HER Türkçe haberde geçen iki jenerik lokasyonu
paylaşan iki alakasız makale (ör. bir röportaj ile bir futbol maçı)
%100 skorla "aynı olayı anlatıyor" sayılıyordu (24 Ağu 2026'da canlıda
bulundu — bkz. CLAUDE.md).

Entity kesişimine göre ilgili haberleri bulur (ilişki grafı, Pro+ özelliği).
Ayrı bir ilişki tablosu YOKTUR — son 500 entity'li haber on-the-fly
taranır, ortak entity sayısına (eşitlikte tarihe) göre sıralanır.
Paylaşılan entity'lerden EN AZ biri "ayırt edici" olmalı (bkz.
`_distinguishing_entity_keys` — corroboration/story-cluster ile AYNI
fonksiyon, aynı jenerik-entity kavramı). Bu filtre 24 Ağu 2026'da
eklendi: `_find_corroborating_articles`'daki jenerik-entity bug'ı
düzeltilirken, `get_related`'ın AYNI zayıflığı (üstelik daha hafif bir
eşikle — tek bir ortak entity bile yetiyordu) hiç kontrol edilmemiş
olduğu fark edildi. Canlı testte doğrulandı: "Ankara" paylaşan HERHANGİ
iki haber (bir yangın haberiyle bir futbol maçı, bir cinayet haberi,
bir sınav sonucu haberi...) "ilgili" sayılıyordu — bu ÜCRETLİ bir
özellik olduğu için etkisi corroboration'dan daha ciddiydi.

"Bu haberi kim nasıl anlatıyor" — aynı olayı kapsayan diğer kaynaklar
(v2.2, rakip taraması — Ground News Blindspot'un küçük ölçekli hali).
İki sinyali BİRLEŞTİRİR:
1. Semantik (ChromaSearchRepository.find_similar) — farklı kelimelerle
anlatılan ama embedding'i yakın olan makaleler.
2. Entity-overlap (`_find_corroborating_articles`) — kartta gösterilen
"N kaynak doğruluyor" rozetiyle (`corroboration_count`) BİREBİR AYNI
kriter. Eskiden panel SADECE (1)'i kullanıyordu; rozet (2)'ye göre
hesaplandığı için rozet "2 kaynak" derken panel eşik (0.72) tutmadığında
"kaynak bulunamadı" gösterebiliyordu (20 Ağu 2026'da canlıda bulundu).
Artık rozetin saydığı her kaynak panelde de garanti görünür.
Semantik sonuçlar EK OLARAK entity doğrulamasından geçer: kısa/kalıplaşmış
haber şablonlarında (ör. "X'de orman yangını çıktı") embedding benzerliği
FARKLI gerçek olayları (farklı şehirlerdeki farklı yangınlar) aynı "story"
sayabiliyordu — hiçbir entity paylaşmadıkları halde (24 Ağu 2026'da canlıda
bulundu: Ankara'daki bir yangın haberi, Kaş/Kemer/Bursa/Uludağ'daki alakasız
yangınlarla eşleşmişti). Hedefin en az bir ayırt edici entity'si varsa
(`_distinguishing_entity_keys`), semantik bir eşleşme SADECE bu entity'lerden
birini paylaşıyorsa kabul edilir. Hedefin hiç ayırt edici entity'si yoksa
(ör. NER hiçbir şey çıkaramadıysa) doğrulama atlanır — elimizde ayırt edecek
sinyal yoksa semantik sonucu olduğu gibi bırakmak, hepsini elemekten iyidir.
`search_repository` opsiyoneldir — ChromaDB yapılandırılmamışsa sadece (2)
çalışır, çökmez. Sonuçlar skora göre azalan sıralanır, `limit` ile kesilir.

Hedef yoksa (silinmiş/negatif/uydurma ID) None → router 404. Eskiden
semantik arama + entity-overlap yine de koşup boş liste dönüyordu
(12 Eyl 2026 güvenlik turu: /news/-999/sources canlıda 200 dönüyordu).

Kanıt kapısı: retrieval skorları `settings.rag_retrieval_threshold`
altındaysa Groq'a HİÇ gidilmez (kota harcanmaz). Habere özel modda
hedef makale eşikten muaftır — kullanıcı zaten O haberi soruyor.
Dönüş `None` ise (sadece habere özel modda) `article_id` bulunamadı
demektir, router 404 döner. Groq tüm denemeleri tüketirse
`QuestionAnsweringError` fırlatır (fail-open DEĞİL, bkz. spec 'Amaç').
`ui_language` (opsiyonel, "TR"/"EN") — SADECE kanıt-yok şablonunun
dilini seçer, frontend'in kesin bildiği arayüz dili. 27 Ağu 2026'da
canlıda bulundu: `_looks_turkish` karakter sezgisi aksansız Türkçe
soruda ("gram altin tekrar cikar mi" — hiç ğüşıöç yok) yanlış EN
tahmin ediyordu, TR sitede cevap İngilizce geliyordu. Verilmezse
(eski istemci/doğrudan API) eski heuristiğe düşülür.

## `src/domain/models/security_event.py`

Güvenlik günlüğü (security audit trail) domain modeli — 13 Eylül 2026.
12 Eylül olayının dersi: DB'de `users.created_at`, nginx logunda IP vardı ama
ikisi kalıcı olarak bağlı değildi — "bu hesabı açan gerçekten şu IP miydi?"
sorusu saniye eşleştirerek cevaplandı. Bu model olayı, kaynağı (IP, user-agent),
hedefi (e-posta/kullanıcı) ve nginx'in `request_id`'sini TEK satırda tutar;
nginx access log ↔ app log ↔ bu tablo aynı `request_id` ile birbirine bağlanır.
Tek tablo, `category` ile bölümlenmiş (auth/access/abuse/admin): yeni bir olay
tipi eklemek = `EventType`'a bir sabit, şema değişmez. Kişisel veri içerir
(IP/e-posta/UA) → retention job 90 gün sonra siler. Parola, session token,
API anahtarı, cookie veya Authorization header'ı ASLA bu modele girmez.

## `src/domain/policies/ingest_policy.py`

Alım (ingest) politikası — analiz bütçesi kime harcanır (29 Eylül 2026, S2).
Groq günlük token kotası doyduğunda (prod'da akşamları iki model de tükeniyor)
bütçenin ESKİ habere gitmesi kullanıcı için değersiz: dünkü maçın yayın saati
haberi analiz edilirken bugünün haberi sırada bekliyor. Bu politika saf bir
fonksiyondur: yaş süzgeci, tazelik sıralaması ve bütçe sınırı tek yerde.

## `src/domain/schemas/news_schema.py`

31 Ağu 2026 (kullanıcı isteği): trust_score'un HANGİ bileşenden kaç puan
geldiğini gösterir — NewsCard'ın güven rozeti hover metninde her haber
için AYNI statik yüzdeler yerine gerçek sayıyı gösterebilmesi için. Tek
doğruluk kaynağı `domain/scoring/trust.py::trust_score_breakdown` —
frontend'in kendi kopyası (NewsCard.tsx) sadece MAX puanları (35/45/20)
formatlamak için tutuyor, hesabın kendisini değil.

Opsiyonel, frontend'in kesin bildiği arayüz dili ("TR"/"EN") — SADECE
kanıt-yok şablonunun dilini seçer (bkz. NewsService._no_evidence_response
docstring'i, 27 Ağu 2026 canlı bug'ı: aksansız Türkçe soruda karakter
sezgisi yanlış EN tahmin ediyordu). Tanınmayan/boş değer sessizce eski
heuristiğe düşer, doğrulama hatası fırlatmaz.

## `src/domain/scoring/trust.py`

Görünür "güven skoru" — quality/credibility/corroboration'ı tek bir 0-100
sayıya birleştiren saf hesap, dış bağımlılık yok (bkz. quality.py/credibility.py
ile aynı felsefe). SAKLANMAZ — her okumada hesaplanır, çünkü corroboration_count
zamanla artabilir (yeni bir kaynak aynı olayı doğrularsa) ve saklanan bir değer
bu durumda bayatlar.
31 Ağu 2026 (kullanıcı isteği): `NewsCard`'daki rozetin hover metni her
haberde AYNI statik yüzdeleri ("kaynak güvenilirliği %45" gibi) yazıyordu —
o haberin GERÇEKTEN kaç puan aldığını göstermiyordu. `trust_score_breakdown`
bunun için eklendi; `compute_trust_score` artık onun parçalarının TOPLAMI
(round(sum) DEĞİL, sum(round(parça))) — kullanıcı hover'daki 3 sayıyı elle
toplasa, kartın üstündeki toplamla HER ZAMAN eşleşsin diye bilinçli tercih.

## `src/domain/services/name_verification.py`

Cevaptaki özel isimleri kanıttaki yazımla doğrular (RAG, 7 Eki 2026 canlı bulgu).
Model, kanıtta doğru yazılmış bir ismi bozabiliyor (Osimhen → "Osimren"/"Osimiren"). Burada
kanıtta AYNEN geçmeyen ama kanıttaki büyük harfli bir kelimenin 1-2 harf farkıyla yazılmış
hâli olan isimler kanıttaki yazıma çevrilir. Yanlış düzeltme eksik düzeltmeden kötüdür; bu
yüzden her belirsizlikte (kısa kelime, soruda geçen yazım, eşit uzaklıkta birden çok aday,
kanıtta küçük harfle geçen sıradan kelime) metne DOKUNULMAZ.
Saf fonksiyon: dış bağımlılık yok. Yalnız yazım hatasını yakalar; modelin tamamen farklı bir
isim uydurmasını (Icardi yerine Mertens) yakalamaz.

## `src/domain/services/subscriber_matching.py`

Bilinen "yanlış dost" (false friend) çakışmaları: bir kök harf düzeyinde
BAŞKA, dilbilgisel olarak alakasız bir kelimenin çekimli haliyle çakışıyorsa
(ör. "altın" [gold] kökü, "alt" [under] kelimesinin "altı"+buffer "n"+"da/daki"
çekimiyle üretilen "altında"/"altındaki" ile TAM AYNI harfleri paylaşıyor).
\b-anchor tek başına bunu ayıklayamaz çünkü çakışan kelimenin önünde GERÇEK
bir kelime sınırı var (gözaltı bug'ından farkı — orada sınır yoktu). Gerçek
morfolojik analiz olmadan bu ayrım yapılamaz (bkz. `_stem_tr` benzeri
"pragmatik, gerçek analiz değil" felsefesi), bu yüzden bilinen çakışan TAM
kelimeler için küçük, elle bakımı yapılan bir istisna listesi tutuyoruz
(27 Ağu 2026'da canlıda "gram altın" e-posta uyarısıyla bulundu — "İşgal
altındaki topraklar" yanlışlıkla eşleşiyordu).

Kelimenin tamamını al ("tren" → "trendyol"), sonra kalan parçanın gerçek bir
çekim eki dizisi olup olmadığına bak. Saf önek eşleşmesi "tren" anahtar
kelimesini "Trendyol"/"trend"e de eşleştiriyordu (29 Eyl 2026).

Başlık/özet/içerikte geçen ilk anahtar kelimeyi döner, yoksa None.
Eşleşme kelimenin/ifadenin BAŞINDA aranır (`\\bifade`), metnin herhangi bir
yerinde geçen ham bir alt dizi olarak DEĞİL — aksi halde "altın" gibi bir
kök, "gözaltına" gibi dilbilgisel olarak alakasız bir kelimenin ORTASINDA
da eşleşir (26 Ağu 2026'da canlıda bulunan bug, news_service._keyword_relevance
ile aynı sınıf — bkz. o fonksiyonun docstring'i). Sağdan sınırlamıyoruz,
çünkü çekim eklerini ("altının") yakalamak istiyoruz. Çok kelimeli bir
keyword ("gram altın") için ifadenin YAN YANA geçmesi gerekir — boşluk da
literal karakter olarak regex'e dahil olur.
Bu \\b-anchor tek başına yetmiyor bazı köklerde: "altın" (gold) ile
"altında"/"altındaki" ("alt" [under] kelimesinin çekimli hali) harf
düzeyinde TAM AYNI — ikisinin de önünde gerçek bir kelime sınırı var,
gerçek morfolojik analiz olmadan ayırt edilemez (27 Ağu 2026'da canlıda
bulundu). `_term_occurs_in` bilinen böyle çakışmaları `_FALSE_FRIEND_WORDS`
istisna listesiyle eler.

## `src/domain/services/turkish_morphology.py`

Pragmatik Türkçe çekim eki tanıma — gerçek morfolojik analiz DEĞİL.
Anahtar kelime eşleştirmesi "kelimenin BAŞINDA" arar ki çekimleri yakalasın
("tren" → "trenin", "trenler", "trende"). Ama saf önek eşleşmesi kökle
BAŞLAYAN her kelimeyi de yakalar: "tren" → "Trendyol", "trend" (29 Eylül 2026'da
canlı bülten e-postasında bulundu: HT Spor'un "Trendyol Süper Lig" haberi "tren"
anahtar kelimesiyle eşleşti). Çözüm: kökten sonra kalan parça BOŞ ya da geçerli
bir çekim-eki DİZİSİ olmalı; "dyol", "d" gibi artıklar çekim eki değildir.
Ek listesi `news_service._stem_tr` tarafından da kullanılır (tek doğruluk kaynağı,
application → domain bağımlılık yönü korunur).

## `src/domain/topics.py`

Haber konuları için TEK doğruluk kaynağı (29 Eylül 2026, S1).
Eskiden aynı liste 5+ yerde elle kopyalanıyordu (analiz prompt'u, e-posta
etiketleri, frontend filtre/bülten/etiket sözlükleri). Buraya yeni bir konu
eklemek = `TOPICS`'a bir `Topic` satırı + `python scripts/gen_frontend_topics.py`.
Kimlikler (`Topic.id`) İngilizce sabit değerlerdir ve DB'de bu haliyle saklanır —
ASLA yeniden adlandırma. Etiketler dil sözlüğüdür (yeni dil = anahtar eklemek).
`hint`: yalnızca birbirine karışan konular için analiz prompt'una giren kısa ipucu
(her karakter her Groq çağrısında tekrarlanır → kısa tut).

## `src/infrastructure/config/settings.py`

Worker kaynakları SIRAYLA işler (bkz. kafka_consumer.py) — Groq rate limit
ağırlaşınca tek bir yoğun kaynak (ör. TRT Haber) TÜM yeni haberlerini
bitirmeden sıradaki kaynağa geçilemiyor, bu da diğer 16 kaynağı (CNN Türk
dahil) saatlerce aç bırakabiliyordu (31 Ağu 2026'da canlıda bulundu).
Bu limit kaynak başına çalıştırma başına en fazla kaç YENİ haber analiz
edileceğini sınırlar; kalanlar bir sonraki taramada (10dk'da bir) işlenir.
0 = sınırsız (eski davranış).

Bu yaştan (saniye) eski scrape emirleri worker tarafından atlanır — emir
"bu kaynağı ŞİMDİ tara" demek, aynı kaynak sonraki scheduler turunda
zaten yeniden istenir. Bu olmadan worker'ın işleme hızı (Groq beklemeleri
yüzünden kaynak başına ~12 dk) scheduler'ın üretim hızının (10 dk'da 17
emir) çok altında kaldığı için kuyruk hiç erimiyordu (28 Eyl 2026: 38.881
mesajlık backlog). 0 = kapalı (her emir işlenir).

İki ardışık Groq isteği arasındaki minimum bekleme (saniye) — TEK doğruluk
kaynağı, hem update_news_from_source'un makale döngüsünde hem
reanalyze_missed'in kendi döngüsünde hem de kafka_consumer._process'in
kaynaklar-arası/reanalyze-öncesi-sonrası boşluklarında kullanılır.
1 Eyl 2026'da canlıda bulundu: eski sabit 2sn RPM=30'u hedefliyordu ama
Groq'un openai/gpt-oss-20b için asıl darboğazı TPM=8000 (token/dk) —
ölçülen ortalama ~514 token/istek ile güvenli hız dakikada ~15.6 istek
(60/15.6≈3.85s), 2sn bunun ~2 katı hızlıydı. ÜSTELİK throttle SADECE
update_news_from_source'un KENDİ döngüsü içindeydi — reanalyze_missed'in
3 çağrısı arasında VE bir kaynağın işi bitip sıradakine geçilirken hiç
bekleme yoktu (17 kaynak art arda, hiç boşluksuz). Groq'un rate limit'i
gerçek bir "günlük kota" değil sürekli dolan bir kova (leaky bucket) —
canlı ölçümle doğrulandı (x-ratelimit-reset-requests, kullanılan istek
başına 86.4s artıyor: 86400s/1000 RPD). Günlük toplam tüketim (TPD/RPD)
rahat ama burst'ler kovayı anlık boşaltıp dakikalarca 429'a çarpıyordu.

Ana analiz pipeline'ının dağıtıldığı Groq modelleri (virgülle ayrılmış).
Her modelin TPM kovası BAĞIMSIZ (10 Eyl 2026 canlı ölçümle doğrulandı,
ikisi de 8000 TPM) - tek modelin tüm 17 kaynağı karşılayamaması
(bkz. groq_pool.py docstring) buradan çözülür. Kaynak->model statik
ataması YOK, PooledGroqAnalyzer her çağrıda dinamik seçer. qwen/
qwen3.6-27b BİLİNÇLİ OLARAK YOK - content içine <think> gömüyor,
mevcut JSON parser'ı kırar (eski llama-3.1-8b-instant felaketiyle aynı
sınıf hata). Tek eleman verilirse eski tek-model davranışı korunur.

Taşma katmanı (7 Eki 2026): iki birincil model günlük kotada (TPD) tükenince
devreye girer. Birincillerin TPD'si ~200K/model, günlük talep ~440K+ idi ->
haberlerin ~%13'ü nötr-fallback'e düşüyordu. gpt-oss-120b AYRI bir TPD
havuzu (RAG/sorgu genişletmeyle paylaşılır, o yüzden yalnız taşmada
kullanılır). Boş bırakılırsa taşma kapanır.

Groq ücretsiz planı 24 Ara 2026 itibarıyla model başına 100 İSTEK/gün (10/dk,
200K token/gün). Taşma modeli Soru Sor + arama genişletmeyle ortak: worker
en çok bu kadarını kullanır, kalanı kullanıcı özelliklerine kalır.

Bülten iptal linki HMAC secret'ı (12 Eyl 2026 güvenlik turu, bkz.
adapters/api/subscription_tokens.py). Boşsa api_key kullanılır — ayrı
tutmanın tek faydası API_KEY rotasyonunda eski maillerdeki iptal
linklerinin kırılmaması.

Sorgudaki hiçbir kelime haberlerde geçmiyorsa anlamsal sonuç ancak bu skorun üstündeyse
gösterilir. 25 Ara 2026'da canlı veride ölçüldü: anlamsız sorgular en çok 0,557 aldı,
yabancı dildeki gerçek sorgular ("minimum wage", "terremoto") 0,58 ve üstü.

── RAG soru-cevap (roadmap #13) ────────────────────────────────────────
Kanıt kapısı eşiği: hybrid_search/get_story_cluster skoru bu değerin
altındaki adaylar Groq'a hiç gönderilmez (NewsService.answer_question).
0.5 varsayımıydı, 27 Ağu 2026'da canlı QA'da İLK gerçek kalibrasyon
verisiyle 0.4'e indirildi: "İsrail Türkiye savaşı çıkar mı?" sorusuna
doğrudan ilgili bir haber ("İsrailli bakandan Türkiye açıklaması!")
arama sayfasında %46 (0.46) skorla listeleniyordu — gerçekten ilgili
olduğu halde 0.5 eşiği yüzünden RAG'a hiç girmiyor, "bilgim yok"
dönüyordu. Hâlâ TEK bir veri noktasına dayanıyor — daha fazla gerçek
soruyla (özellikle alakasız adayların ne skorla geldiğini de gözlemleyip
yanlış-pozitif riskini kontrol ederek) yeniden kalibre edilmeli.

RAG tam metin zenginleştirmesi (7 Eki 2026, spec 2026-10-07-rag-tam-metin-design.md).
Kanıt paketindeki en iyi `rag_fetch_top_n` haberin makale gövdesi soru anında çekilir,
soruyla en alakalı pasajlar (haber başına `rag_passage_token_budget` token) LLM'e verilir.
120b'de RAG payı ~50K token/gün: ham tam metin günde ~10 soruya mal olurdu, o yüzden pasaj
seçimi şart. Metin DB'ye YAZILMAZ (telif kararı), yalnız kısa TTL'li cache'te yaşar.

── TLS sertifika izleme (16 Ara 2026) ──────────────────────────────────
nginx'in SUNDUĞU sertifikanın kalan gününü ölçer (bkz. tls_expiry_job.py).
Boş = kapalı (dev'de nginx yok); prod compose `nginx` verir. SNI adı
FRONTEND_URL'nin host'undan türetilir.

## `src/infrastructure/logging/logger.py`

Uçtan uca izleme (13 Eyl 2026): nginx access log ↔ app log ↔
security_events aynı request_id ile bağlanır. İstek dışı (worker,
startup) satırlarda alan hiç yazılmaz.

## `src/infrastructure/logging/request_id.py`

İstek kimliği (request_id) ContextVar'ı — framework bağımsız (13 Eylül 2026).
`logger.py` her JSON satırına request_id ekler; bu değeri HTTP katmanı
(`adapters/api/request_context.py`) set eder. ContextVar'ın burada, altyapı
katmanında yaşamasının sebebi bağımlılık yönü: infrastructure hiçbir adapter'ı
import edemez. Aksi (logger → adapters/api → fastapi) 13 Eyl 2026'da scheduler'ı
(fastapi'siz light image) crash-loop'a soktu. Worker/scheduler gibi HTTP'siz
süreçlerde değer hep None kalır, log satırında alan hiç yazılmaz.

## `src/main.py`

request_id: nginx'in X-Request-ID'si (yoksa üretilir) → ContextVar → JSON log +
security_events + yanıt header'ı. Middleware'ler ters sırada sarar; bu en
dışta olmalı ki CORS dahil her şey request_id'li çalışsın (13 Eyl 2026).

Kullanım kaydını yazar; yalnız kişisel API anahtarı kullanıcıya yazılır.
Sitede gezinme anonim sayılır: günlük kota API kullanımı içindir (24 Ara 2026 kararı).

## `tests/adapters/test_analysis_common.py`

build_analysis_prompt sözleşme + boyut regresyon testleri.
31 Ağu 2026 (roadmap #25): şablon metni TPD maliyetini düşürmek için
sıkıştırıldı. Bu test iki şeyi garanti eder: (1) sıkıştırma alan sözleşmesini
bozmadı — GroqAnalyzer/HuggingFaceAnalyzer'ın parse_analysis_json'a
beklediği her alan hâlâ prompt'ta açıkça isteniyor, (2) şablon tekrar
şişmesin diye sabit bir karakter bütçesi altında kalıyor (makale
içeriğinden bağımsız kısım — [:1000] kırpması olmadan ölçülür).

## `tests/adapters/test_auth_router.py`

27 Ağu 2026'da CANLIDA bulundu: bu dosyadaki birden fazla register testi
(test_register_creates_user, test_register_tier_defaults_to_free, vb.)
`get_email_adapter`'ı hiç mock'lamıyordu — `.env`'deki GERÇEK SMTP_USER/
SMTP_PASSWORD ile her tam test koşusunda gerçek bir doğrulama maili
gönderiliyordu (test@/new@/ok@example.com — Null MX, kullanıcının kendi
Gmail'ine 3 bounce olarak geri döndü; bir diğeri ise GERÇEK bir
şirkete gitmiş olabilirdi). 25 Ağu 2026'daki Sentry sızıntısıyla (bkz.
conftest `_no_real_sentry_calls`) BİREBİR AYNI bug sınıfı — bu test
conftest'e eklenen ağ-izolasyon fixture'ının smtplib.SMTP'yi GERÇEKTEN
engellediğini kanıtlar, bireysel testlerin unutmasına güvenmez.

## `tests/adapters/test_groq_query_expander.py`

27 Ağu 2026'da canlı QA diagnostiğinde bulundu: GroqQueryExpander hâlâ
GroqAnalyzer (worker, sürekli akış) ile AYNI modeli (openai/gpt-oss-20b)
kullanıyordu, aynı gün GroqQuestionAnswerer için doğrulanan model-başına
TPD kotası (roadmap #23) gereği bu paylaşımlı havuz neredeyse hep dolu
çıktı (canlı diagnostik script'inde 199.651/200.000 gözlendi, arka arkaya
6 sorguda TÜMÜNDE \"Sorgu genişletme başarısız (429)\" düştü — fail-open
olduğu için arama bozulmuyor ama genişletme özelliği fiilen hiç
çalışmıyor). GroqQuestionAnswerer'la AYNI çözüm: ayrı bir modele taşı.

## `tests/adapters/test_groq_question_answerer.py`

27 Ağu 2026 canlı bug: RAG ve haber analiz hattı (worker, 17 kaynak,
sürekli akış) AYNI Groq modelini (openai/gpt-oss-20b) kullanıyordu.
Groq'un günlük token kotası (TPD) MODEL BAŞINA ayrı bir havuz (resmi
docs tablosu + canlı 429 yanıtının model adını belirtmesiyle doğrulandı,
bkz. CLAUDE.md roadmap #23) — worker'ın sürekli tükettiği paylaşımlı
havuz RAG'ı neredeyse hiç pay bulamaz hale getiriyordu, canlıda 3 ayrı
503 ("Groq rate limit ... interaktif istek beklemeden başarısız") ile
gözlemlendi. RAG'ı ayrı bir modele (gpt-oss ailesinden, JSON-güvenli —
qwen ailesi <think>'i content'e gömüp parse'ı bozuyor) taşımak bağımsız
bir TPD havuzu açıyor.

## `tests/adapters/test_kafka_consumer_backlog.py`

Worker'ın Kafka kuyruğunda bayat scrape emirlerini atlaması + uzun işleme
süresine rağmen consumer group'ta kalması.
28 Eyl 2026'da prod taramasında bulundu: scheduler 10 dk'da bir 17 emir
üretirken worker Groq rate-limit beklemeleri yüzünden bir kaynağı ~12 dk'da
bitiriyordu — `news_updates`'ta 38.881 mesajlık, hiç erimeyen bir backlog
birikmişti. Ayrıca aiokafka'nın varsayılan max_poll_interval_ms'i (5 dk) tek
bir mesajın işlenme süresinden kısa olduğu için worker sürekli gruptan
atılıyordu (rpk: STATE Empty, MEMBERS 0).
Bir scrape emri "bu kaynağı ŞİMDİ tara" demek — eskimiş bir emri işlemek
hiçbir şey kazandırmaz, aynı kaynak zaten sonraki scheduler turunda yeniden
istenecek.

## `tests/adapters/test_limiter.py`

slowapi limiter storage seçimi — 19 Ağu 2026 güvenlik denetiminde bulundu:
prod `uvicorn --workers 2` ile çalışıyor ama limiter'ın storage_uri'si hiç
set edilmemişti → slowapi'nin varsayılan in-memory sayacı her worker'da AYRI
tutulur, yani kodda "15/minute" yazsa da canlıda fiilen ~2x'e kadar gevşiyordu
(gerçek istekle doğrulandı: art arda 18 login denemesi hiç 429 almadı).
REDIS_URL zaten prod'da dolu (cache için) — limiter'ın da onu paylaşması
worker'lar arası tutarlı bir sayaç sağlar.

## `tests/adapters/test_openapi_schema.py`

Public OpenAPI şeması (/docs, /openapi.json) neyi göstermeli testleri.
1 Eyl 2026'da kullanıcı fark etti: /docs kimlik doğrulaması gerektirmeden
HERKESE açık (main.py'de docs_url kapatılmamış, bilinçli — self-serve
/api/v1 geliştirici portalı için). Ama /admin/* uçları da (rol/tier
değiştirme, sponsor CRUD) aynı public şemada tam path+schema detayıyla
görünüyordu — çağrı hâlâ require_moderator/require_admin/require_owner ile
korunuyor (bkz. test_admin_router.py), yani bu bir yetkisiz erişim AÇIĞI
DEĞİL, ama admin API yüzeyinin tamamını (hangi path'ler var, hangi alanları
kabul ediyor) anonim bir ziyaretçiye Swagger'ın "Try it out" formuyla
sunmak gereksiz keşif kolaylığı sağlıyordu. Düzeltme: admin_router'a
include_in_schema=False — davranış (auth/routing) DEĞİŞMİYOR, sadece
dokümantasyon görünürlüğü kapanıyor.

## `tests/adapters/test_request_context.py`

İstek bağlamı: gerçek istemci IP'si + uçtan uca request_id (13 Eylül 2026).
Güven sınırı: prod'da app iç ağda, sadece nginx ulaşıyor; nginx `X-Real-IP`'yi
kendi `$remote_addr`'ından (Cloudflare düzeltmesi geçmiş) yazıp istemcinin
gönderdiğini EZİYOR, `X-Request-ID`'yi de kendi `$request_id`'sinden basıyor.
Bu yüzden app bu iki header'a güvenebilir; header yoksa (dev, doğrudan 8000)
bağlantı adresine / kendi ürettiği id'ye düşer.
Bulgu (13 Eyl): uvicorn `--proxy-headers`/`--forwarded-allow-ips` ile
başlatılmıyor → `request.client.host` prod'da NGINX'in iç IP'si; slowapi
`get_remote_address` ile TÜM ziyaretçileri tek kovada sayıyordu. `client_ip`
artık limiter'ın da anahtarı.

## `tests/adapters/test_security_event_repository.py`

security_events güvenlik günlüğü — repository testleri (13 Eylül 2026).
12 Eylül olayında DB'de `created_at` vardı, nginx logunda IP vardı ama ikisi
kalıcı olarak bağlı değildi; "bu hesabı kim açtı?" sorusu saniye eşleştirerek
cevaplandı. Bu tablo olayı, IP'yi, user-agent'ı ve nginx'in `request_id`'sini
tek satırda tutar. Kişisel veri içerdiği için 90 gün sonra silinir.

## `tests/adapters/test_subscription_router.py`

/subscriptions endpoint testleri.
12 Eylül 2026 güvenlik turu: bülten uçları daha önce tamamen kimliksizdi —
herkes herkesin adına abone olabiliyor (canlıda denendi: site sahibinin
adresine "BaskaBiriBunuYazdi" anahtar kelimesiyle abonelik açıldı), herkes
herkesi çıkarabiliyor, DELETE'in 200/404 farkı hangi adresin abone olduğunu
ifşa ediyordu. Yeni kurallar:
POST /subscriptions/           → X-API-Key VEYA e-postası body'dekiyle
eşleşen, e-postası DOĞRULANMIŞ oturum
DELETE /subscriptions/{email}  → X-API-Key VEYA e-postası eşleşen oturum
GET /subscriptions/unsubscribe → email + HMAC imzalı token (mail linki)

## `tests/adapters/test_subscription_tokens.py`

Bülten iptal linki imzası (12 Eylül 2026 güvenlik turu).
`GET /subscriptions/unsubscribe?email=...` daha önce SADECE e-posta adresini
alıyordu — adresi bilen herkes başkasını abonelikten çıkarabiliyordu (canlıda
bir "güvenlik araştırmacısı" tarafından denenip mail ile ihbar edildi). Link
artık e-postaya bağlı bir HMAC imzası taşıyor; imza sunucu secret'ı olmadan
üretilemez, adres değişince geçersizleşir.

## `tests/adapters/test_user_repository_api_key.py`

Kullanıcı API anahtarı saklama biçimi (12 Eylül 2026 güvenlik turu).
`users.api_key` düz metin saklanıyordu — DB sızıntısında/yedek dosyasında tüm
anahtarlar doğrudan kullanılabilir olurdu. Anahtar rastgele 24 byte
(`secrets.token_urlsafe`) olduğu için bcrypt gibi yavaş bir hash gereksiz;
SHA-256 yeterli ve kolon (String(64)) tam hex uzunluğunda. Ham anahtar sadece
üretildiği yanıtta görünür, bir daha okunamaz.

## `tests/application/test_news_service.py`

"adana" araması, kökü "ada" olduğu için "havadan" gibi alakasız bir
kelimenin İÇİNDE geçen "ada" alt dizisini eşleştirmemeli (20 Ağu 2026'da
canlıda bulundu: "Adana" araması en yüksek skorla "havadan" geçen alakasız
bir habere gidiyordu). Kök yalnızca bir kelimenin BAŞINDA eşleşmeli
(çekim eki bulma niyeti budur — bkz. `_canonical_terms` docstring),
kelimenin ortasında rastgele bir alt dizi olarak değil.

27 Ağu 2026'da RAG canlı QA'sında bulundu: Python'un varsayılan
`.lower()`'ı Türkçe büyük "İ"yi (U+0130) tek bir "i" değil "i" + birleşen
nokta işaretine çeviriyor ("İsrailli".lower() -> "i̇srailli") — bu da
"\\bisrail" gibi bir eşleşmenin başlangıç noktasını bozup KAÇMASINA yol
açıyordu. "İsrailli bakandan Türkiye açıklaması!" başlıklı gerçek bir
haber "israil" sorgusuyla hiç eşleşmiyordu (RAG kanıt kapısı yanlışlıkla
"kanıt yok" diyordu).

## `tests/application/test_question_retrieval.py`

Doğal dilli soruda arama kalitesi (16 Eki 2026, "Beşiktaş Avrupa Ligi'nde kaç gol attı").
Canlıda bulunan iki kök neden:
1. Soru çerçevesi sözcükleri ("kaçıncı", "kaçta") skor bölenini şişiriyor ve SQL
aday havuzuna `%kac%` gibi alt dizilerle çöp haber sokuyordu.
2. Konuyu belirleyen terim ("beşiktaş") küçük harfle yazılınca özel isim sayılmıyor,
"gol/lig/avrupa" gibi genel kelimelerle EŞİT ağırlıkta kalıyordu.

## `tests/conftest.py`

`sentry_sdk.init()`'in HİÇBİR test sırasında gerçekten çağrılmamasını
garanti eder — `.env`'de (yerel geliştirmede kazayla) gerçek bir SENTRY_DSN
dursa bile.
25 Ağu 2026'da bulundu: `app_client` fixture'ı `src.main`'i reload eder,
o da modül seviyesinde `init_sentry("app")` çağırır (main.py:48) — bu hiç
mock'lanmıyordu. Yerel `.env`'e prod aktivasyonu için gerçek DSN eklenince
HER lokal test koşusu (router testlerinin büyük kısmı `app_client`
kullanıyor) sessizce gerçek Sentry'ye event gönderdi. `tests/infrastructure/
test_sentry.py`'deki testler `init_sentry()`'yi kendi başına doğru test
ediyor (settings + sentry_sdk.init ayrı ayrı mock'lanıyor) — bu fixture
onların YERİNE geçmiyor, sadece test SÜİTİNİN GENELİNİ gerçek ağ
çağrısından izole ediyor (autouse — hiçbir testin unutmasına gerek yok).

`smtplib.SMTP`/`requests.post`'un HİÇBİR test sırasında gerçek bir ağ
bağlantısı açmamasını garanti eder — `.env`'de (yerel geliştirmede)
gerçek SMTP_USER/SMTP_PASSWORD ve RESEND_API_KEY dursa bile.
27 Ağu 2026'da canlıda bulundu (Sentry'nin 25 Ağu'daki sızıntısıyla
BİREBİR AYNI bug sınıfı): `test_auth_router.py`'deki birden fazla
register testi `get_email_adapter`'ı hiç mock'lamıyordu — her tam test
koşusunda `auth_router.register()`'ın koşulsuz çağırdığı
`_send_verification_email` GERÇEK SMTP kimlik bilgileriyle gerçek bir
doğrulama maili gönderdi (test@/new@/ok@example.com — Null MX, kullanıcının
kendi Gmail'ine bounce olarak geri döndü; bir diğeri ise gerçek bir
üçüncü tarafa gitmiş olabilirdi). Sentry'deki gibi TEK bir yeri mock'lamak
(`get_email_adapter`) yeterli değil — yeni bir router/endpoint aynı hatayı
tekrar yapabilir. Bunun yerine ağ SINIRININ kendisi (`smtplib.SMTP` +
Resend'in kullandığı `requests.post`) kapatılıyor — hangi kod yolu
çağırırsa çağırsın gerçek bir bağlantı asla açılamaz. Var olan testlerin
kendi `patch("smtplib.SMTP", ...)`/`patch("requests.post", ...)` blokları
bunun ÜSTÜNE güvenle katmanlanır (mock.patch iç içe geçince normal şekilde
geri yüklenir), bu fixture onların yerine geçmiyor, sadece unutulursa
diye bir güvenlik ağı.

slowapi'nin `limiter`'ı (`src/adapters/api/limiter.py`) modül
seviyesinde TEK bir singleton — `app_client` fixture'ı `src.main`'i
reload etse de bu nesne TÜM test session'ı boyunca aynı kalır, in-memory
sayaçları testler arasında birikir (11 Eylül 2026'da `/contact` testine
üç yeni test eklenince ortaya çıktı: dosyadaki toplam POST isteği sayısı
"5/minute" limitini aşıp SONRAKİ testleri 429 ile çökertti). Her testten
ÖNCE sıfırlanır ki testler birbirinden izole kalsın.

DB ve Kafka bağlantısı olmadan FastAPI TestClient döner.
Tüm HTTP katmanı testleri bu fixture'ı kullanmalı.
`SessionLocal` de patch'lenmeli, sadece `engine` YETMEZ: `main.py`'deki
`usage_tracking_middleware` her /api/v1/ isteğinden sonra `_log_api_usage`
background task'ını açıyor, o da `SessionLocal()` ile GERÇEK bir psycopg2
bağlantısı deniyordu. psycopg2 senkron olduğu için bu çağrı event loop'u
bağlantı timeout'u boyunca (~2sn) bloke ediyordu; hata `except`'te
yutulduğu için testler geçiyor ama her biri 2 saniye yavaşlıyordu
(29 Tem 2026'da cProfile ile bulundu: 124sn'lik bir koşunun 108sn'i
psycopg2 `_connect` içindeydi).

## `tests/domain/test_subscriber_matching.py`

27 Ağu 2026 bug: 'altın' (gold) kökü 'altında'/'altındaki' ("alt" [under]
kelimesinin çekimli hali, "altı" + buffer "n" + "da/daki") ile harf
düzeyinde çakışıyor — 'İşgal altındaki topraklar' gibi altınla hiç ilgisi
olmayan bir haber 'altın' uyarısını tetikliyordu. Bu ikisi gerçek
morfolojik analiz olmadan ayırt edilemez (aynı harfler), bu yüzden bilinen
çakışan tam kelimeler için küçük bir istisna listesi (_FALSE_FRIEND_WORDS)
gerekiyor — \\b-anchor tek başına yetmiyor çünkü 'altında' önünde gerçek
bir kelime sınırı var (bkz. gözaltı bug'ından farkı).

## `tests/infrastructure/test_deployment_config.py`

Docker Compose deployment config regression testleri.
10 Eylül 2026'da keşfedildi: `docker-compose.prod.yml`'deki scheduler
servisinin `SCRAPE_SOURCES` env var'ı hardcoded ve 6 kaynak eksikti
(Anadolu Ajansı, AA Ekonomi, Guardian Tech, TechCrunch, Hacker News,
The Verge) — bu kaynaklar prod'da scheduler tarafından HİÇ tetiklenmiyordu.
Bu test, prod compose'daki kaynak listesinin `settings.py`'deki kanonik
17-kaynak varsayılanıyla (dev compose'un da kullandığı) senkron kalmasını
garanti eder — gelecekte yeni bir kaynak eklenip sadece dev'e/settings.py'a
yazılıp prod compose'un unutulması durumunu yakalar.

## `tests/infrastructure/test_image_pipeline.py`

CI'da build → GHCR → sunucuda pull hattının parçaları birbiriyle senkron kalmalı.
7 Eki 2026: EC2'de `docker compose up --build` t3.small'ı kilitliyordu; imajlar artık
CI'da build ediliyor. Bu testler, compose'daki imaj adları / workflow matrisi / deploy
betiği arasında sessiz kopmayı (ör. yeni servis eklenip build matrisine unutulması
→ deploy'da `pull` hatası) CI'da yakalar.

## `tests/infrastructure/test_logger_no_web_deps.py`

Logger modülü web framework'e BAĞIMLI OLMAMALI (13 Eylül 2026 prod kesintisi).
`logger.py` request_id için `adapters/api/request_context`'i import edince o da
`fastapi`'yi çekti; scheduler `Dockerfile.light` (requirements-light, fastapi
YOK) ile çalıştığı için `setup_logging` import'unda `ModuleNotFoundError` ile
crash-loop'a girdi (restarts=10, 10 dk boyunca scrape tetiklenmedi). Kural:
`src/infrastructure/*` HİÇBİR ZAMAN `src/adapters/*` import etmez (bağımlılık
yönü Adapter → Application → Domain, infrastructure en altta); request_id
ContextVar'ı bu yüzden infrastructure'da yaşar, adapter onu sarar.

## `tests/infrastructure/test_nginx_config.py`

Prod nginx yapılandırması regresyon testleri.
12 Eylül 2026 güvenlik turu: `/api/metrics` (Prometheus metrikleri — endpoint
listesi, istek sayıları, Groq token sayacı) genel `/api/` proxy bloğu üzerinden
herkese açıktı; canlıda bir "güvenlik araştırmacısı" okudu. Prometheus metrikleri
Docker iç ağından (`app:8000/metrics`) topluyor, nginx üzerinden hiç geçmiyor —
dışarıya kapatmak hiçbir şeyi bozmaz.

## `tests/infrastructure/test_security_txt.py`

RFC 9116 security.txt regresyon testi (12 Eylül 2026 güvenlik turu).
"Güvenlik araştırmacısı" maillerinin gelmesini engelleyemeyiz ama iki şeyi
belirleyebiliriz: bulguların HANGİ kanaldan geleceğini ve ödül programı
OLMADIĞINI. security.txt tarayıcı/araştırmacı araçlarının ilk baktığı yer;
`Expires` alanı RFC'de zorunlu ve geçmiş bir tarih dosyayı geçersiz sayar —
bu test tarihin sessizce dolmasını yakalar.
