import test from "node:test";
import assert from "node:assert/strict";
import { errorText } from "./errors.ts";

const api = (message: string, status: number) => Object.assign(new Error(message), { status });

test("bilinen backend hatası dile çevrilir", () => {
  assert.equal(errorText(api("Invalid email or password", 401), "TR", "x"), "E-posta veya parola hatalı.");
  assert.equal(errorText(api("Parola yanlış.", 401), "EN", "x"), "Wrong password.");
});

test("iki dilli mesajın yalnız ilgili yarısı gösterilir", () => {
  assert.equal(errorText(api("Merhaba. / Hello.", 403), "TR", "x"), "Merhaba.");
  assert.equal(errorText(api("Merhaba. / Hello.", 403), "EN", "x"), "Hello.");
});

test("ham İngilizce/boş mesaj kullanıcıya sızmaz", () => {
  assert.equal(errorText(api("", 502), "TR", "yedek"), "yedek");
  assert.equal(errorText(api("value is not a valid email address: ...", 422), "TR", "yedek").startsWith("Girdiğiniz"), true);
  assert.equal(errorText(new TypeError("Failed to fetch"), "TR", "yedek").startsWith("Sunucuya"), true);
  assert.equal(errorText("?", "TR", "yedek"), "yedek");
});
