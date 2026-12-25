// Davranış REGRESYON testleri (24 Ara 2026 tam taramasında bulunan hatalar).
import { test, expect, type Page, type Route } from "@playwright/test";
import { mockApi, USER } from "./mock-api";

const json = (route: Route, status: number, body: unknown) =>
  route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

async function asUser(page: Page, cached = true) {
  await mockApi(page, true);
  if (cached) await page.addInitScript((u) => { if (!sessionStorage.getItem("seeded")) { sessionStorage.setItem("seeded", "1"); localStorage.setItem("nxt_user", u); } }, JSON.stringify(USER));
}
const article = (id: number, title: string) => ({
  id, title, source: "TRT Haber", url: `https://e.com/${id}`, content: "", summary: "", created_at: new Date().toISOString(),
});

test("geçici sunucu hatası oturumu kapatmaz, 401 kapatır", async ({ page }) => {
  await asUser(page);
  let status = 502;
  await page.route("**/auth/me", (r) => json(r, status, { detail: "x" }));
  await page.goto("/account");
  await page.waitForTimeout(800);
  expect(new URL(page.url()).pathname).toBe("/account");
  status = 401;
  await page.reload();
  await page.waitForURL("**/auth/login?next=%2Faccount");
});

test("önbellek boşken geçerli çerezi olan kullanıcı girişe atılmaz", async ({ page }) => {
  await asUser(page, false);
  await page.goto("/account");
  await page.waitForTimeout(800);
  expect(new URL(page.url()).pathname).toBe("/account");
});

test("next parametresi dış siteye yönlendirmez", async ({ page }) => {
  await asUser(page);
  for (const evil of ["https://evil.com", "//evil.com", "/\\evil.com", "javascript:alert(1)"]) {
    await page.goto(`/auth/login?next=${encodeURIComponent(evil)}`);
    await page.waitForURL("**/dashboard");
    expect(new URL(page.url()).hostname).toBe("localhost");
  }
});

test("çıkış ana sayfaya götürür ve arama geçmişini siler", async ({ page }) => {
  await asUser(page);
  await page.addInitScript(() => localStorage.setItem("nxt_search_history", '["gizli"]'));
  await page.goto("/account");
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.locator("nav button", { hasText: "Uzun" }).first().click();
  await page.getByRole("button", { name: /çıkış/i }).first().click();
  await page.waitForURL((u) => u.pathname === "/");
  expect(await page.evaluate(() => localStorage.getItem("nxt_search_history"))).toBeNull();
});

test("geç gelen eski filtre cevabı yeni listeyi ezmez", async ({ page }) => {
  await asUser(page);
  await page.route(/\/api\/v1\/news\?/, async (r) => {
    const s = new URL(r.request().url()).searchParams.get("sentiment");
    if (s === "Positive") await new Promise((d) => setTimeout(d, 900));
    await json(r, 200, { items: [article(1, `liste-${s}`)], next_cursor: null, count: 1 });
  });
  await page.goto("/dashboard");
  await page.getByText("liste-null").waitFor();
  const sel = page.locator("select").first();
  await sel.selectOption("Positive");
  await sel.selectOption("Negative");
  await page.getByText("liste-Negative").waitFor();
  await page.waitForTimeout(1200);
  await expect(page.getByText("liste-Positive")).toHaveCount(0);
});

test("haberler yüklenemezse mesaj + yeniden dene, boşsa açıklama", async ({ page }) => {
  await asUser(page);
  let mode = 500;
  await page.route(/\/api\/v1\/news\?/, (r) => json(r, mode, mode === 200 ? { items: [], next_cursor: null, count: 0 } : { detail: "Internal Server Error" }));
  await page.goto("/dashboard");
  await page.getByText("Haberler yüklenemedi.").waitFor();
  mode = 200;
  await page.getByRole("button", { name: "Yeniden dene" }).click();
  await page.getByText("Bu filtrelere uyan haber yok.").waitFor();
});

test("yer imine çift tıklama tek istek gönderir", async ({ page }) => {
  await asUser(page);
  const calls: string[] = [];
  await page.route(/\/account\/saved\/\d+/, async (r) => { calls.push(r.request().method()); await new Promise((d) => setTimeout(d, 300)); await json(r, 200, {}); });
  await page.route(/\/account\/saved$/, (r) => json(r, 200, []));
  await page.goto("/dashboard");
  const save = page.locator("article").first().getByRole("button", { name: /kaydet/i }).first();
  await save.dblclick();
  await page.waitForTimeout(700);
  expect(calls).toHaveLength(1);
});

test("uzun sohbette en çok 20 geçmiş mesaj gönderilir", async ({ page }) => {
  test.slow();
  await asUser(page);
  let last = 0;
  await page.route("**/news/ask", (r) => { last = r.request().postDataJSON().history.length; return json(r, 200, { answer: "tamam", coverage: "full", corroboration_level: "none", sources: [], suggest_alert: false }); });
  await page.goto("/dashboard/ask");
  const box = page.locator(".chat-form input");
  for (let i = 1; i <= 12; i++) {
    await box.fill(`soru ${i}`);
    await page.keyboard.press("Enter");
    await expect(page.getByText("tamam", { exact: true })).toHaveCount(i);
  }
  expect(last).toBe(20);
});

