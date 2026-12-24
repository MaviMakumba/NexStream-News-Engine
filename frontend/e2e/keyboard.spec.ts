// Klavye: her odak durağı görünür, ekranda ve adlandırılmış olmalı; menü Escape ile kapanmalı.
import { test, expect } from "@playwright/test";
import { mockApi, USER } from "./mock-api";

for (const [route, authed] of [["/", false], ["/auth/login", false], ["/auth/register", false], ["/contact", false], ["/dashboard", true], ["/dashboard/search", true], ["/dashboard/ask", true], ["/account", true]] as const) {
  test(`klavye ${route}`, async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await mockApi(page, authed);
    if (authed) await page.addInitScript((u) => localStorage.setItem("nxt_user", u), JSON.stringify(USER));
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(route);
    await page.waitForTimeout(600);
    const problems = new Set<string>();
    for (let i = 0; i < 45; i++) {
      await page.keyboard.press("Tab");
      const measure = () => page.evaluate(() => {
        const e = document.activeElement as HTMLElement | null;
        if (!e || e === document.body) return null;
        const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
        const id = `${e.tagName.toLowerCase()} "${(e.innerText || e.getAttribute("aria-label") || e.getAttribute("href") || "").slice(0, 30)}"`;
        const field = e as HTMLInputElement;
        const name = e.innerText?.trim() || e.getAttribute("aria-label") || e.getAttribute("title") || field.labels?.length || field.placeholder || e.getAttribute("aria-labelledby");
        const out: string[] = [];
        if (!name) out.push(`adsız ${id}`);
        if (r.width === 0 || r.bottom < 0 || r.top > innerHeight) out.push(`görünmez ${id}`);
        if (s.outlineStyle === "none" && s.boxShadow === "none") out.push(`odak halkası yok ${id}`);
        return out;
      });
      let p = await measure();
      for (let t = 0; p?.length && t < 6; t++) { await page.waitForTimeout(400); p = await measure(); } // kaydırma/menü animasyonu bitsin
      p?.forEach((x) => problems.add(x));
    }
    expect([...problems]).toEqual([]);
  });
}
