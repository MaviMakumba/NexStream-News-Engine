// Backend API istemcisi — tüm fetch çağrıları bu dosyada toplanır.
// Kimlik: web oturumu artık HttpOnly `nxs_session` cookie'sinde taşınır
// (bkz. auth-context.tsx) — JS token değerini hiç görmez, `credentials:
// "include"` ile her istekte tarayıcı otomatik gönderir. Admin endpoint'leri
// ayrıca paylaşımlı X-API-Key'i kabul eder (makine-makine / admin olmayan giriş).

import type {
  AccountUsage, AdminUserList, Article, AskMessage, BillingConfig, CheckoutResponse, ContactMessage, MarketSnapshot,
  NewsPage, RagAnswerResponse, RelatedResponse, SearchResult, Sponsor, StoryClusterResponse, TrendingResponse,
  UsageRow, User, SecurityEvent,
} from "./types";

export const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * Public API v1 tabanı. Backend router'ı `/api/v1/...` prefix'iyle tanımlı. Prod'da
 * BASE zaten "/api" (nginx prefix'i) olduğundan `${BASE}/api/v1` = `/api/api/v1` olurdu:
 * genel `/api/` bloğunun prefix'i silmesi sayesinde TESADÜFEN çalışıyor, nginx'in özel
 * `/api/v1/` bloğu hiç kullanılmıyordu. Dev'de BASE bir host (http://localhost:8000).
 */
export const V1 = BASE.endsWith("/api") ? `${BASE}/v1` : `${BASE}/api/v1`;

/** Admin çağrıları için kimlik: admin kullanıcı oturumu (cookie, otomatik) VEYA paylaşımlı anahtar. */
export interface AdminCreds {
  apiKey?: string | null;
}

function adminHeaders(creds: AdminCreds): HeadersInit {
  return creds.apiKey ? { "X-API-Key": creds.apiKey } : {};
}

/** `req()`'in fırlattığı hata — `status` alanı sayesinde çağıran taraf (örn. 429 rate limit) özel ele alabilir. */
export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
    this.name = "ApiError";
  }
}

/**
 * FastAPI'nin `detail` alanı her zaman string değildir — Pydantic doğrulama
 * hatalarında (422) `[{type, loc, msg, ...}, ...]` dizisi döner. Bunu doğrudan
 * `Error` mesajına vermek `String([{...}])` → "[object Object]" ile sonuçlanır
 * (Array.prototype.toString her elemanı ToString'e çevirip virgülle birleştirir,
 * objenin varsayılan toString'i de "[object Object]"tir). Her iki şekli de
 * okunabilir bir stringe indirger.
 */
function extractErrorMessage(err: unknown, fallback: string): string {
  const detail = (err as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const msgs = detail.map((e) => (typeof e === "string" ? e : (e as { msg?: string })?.msg)).filter(Boolean);
    if (msgs.length) return msgs.join(" ");
  }
  if (detail && typeof detail === "object") {
    const msg = (detail as { msg?: string }).msg;
    if (msg) return msg;
  }
  return fallback;
}

/** Ortak fetch sarmalayıcı: `nxs_session` cookie'sini taşır, hata gövdesindeki `detail`'i Error'a çevirir. */
async function req<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...options,
    credentials: "include",
    headers: { "Content-Type": "application/json", ...options?.headers },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new ApiError(extractErrorMessage(err, `HTTP ${res.status}`), res.status);
  }
  return res.json();
}

// ── Auth ──────────────────────────────────────────────────────────────────────

export async function apiRegister(email: string, password: string, name: string, language: string) {
  return req<{ user: User }>(`${BASE}/auth/register`, {
    method: "POST",
    body: JSON.stringify({ email, password, name, language }),
  });
}

