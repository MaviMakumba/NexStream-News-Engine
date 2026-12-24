// Backend hata metinlerini kullanıcının diline çevirir. `ApiError`'a isimle değil
// `status` alanıyla bakılır ki bu dosya api.ts'e bağımlı olmasın (node --test ile koşar).
export type ErrorLang = "TR" | "EN";

const KNOWN: Record<string, Record<ErrorLang, string>> = {
  "Invalid email or password": { TR: "E-posta veya parola hatalı.", EN: "Wrong email or password." },
  "Email already registered": { TR: "Bu e-posta zaten kayıtlı.", EN: "This email is already registered." },
  "Account is deactivated": { TR: "Bu hesap kapatılmış.", EN: "This account is deactivated." },
  "Invalid or expired reset token": {
    TR: "Bağlantı geçersiz veya süresi dolmuş. Yeniden parola sıfırlama isteyin.",
    EN: "This link is invalid or has expired. Request a new password reset.",
  },
  "Invalid or expired verification token": {
    TR: "Doğrulama bağlantısı geçersiz veya süresi dolmuş.",
    EN: "This verification link is invalid or has expired.",
  },
  "Log in to this account before verifying its email": {
    TR: "Önce bu hesapla giriş yapın, sonra bağlantıya yeniden tıklayın.",
    EN: "Log in to this account first, then open the link again.",
  },
  "Parola yanlış.": { TR: "Parola yanlış.", EN: "Wrong password." },
  "Owner hesapları bu şekilde silinemez.": {
    TR: "Sahip hesapları bu şekilde silinemez.", EN: "Owner accounts can't be deleted this way.",
  },
  "E-posta adresinizi doğrulamadan plan yükseltemezsiniz. Hesap sayfanızdan doğrulama e-postasını yeniden gönderebilirsiniz.": {
    TR: "Plan yükseltmek için önce e-posta adresinizi doğrulayın.",
    EN: "Verify your email address before upgrading.",
  },
  "Stripe not configured": { TR: "Ödeme sistemi henüz açık değil.", EN: "Payments aren't available yet." },
  "Payment provider error": { TR: "Ödeme sağlayıcısına ulaşılamadı.", EN: "Couldn't reach the payment provider." },
  "No active subscription found. Please subscribe first.": {
    TR: "Aktif bir aboneliğiniz yok.", EN: "You don't have an active subscription.",
  },
};

const BY_STATUS: Record<number, Record<ErrorLang, string>> = {
  401: { TR: "Oturumunuz sona ermiş. Yeniden giriş yapın.", EN: "Your session has ended. Log in again." },
  422: { TR: "Girdiğiniz bilgilerde hata var, kontrol edip yeniden deneyin.", EN: "Something you entered isn't valid. Check it and try again." },
  429: { TR: "Çok fazla istek gönderildi. Biraz bekleyip yeniden deneyin.", EN: "Too many requests. Wait a moment and try again." },
};

const OFFLINE: Record<ErrorLang, string> = {
  TR: "Sunucuya ulaşılamadı. Bağlantınızı kontrol edin.",
  EN: "Couldn't reach the server. Check your connection.",
};

/** Kullanıcıya gösterilecek metin; bilinmeyen hatada `fallback`. */
export function errorText(err: unknown, lang: ErrorLang, fallback: string): string {
  if (!(err instanceof Error)) return fallback;
  const status = (err as { status?: number }).status;
  if (status === undefined) return err instanceof TypeError ? OFFLINE[lang] : fallback;
  const known = KNOWN[err.message];
  if (known) return known[lang];
  if (status in BY_STATUS) return BY_STATUS[status][lang];
  // Backend'in bir kısmı "Türkçe / English" biçiminde iki dilli yanıt verir.
  const parts = err.message.split(" / ");
  if (parts.length === 2) return parts[lang === "TR" ? 0 : 1];
  return fallback;
}
