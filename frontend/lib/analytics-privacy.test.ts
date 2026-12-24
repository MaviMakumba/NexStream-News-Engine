import test from "node:test";
import assert from "node:assert/strict";
import { stripUrlSecrets } from "./analytics-privacy.ts";

test("URL'lerdeki token her derinlikte silinir", () => {
  const out = stripUrlSecrets({
    $current_url: "https://a.com/auth/reset-password?token=GIZLI",
    $set_once: { $initial_current_url: "https://a.com/x#t=GIZLI" },
    $elements: [{ attr__href: "/auth/verify-email?token=GIZLI", nth: 1 }],
    name: "neden? diye",
  });
  assert.equal(JSON.stringify(out).includes("GIZLI"), false);
  assert.equal(out.$current_url, "https://a.com/auth/reset-password");
  assert.equal(out.name, "neden? diye");
});
