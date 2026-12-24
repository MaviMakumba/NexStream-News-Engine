import { test } from "node:test";
import assert from "node:assert/strict";
import { safePath } from "./safe-path.ts";

const O = "https://nexstreamnews.com";

test("site içi yol korunur", () => {
  assert.equal(safePath("/account?tab=1#plan", O, "/d"), "/account?tab=1#plan");
});

test("dışarı çıkan değerler reddedilir", () => {
  for (const bad of [null, "", "account", "//evil.com", "/.//evil.com", "/x/..//evil.com", "/\\\\evil.com", "/.\\/evil.com", "https://evil.com", "javascript:alert(1)"])
    assert.equal(safePath(bad, O, "/d"), "/d", String(bad));
});
