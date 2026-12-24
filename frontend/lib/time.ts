const UNITS = { TR: { m: "dk", h: "sa", d: "g" }, EN: { m: "m", h: "h", d: "d" } } as const;

/** "5dk" / "3h" gibi kısa yaş. Saat farkıyla gelecekte görünen tarih 0 sayılır. */
export function relTime(iso: string, lang: "TR" | "EN"): string {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  const u = UNITS[lang];
  if (s < 3600) return `${Math.round(s / 60)}${u.m}`;
  if (s < 86400) return `${Math.round(s / 3600)}${u.h}`;
  return `${Math.round(s / 86400)}${u.d}`;
}
