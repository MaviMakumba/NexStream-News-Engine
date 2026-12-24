"use client";

import Link from "next/link";
import { useSettings } from "@/lib/settings-context";
import { UI } from "@/lib/i18n";

export default function NotFound() {
  const t = UI[useSettings().lang];
  return (
    <main style={{ minHeight: "100dvh", display: "grid", placeContent: "center", justifyItems: "center", gap: 12, padding: 20, textAlign: "center" }}>
      <h1 style={{ fontSize: "1.8rem", fontWeight: 800, color: "var(--text)" }}>{t.notFoundTitle}</h1>
      <p style={{ color: "var(--text2)" }}>{t.notFoundDesc}</p>
      <Link href="/" className="btn-primary">{t.notFoundHome}</Link>
    </main>
  );
}
