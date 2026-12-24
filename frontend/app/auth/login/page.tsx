"use client";

import { errorText } from "@/lib/errors";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiLogin } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useSettings } from "@/lib/settings-context";
import { UI } from "@/lib/i18n";

/** `?next=` yalnız site içi bir yol olabilir (açık yönlendirme olmasın). */
function nextPath(): string {
  const next = new URLSearchParams(window.location.search).get("next") ?? "";
  try {
    const url = new URL(next, window.location.origin);
    if (next.startsWith("/") && url.origin === window.location.origin) return url.pathname + url.search + url.hash;
  } catch {}
  return "/dashboard";
}

export default function LoginPage() {
  const router = useRouter();
  const { user: current, isLoading, login } = useAuth();
  const { lang } = useSettings();
  const t = UI[lang];
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  // Giriş yapmış kullanıcı (ve az önce giriş yapan) hedef sayfaya gider.
  useEffect(() => {
    if (!isLoading && current) router.replace(nextPath());
  }, [isLoading, current, router]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(""); setLoading(true);
    try {
      const { user } = await apiLogin(email, password);
      login(user);
    } catch (err: unknown) {
      setError(errorText(err, lang, t.loginFailed));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{
      minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center",
      padding: 20, position: "relative",
    }}>
      <div className="grid-bg" style={{
        position: "fixed", inset: 0, zIndex: 0, pointerEvents: "none",
        maskImage: "radial-gradient(ellipse 60% 60% at 50% 50%, black, transparent)",
      }} />
      <div style={{ position: "fixed", top: "30%", left: "40%", width: 400, height: 400, zIndex: 0,
                    background: "radial-gradient(circle, var(--glow), transparent 70%)", pointerEvents: "none" }} />

      <div style={{ position: "relative", zIndex: 1, width: "100%", maxWidth: 400 }}>
        <div style={{ textAlign: "center", marginBottom: 32 }}>
          <Link href="/" style={{ textDecoration: "none", display: "inline-block", marginBottom: 20 }}>
            <span style={{ fontSize: "1.5rem", fontWeight: 900 }}>
              <span style={{ color: "var(--text)" }}>Nex</span>
              <span className="gradient-text">Stream</span>
            </span>
          </Link>
          <h1 style={{ fontSize: "1.5rem", fontWeight: 800, color: "var(--text)", marginBottom: 6 }}>
            {t.loginTitle}
          </h1>
          <p style={{ fontSize: "0.875rem", color: "var(--text3)" }}>{t.loginSub}</p>
        </div>

        <div className="card" style={{ padding: 28 }}>
          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <div>
              <label className="label" htmlFor="login-1">{t.emailLabel}</label>
              <input id="login-1" type="email" value={email} onChange={(e) => setEmail(e.target.value)}
                     className="input" placeholder="siz@ornek.com" required autoComplete="email" />
            </div>
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 6 }}>
                <label className="label" style={{ marginBottom: 0 }}>{t.passwordLabel}</label>
                <Link href="/auth/forgot-password" className="tap"
                      style={{ fontSize: "0.78rem", color: "var(--text3)", textDecoration: "none" }}>
                  {t.forgotPasswordLink}
                </Link>
              </div>
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                     className="input" placeholder="••••••••" required autoComplete="current-password" />
            </div>
            {error && (
              <div style={{ background: "var(--neg-bg)", border: "1px solid var(--neg)", borderRadius: 10,
                            padding: "10px 14px", fontSize: "0.84rem", color: "var(--neg)" }}>
                ⚠ {error}
              </div>
            )}
            <button type="submit" disabled={loading} className="btn-primary" style={{ justifyContent: "center", padding: "11px" }}>
              {loading ? t.loading2 : t.loginBtn}
            </button>
          </form>
        </div>

        <p style={{ textAlign: "center", fontSize: "0.84rem", color: "var(--text3)", marginTop: 20 }}>
          {t.noAccount}{" "}
          <Link href="/auth/register"
                style={{ color: "var(--accent)", textDecoration: "none", fontWeight: 600 }}>
            {t.signUp}
          </Link>
        </p>
      </div>
    </div>
  );
}