test("'Genel sohbete dön' haber sohbetinden çıkarır", async ({ page }) => {
  await asUser(page);
  await page.goto("/dashboard/ask?articleId=5");
  await page.getByText("Genel sohbete dön").click();
  await expect(page.getByText("Genel sohbete dön")).toHaveCount(0);
});

test("#demo sonrası Geri/İleri çalışır", async ({ page }) => {
  await mockApi(page, false);
  await page.goto("/");
  await page.locator('a[href="#demo"]').click();
  await page.waitForURL("**/#demo");
  await page.locator('a[href="/contact"]').first().click();
  await page.waitForURL("**/contact");
  await page.goBack();
  await page.waitForURL("**/#demo");
  await expect(page.locator("#demo")).toBeVisible();
  await page.goBack();
  await expect(page.locator("#demo")).toHaveCount(1);
  expect(new URL(page.url()).hash).toBe("");
});

test("olmayan sayfa kendi dilinde 404 gösterir", async ({ page }) => {
  await mockApi(page, false);
  const res = await page.goto("/boyle-bir-sayfa-yok");
  expect(res?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Sayfa bulunamadı" })).toBeVisible();
});

test("dil: html lang güncellenir, hata Türkçe, ayar yenilemeden sonra kalır", async ({ page }) => {
  await mockApi(page, false);
  await page.route("**/auth/login", (r) => r.request().method() === "POST" ? json(r, 401, { detail: "Invalid email or password" }) : r.continue());
  await page.goto("/auth/login");
  await page.locator('input[type="email"]').fill("a@b.com");
  await page.locator('input[type="password"]').fill("yanlis123");
  await page.keyboard.press("Enter");
  await page.getByText("E-posta veya parola hatalı.").waitFor();
  await page.evaluate(() => { localStorage.setItem("nxt_lang", "EN"); localStorage.setItem("nxt_theme", "night"); localStorage.setItem("nxt_perf", "low"); });
  await page.reload();
  await page.waitForFunction(() => document.documentElement.lang === "en");
  expect(await page.evaluate(() => ({ ...document.documentElement.dataset }))).toMatchObject({ theme: "night", perf: "low" });
});

test("arama adres çubuğunda kalır, boş sonuç doğru cümle", async ({ page }) => {
  await asUser(page);
  await page.route(/\/news\/search/, (r) => json(r, 200, []));
  await page.goto("/dashboard/search");
  await page.locator("form input").fill("ankara & izmir");
  await page.keyboard.press("Enter");
  await page.getByText("“ankara & izmir” için sonuç bulunamadı").waitFor();
  await page.reload();
  await page.getByText("“ankara & izmir” için sonuç bulunamadı").waitFor();
});

test("şifre değiştirme: uyuşmayan tekrar istek atmaz, yanlış mevcut şifre oturumu kapatmaz", async ({ page }) => {
  await asUser(page);
  const sent: unknown[] = [];
  let status = 401;
  await page.route("**/auth/change-password", (r) => {
    sent.push(r.request().postDataJSON());
    return json(r, status, status === 401 ? { detail: "Parola yanlış." } : { message: "ok" });
  });
  await page.goto("/account");
  const [current, next, confirm] = ["#password-current", "#password-new", "#password-confirm"].map((s) => page.locator(s));
  const submit = page.getByRole("button", { name: "Şifreyi Güncelle" });
  await current.fill("eski-sifre"); await next.fill("yeni-sifre-1"); await confirm.fill("yeni-sifre-2");
  await submit.click();
  await expect(page.getByText("Şifreler eşleşmiyor.")).toBeVisible();
  expect(sent).toHaveLength(0);

  await confirm.fill("yeni-sifre-1");
  await submit.click();
  await expect(page.getByText("Parola yanlış.")).toBeVisible();
  expect(new URL(page.url()).pathname).toBe("/account");

  status = 200;
  await submit.click();
  await expect(page.getByText("Şifren güncellendi.")).toBeVisible();
  await expect(current).toHaveValue("");
  expect(sent.at(-1)).toEqual({ current_password: "eski-sifre", new_password: "yeni-sifre-1" });
});

test("isim değiştirme kaydedilir ve sayfada görünür", async ({ page }) => {
  await asUser(page);
  let name = USER.name;
  await page.route("**/auth/me", (r) => {
    if (r.request().method() === "PATCH") name = r.request().postDataJSON().name;
    return json(r, 200, { ...USER, name });
  });
  await page.goto("/account");
  const save = page.getByRole("button", { name: "İsmi Kaydet" });
  await expect(save).toBeDisabled();
  await page.locator("#profile-name").fill("  Ayşe Yılmaz ");
  await save.click();
  await expect(page.getByText("İsmin güncellendi.")).toBeVisible();
  await expect(page.getByText("Ayşe Yılmaz", { exact: true }).first()).toBeVisible();
});
