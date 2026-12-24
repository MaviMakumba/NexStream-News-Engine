// 10 tema x telefon/tablet/masaüstü: yatay taşma, konsol hatası, metin kontrastı (WCAG AA).
import { test, expect } from "@playwright/test";
import { mockApi, USER } from "./mock-api";

const THEMES = ["matrix", "godfather", "cyberpunk", "dune", "starwars", "spiderman", "batman", "wolfenstein", "day", "night"];
const SIZES = [[320, 640], [390, 844], [768, 1024], [1024, 768], [1440, 900]] as const;
const ROUTES = [["/", false], ["/auth/login", false], ["/dashboard", true], ["/dashboard/search?q=x", true], ["/dashboard/ask", true], ["/account", true]] as const;
const SHOTS = process.env.THEME_SHOTS;

/** Düz zemin üzerindeki metinlerin en düşük kontrastlıları (resim/gradyan zeminler atlanır). */
function lowContrast() {
  type C = [number, number, number, number];
  const cv = document.createElement("canvas"); cv.width = cv.height = 1;
  const cx = cv.getContext("2d", { willReadFrequently: true })!;
  const parse = (s: string): C => { cx.clearRect(0, 0, 1, 1); cx.fillStyle = s; cx.fillRect(0, 0, 1, 1); const d = cx.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (a: C, b: C): C => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])).concat(1) as C;
  const lum = (c: C) => { const f = (v: number) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const root = parse(getComputedStyle(document.documentElement).getPropertyValue("--bg").trim() || "#fff");
  const out = new Map<string, string>();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const el = walker.currentNode.parentElement!; const text = walker.currentNode.textContent!.trim();
    if (text.length < 2 || !el.checkVisibility({ opacityProperty: true, visibilityProperty: true }) || el.closest("[disabled],[aria-hidden=true],script,style,option")) continue;
    const layers: C[] = []; let skip = false; let opacity = 1;
    for (let n: Element | null = el; n; n = n.parentElement) {
      const s = getComputedStyle(n); opacity *= Number(s.opacity);
      if (s.backgroundImage !== "none" || s.webkitTextFillColor === "rgba(0, 0, 0, 0)") { skip = true; break; }
      const c = parse(s.backgroundColor); if (c[3] > 0) layers.push(c); if (c[3] === 1) break;
    }
    if (skip || opacity < 0.95) continue;
    const bg = layers.reverse().reduce((acc, l) => over(l, acc), root);
    const cs = getComputedStyle(el); const fg = over(parse(cs.color), bg);
    const [a, b] = [lum(fg), lum(bg)]; const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    const px = parseFloat(cs.fontSize); const big = px >= 24 || (px >= 18.66 && Number(cs.fontWeight) >= 700);
    if (ratio < (big ? 3 : 4.5)) { const k = `${ratio.toFixed(2)} ${cs.color} / ${bg.slice(0, 3).map(Math.round)}`; if (!out.has(k)) out.set(k, text.slice(0, 40)); }
  }
  return [...out].map(([k, t]) => `${k} "${t}"`);
}

for (const theme of THEMES) {
  test(`${theme}: taşma, konsol, kontrast`, async ({ browser }) => {
    test.setTimeout(150_000);
    const problems = new Set<string>();
    for (const authed of [false, true]) {
      const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce" });
      const page = await ctx.newPage();
      page.on("pageerror", (e) => problems.add(`pageerror ${e.message.slice(0, 120)}`));
      page.on("console", (m) => { if (m.type() === "error" && !/Failed to load|WebSocket|ERR_/.test(m.text())) problems.add(`console ${m.text().slice(0, 160)}`); });
      await mockApi(page, authed);
      await page.addInitScript(([t, u]) => { localStorage.setItem("nxt_theme", t); if (u) localStorage.setItem("nxt_user", u); }, [theme, authed ? JSON.stringify(USER) : ""] as const);
      for (const [route, needs] of ROUTES) {
        if (needs !== authed) continue;
        await page.goto(route); await page.waitForTimeout(400);
        for (const [w, h] of SIZES) {
          await page.setViewportSize({ width: w, height: h }); await page.waitForTimeout(60);
          const wide = await page.evaluate(() => document.body.scrollWidth - document.documentElement.clientWidth);
          if (wide > 1) problems.add(`taşma ${route} ${w}px +${wide}`);
          if (SHOTS && (w === 390 || w === 1440)) await page.screenshot({ path: `${SHOTS}/${theme}-${route.replace(/\W+/g, "_")}-${w}.png` });
        }
        for (const c of await page.evaluate(lowContrast)) problems.add(`kontrast ${route} ${c}`);
      }
      await ctx.close();
    }
    expect([...problems]).toEqual([]);
  });
}
