// Parola sıfırlama/doğrulama linkleri URL'de tek kullanımlık token taşır; analitiğe
// giden HER URL'den sorgu ve # kısmı atılır.
export function stripUrlSecrets<T>(value: T): T {
  if (typeof value === "string") return (/^(https?:\/\/|\/)/.test(value) ? value.replace(/[?#][\s\S]*$/, "") : value) as T;
  if (Array.isArray(value)) return value.map(stripUrlSecrets) as T;
  if (value && Object.getPrototypeOf(value) === Object.prototype) {
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, stripUrlSecrets(v)])) as T;
  }
  return value;
}