export async function apiLogin(email: string, password: string) {
  return req<{ user: User }>(`${BASE}/auth/login`, {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function apiLogout() {
  await fetch(`${BASE}/auth/logout`, { method: "POST", credentials: "include" });
}

export async function apiForgotPassword(email: string, language: string) {
  return req<{ message: string }>(`${BASE}/auth/forgot-password`, {
    method: "POST",
    body: JSON.stringify({ email, language }),
  });
}

export async function apiResetPassword(token: string, password: string) {
  return req<{ message: string }>(`${BASE}/auth/reset-password`, {
    method: "POST",
    body: JSON.stringify({ token, password }),
  });
}

export async function apiChangePassword(currentPassword: string, newPassword: string) {
  return req<{ message: string }>(`${BASE}/auth/change-password`, {
    method: "POST",
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
}

export async function apiUpdateName(name: string) {
  return req<User>(`${BASE}/auth/me`, { method: "PATCH", body: JSON.stringify({ name }) });
}

export async function apiResendVerification(language: string) {
  return req<{ message: string }>(`${BASE}/auth/resend-verification`, {
    method: "POST",
    body: JSON.stringify({ language }),
  });
}

export async function apiVerifyEmail(token: string) {
  return req<{ message: string }>(`${BASE}/auth/verify-email`, {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

/** Aktif oturumun güncel kullanıcı bilgisi (tier/is_admin tazelemek için) — cookie ile kimliklenir. */
export async function fetchMe(): Promise<User> {
  return req<User>(`${BASE}/auth/me`);
}

/** /contact formu — public, kimlik gerektirmez. Backend mesajı CONTACT_RECIPIENT_EMAIL'e Resend/SMTP ile iletir. */
export async function submitContact(payload: {
  name?: string;
  email: string;
  category: "general" | "takedown";
  message: string;
  language: string;
}) {
  return req<{ success: boolean }>(`${BASE}/contact/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// ── News ──────────────────────────────────────────────────────────────────────

export async function fetchNews(params: {
  limit?: number;
  cursor?: string | null;
  source?: string;
  sentiment?: string;
  topic?: string;
  min_quality?: number;
}): Promise<NewsPage> {
  const p = new URLSearchParams();
  if (params.limit) p.set("limit", String(params.limit));
  if (params.cursor) p.set("cursor", params.cursor);
  if (params.source) p.set("source", params.source);
  if (params.sentiment) p.set("sentiment", params.sentiment);
  if (params.topic) p.set("topic", params.topic);
  if (params.min_quality != null) p.set("min_quality", String(params.min_quality));
  return req<NewsPage>(`${V1}/news?${p}`);
}

export async function searchNews(query: string, n_results = 10): Promise<SearchResult[]> {
  return req<SearchResult[]>(`${V1}/news/search`, {
    method: "POST",
    body: JSON.stringify({ query, n_results }),
  });
}

/** Landing sayfası demosu için — tamamen public, kota/oturum gerektirmeyen `/news/search`. */
export async function searchNewsPublic(query: string, n_results = 5): Promise<SearchResult[]> {
  return req<SearchResult[]>(`${BASE}/news/search`, {
    method: "POST",
    body: JSON.stringify({ query, n_results }),
  });
}

export async function fetchTrending(hours = 6, limit = 10): Promise<TrendingResponse> {
  return req<TrendingResponse>(`${V1}/news/trending?hours=${hours}&limit=${limit}`);
}

export async function fetchRelated(id: number): Promise<RelatedResponse> {
  return req<RelatedResponse>(`${V1}/news/${id}/related`);
}

/** "Bu haberi kim nasıl anlatıyor" — aynı olayı kapsayan diğer kaynaklar (v2.2, herkese açık). */
export async function fetchStoryCluster(id: number): Promise<StoryClusterResponse> {
  return req<StoryClusterResponse>(`${V1}/news/${id}/sources`);
}

// v2.6 — RAG soru-cevap (roadmap #13). article_id null ise genel mod.
// `language` opsiyonel — arayüzün kesin bildiği dil, backend'in kanıt-yok
// şablonu için kullandığı karakter-sezgisi yerine geçer (27 Ağu 2026 bug'ı:
// aksansız Türkçe soruda TR sitede İngilizce cevap geliyordu).
export async function askQuestion(body: {
  question: string;
  article_id?: number | null;
  history: AskMessage[];
  language?: "TR" | "EN";
}): Promise<RagAnswerResponse> {
  return req<RagAnswerResponse>(`${V1}/news/ask`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function fetchSources(): Promise<string[]> {
  return req<string[]>(`${V1}/news/sources`);
}

/** Ham veri export (v1.16, Enterprise) — dosyayı indirir, tarayıcı hata sayfası yerine ApiError fırlatır. */
export async function downloadExport(format: "csv" | "json"): Promise<void> {
  const res = await fetch(`${V1}/news/export?format=${format}`, { credentials: "include" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new ApiError(extractErrorMessage(err, `HTTP ${res.status}`), res.status);
  }
  const disposition = res.headers.get("content-disposition") || "";
  const match = disposition.match(/filename="([^"]+)"/);
  const filename = match ? match[1] : `nexstream_export.${format}`;
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// ── Account (v1.11 self-service) ──────────────────────────────────────────────

export async function fetchMyUsage(days = 7): Promise<AccountUsage> {
  return req<AccountUsage>(`${BASE}/account/usage?days=${days}`);
}

export async function generateApiKey(): Promise<{ api_key: string }> {
  return req<{ api_key: string }>(`${BASE}/account/api-key`, { method: "POST" });
}

export async function revokeApiKey(): Promise<void> {
  await req(`${BASE}/account/api-key`, { method: "DELETE" });
}

export async function fetchApiKey(): Promise<{ api_key: string | null; has_api_key: boolean }> {
  return req(`${BASE}/account/api-key`);
}

/** Hesabı kalıcı olarak siler — geri alınamaz (v2.1.2). */
export async function deleteAccount(password: string): Promise<void> {
  await req(`${BASE}/account`, {
    method: "DELETE",
    body: JSON.stringify({ password }),
  });
}

// ── Kaydedilenler / bookmarks (v2.2) ────────────────────────────────────────

export async function fetchSavedArticles(): Promise<Article[]> {
  return req<Article[]>(`${BASE}/account/saved`);
}

export async function saveArticleApi(articleId: number): Promise<void> {
  await req(`${BASE}/account/saved/${articleId}`, { method: "POST" });
}

export async function unsaveArticleApi(articleId: number): Promise<void> {
  await req(`${BASE}/account/saved/${articleId}`, { method: "DELETE" });
}

// ── Web push bildirimleri (v2.5) ────────────────────────────────────────────

export async function subscribeToPushApi(endpoint: string, p256dh: string, auth: string): Promise<void> {
  await req(`${BASE}/account/push-subscription`, {
    method: "POST",
    body: JSON.stringify({ endpoint, keys: { p256dh, auth } }),
  });
}

export async function unsubscribeFromPushApi(endpoint: string): Promise<void> {
  await req(`${BASE}/account/push-subscription`, {
    method: "DELETE",
    body: JSON.stringify({ endpoint }),
  });
}

// ── Bülten aboneliği ─────────────────────────────────────────────────────────
// /subscriptions/{email} GET/PATCH paylaşımlı X-API-Key ister (admin uçları),
// bu yüzden okuma /account/newsletter üzerinden (kendi oturumunla) yapılıyor;
// kaydetme hâlâ mevcut PUBLIC POST /subscriptions/ (zaten upsert, e-posta
// gövdede geliyor, admin anahtarı istemiyor).

export interface NewsletterPrefs {
  subscribed: boolean;
  frequency?: "daily" | "instant" | "never";
  keywords?: string[];
  preferred_sources?: string[];
  preferred_topics?: string[];
  language?: string;
}

export async function fetchMyNewsletter(): Promise<NewsletterPrefs> {
  return req(`${BASE}/account/newsletter`);
}

export async function saveNewsletter(email: string, prefs: {
  frequency: "daily" | "instant" | "never";
  keywords: string[];
  preferred_sources: string[];
  preferred_topics: string[];
  language: string;
}): Promise<void> {
  await req(`${BASE}/subscriptions/`, { method: "POST", body: JSON.stringify({ email, ...prefs }) });
}

export async function unsubscribeNewsletter(email: string): Promise<void> {
  await req(`${BASE}/subscriptions/${encodeURIComponent(email)}`, { method: "DELETE" });
}

// ── Admin ─────────────────────────────────────────────────────────────────────

export async function fetchUsage(creds: AdminCreds, userId?: number, days = 30): Promise<UsageRow[]> {
  const p = new URLSearchParams({ days: String(days) });
  if (userId) p.set("user_id", String(userId));
  return req<UsageRow[]>(`${BASE}/admin/usage?${p}`, { headers: adminHeaders(creds) });
}

/** Müşteri/kullanıcı listesi — tier, aktiflik, `is_paying` (gerçek Stripe müşterisi mi, dev-mode mi). */
export async function fetchUsers(creds: AdminCreds, limit = 50, offset = 0, tier?: string): Promise<AdminUserList> {
  const p = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (tier) p.set("tier", tier);
  return req<AdminUserList>(`${BASE}/admin/users?${p}`, { headers: adminHeaders(creds) });
}

/** Başka bir kullanıcının rolünü değiştirir — sadece admin (moderator yeterli değil). */
export async function updateUserRole(creds: AdminCreds, userId: number, role: string): Promise<{ id: number; role: string }> {
  return req(`${BASE}/admin/users/${userId}/role`, {
    method: "PATCH",
    headers: adminHeaders(creds),
    body: JSON.stringify({ role }),
  });
}

/** Kullanıcıyı banlar (is_active=false, tüm oturumları düşer) veya yeniden aktifleştirir (v2.2). */
export async function updateUserActive(creds: AdminCreds, userId: number, isActive: boolean): Promise<{ id: number; is_active: boolean }> {
  return req(`${BASE}/admin/users/${userId}/active`, {
    method: "PATCH",
    headers: adminHeaders(creds),
    body: JSON.stringify({ is_active: isActive }),
  });
}

/** Bir kullanıcının tier'ını manuel değiştirir (ödeme olmadan) — sadece owner. */
export async function updateUserTier(creds: AdminCreds, userId: number, tier: string): Promise<{ id: number; tier: string }> {
  return req(`${BASE}/admin/users/${userId}/tier`, {
    method: "PATCH",
    headers: adminHeaders(creds),
    body: JSON.stringify({ tier }),
  });
}

export async function fetchSponsors(creds: AdminCreds): Promise<Sponsor[]> {
  return req<Sponsor[]>(`${BASE}/admin/sponsors`, { headers: adminHeaders(creds) });
}

export async function createSponsor(creds: AdminCreds, data: {
  name: string; url: string; message: string; active_from: string; active_until: string;
}): Promise<Sponsor> {
  return req<Sponsor>(`${BASE}/admin/sponsors`, {
    method: "POST",
    headers: adminHeaders(creds),
    body: JSON.stringify(data),
  });
}

export async function deactivateSponsor(creds: AdminCreds, id: number): Promise<void> {
  await req(`${BASE}/admin/sponsors/${id}`, { method: "DELETE", headers: adminHeaders(creds) });
}

/** Süresi geçmemiş pasif bir sponsoru yeniden aktifleştirir (diğer aktifler otomatik pasife alınır). */
export async function activateSponsor(creds: AdminCreds, id: number): Promise<Sponsor> {
  return req<Sponsor>(`${BASE}/admin/sponsors/${id}/activate`, { method: "POST", headers: adminHeaders(creds) });
}

/** Sponsoru kalıcı olarak siler — geri alınamaz. */
export async function deleteSponsorPermanently(creds: AdminCreds, id: number): Promise<void> {
  await req(`${BASE}/admin/sponsors/${id}/permanent`, { method: "DELETE", headers: adminHeaders(creds) });
}

// v2.10 — /contact formundan gelen mesajlar (roadmap #26).
export async function fetchContactMessages(creds: AdminCreds): Promise<ContactMessage[]> {
  return req<ContactMessage[]>(`${BASE}/admin/contact-messages`, { headers: adminHeaders(creds) });
}

export async function markContactMessageRead(creds: AdminCreds, id: number): Promise<ContactMessage> {
  return req<ContactMessage>(`${BASE}/admin/contact-messages/${id}/read`, {
    method: "PATCH",
    headers: adminHeaders(creds),
  });
}

// Güvenlik günlüğü (13 Eyl 2026) — moderator+ oturumu veya X-API-Key.
export interface SecurityEventFilters {
  email?: string;
  ip?: string;
  event_type?: string;
  hours?: number;
  limit?: number;
}

export async function fetchSecurityEvents(creds: AdminCreds, filters: SecurityEventFilters = {}): Promise<SecurityEvent[]> {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(filters)) {
    if (v !== undefined && v !== "") params.set(k, String(v));
  }
  const qs = params.toString();
  return req<SecurityEvent[]>(`${BASE}/admin/security-events${qs ? `?${qs}` : ""}`, { headers: adminHeaders(creds) });
}

// ── Billing ───────────────────────────────────────────────────────────────────

export async function fetchBillingConfig(): Promise<BillingConfig> {
  return req<BillingConfig>(`${BASE}/billing/config`);
}

export async function createCheckout(tier: string, successUrl: string, cancelUrl: string): Promise<CheckoutResponse> {
  return req<CheckoutResponse>(`${BASE}/billing/checkout`, {
    method: "POST",
    body: JSON.stringify({ tier, success_url: successUrl, cancel_url: cancelUrl }),
  });
}

export async function getBillingPortal() {
  return req<{ url: string }>(`${BASE}/billing/portal`);
}

/** Dev modda aboneliği iptal simülasyonu — tier'ı Free'ye çeker. */
export async function devDowngrade(): Promise<{ tier: string }> {
  return req<{ tier: string }>(`${BASE}/billing/dev/downgrade`, { method: "POST" });
}

// ── Piyasa ticker'ı (v2.3) ───────────────────────────────────────────────────
// Best-effort widget — asla ApiError fırlatmaz, başarısızlıkta null döner ki
// component sessizce render'dan çekilsin (sayfanın geri kalanını etkilemesin).

export async function fetchMarketSnapshot(): Promise<MarketSnapshot | null> {
  try {
    const res = await fetch(`${BASE}/market/ticker`, { credentials: "include" });
    if (res.status === 204 || !res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}
