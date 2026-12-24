# Durum

Tek güncel tablo. Biten satırı sil; eski tablolar: [arsiv/durum-tablolari.md](arsiv/durum-tablolari.md).
Son güncelleme: 24 Aralık 2026.

## Karar bekleyen

| İş | Not |
|---|---|
| 🔴 Yeni sunucu seçimi | Google denemesi **25 Mart 2027**'de biter; Mart başında karar. Taşıma: `DEPLOY.md` |
| 🟡 Yedekten geri yükleme denemesi | Hiç yapılmadı; taşımayla birlikte |
| ⚪ Sunucu dışı yedek (R2) | Rafta: kart istenmiyor (kullanıcı kararı) |

## Yapılacak

| İş | Not |
|---|---|
| Hesap sayfasında parola ve isim değiştirme | Yok |
| Arama alaka eşiği | Anlamsız sorgu da sonuç döndürüyor |
| API, Redpanda/Chroma yokken açılmıyor | Açılışta bekliyor |
| S3 → S4 → S5 | Haber raf ömrü → iki dilli özet → çapraz dilli arama. Tasarım: `superpowers/specs/2026-09-29-*` |
| Filtre/liste arayüzü yenileme (C) | S5'ten sonra |
| Küçük işlev hataları | "İran" araması, kaynak rozeti ile panel sayısı farkı, tavan dolunca kaynak sırası, bildirim metni yalnız Türkçe, admin kullanıcı listesi ilk 100 kişi |
| Kod okunabilirliği | `account/page.tsx` (~780 satır) ve `news_service.py` (~1250 satır) dosyalara bölünebilir |
| Dependabot | #278 ve #279 (gruplu): gerçek ortamda dene, sonra al |

## Henüz bakılamayan

| Alan | Nasıl bakılır |
|---|---|
| Gerçek mailler uçtan uca (doğrulama, sıfırlama, bülten, abonelikten çıkma) | Kullanıcının posta kutusu gerekir |
| Pro üye canlı akışı: Soru Sor, canlı akış, bildirim, dışa aktarma | Geçici Pro hesap; Groq'a art arda istek atma |
| Yönetim paneli gerçek backend ile: sponsor, "okundu", yavaş yanıt | Yerel compose |
| Redis/Chroma/Kafka kapalıyken arka plan işleri | Yerel compose |
| Metin okuma düğmesi, Firefox, Safari, gerçek telefon | Elle |
