/** Yalnız site içi yol döner; "//evil.com" ya da "/.//evil.com" gibi dışarı çıkan değerlerde `fallback`. */
export function safePath(next: string | null, origin: string, fallback: string): string {
  if (!next?.startsWith("/")) return fallback;
  try {
    const url = new URL(next, origin);
    const path = url.pathname + url.search + url.hash;
    // Döndürülen metnin kendisi yeniden çözülür: normalleşme "//host" üretebilir.
    if (url.origin === origin && new URL(path, origin).origin === origin) return path;
  } catch {}
  return fallback;
}
