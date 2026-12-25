"use client";

import { useState } from "react";
import { apiChangePassword, apiUpdateName } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { errorText } from "@/lib/errors";
import { UI } from "@/lib/i18n";
import { useSettings } from "@/lib/settings-context";

const MIN_PASSWORD_CHARS = 8;    // backend sınırları
const MAX_PASSWORD_CHARS = 128;
const MAX_NAME_CHARS = 255;

type Status = { kind: "ok" | "error"; text: string } | null;

function StatusLine({ status }: { status: Status }) {
  if (!status) return null;
  const ok = status.kind === "ok";
  return (
    <p role={ok ? "status" : "alert"} style={{ fontSize: "0.8rem", color: ok ? "var(--pos)" : "var(--neg)" }}>
      {ok ? "✓" : "⚠"} {status.text}
    </p>
  );
}

const formStyle = { display: "flex", flexDirection: "column", gap: 12, maxWidth: 360 } as const;
const buttonStyle = { alignSelf: "flex-start", fontSize: "0.82rem" } as const;

function NameForm() {
  const { user, refreshUser } = useAuth();
  const { lang } = useSettings();
  const t = UI[lang];
  const [name, setName] = useState(user?.name ?? "");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<Status>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setStatus(null);
    try {
      await apiUpdateName(name.trim());
      await refreshUser();
      setStatus({ kind: "ok", text: t.nameUpdated });
    } catch (err: unknown) {
      setStatus({ kind: "error", text: errorText(err, lang, t.errorOccurred) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} style={formStyle}>
      <div>
        <label className="label" htmlFor="profile-name">{t.nameLabel}</label>
        <input id="profile-name" value={name} className="input" maxLength={MAX_NAME_CHARS}
               onChange={(e) => { setName(e.target.value); setStatus(null); }}
               placeholder={t.namePlaceholder} autoComplete="name" />
      </div>
      <StatusLine status={status} />
      <button type="submit" className="btn-secondary" style={buttonStyle}
              disabled={busy || name.trim() === (user?.name ?? "")}>
        {t.nameSave}
      </button>
    </form>
  );
}

function PasswordForm({ onChanged }: { onChanged: () => void }) {
  const { user } = useAuth();
  const { lang } = useSettings();
  const t = UI[lang];
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<Status>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (next !== confirm) {
      setStatus({ kind: "error", text: t.passwordsDontMatch });
      return;
    }
    setBusy(true); setStatus(null);
    try {
      await apiChangePassword(current, next);
      setCurrent(""); setNext(""); setConfirm("");
      setStatus({ kind: "ok", text: t.passwordChanged });
      onChanged();
    } catch (err: unknown) {
      setStatus({ kind: "error", text: errorText(err, lang, t.errorOccurred) });
    } finally {
      setBusy(false);
    }
  }

  const fields = [
    { id: "password-current", label: t.currentPasswordLabel, value: current, set: setCurrent, min: 1, autoComplete: "current-password" },
    { id: "password-new", label: t.newPasswordLabel, value: next, set: setNext, min: MIN_PASSWORD_CHARS, autoComplete: "new-password" },
    { id: "password-confirm", label: t.confirmPasswordLabel, value: confirm, set: setConfirm, min: MIN_PASSWORD_CHARS, autoComplete: "new-password" },
  ];

  return (
    <form onSubmit={handleSubmit} style={formStyle}>
      {/* Parola yöneticisi yeni parolayı doğru hesaba kaydetsin. */}
      <input type="text" name="username" value={user?.email ?? ""} readOnly hidden autoComplete="username" />
      {fields.map((f) => (
        <div key={f.id}>
          <label className="label" htmlFor={f.id}>{f.label}</label>
          <input id={f.id} type="password" value={f.value} className="input" required
                 onChange={(e) => { f.set(e.target.value); setStatus(null); }}
                 minLength={f.min} maxLength={MAX_PASSWORD_CHARS} autoComplete={f.autoComplete} />
        </div>
      ))}
      <p style={{ fontSize: "0.78rem", color: "var(--text3)", lineHeight: 1.5 }}>
        {t.passwordHint}. {t.changePasswordNote}
      </p>
      <StatusLine status={status} />
      <button type="submit" className="btn-secondary" style={buttonStyle}
              disabled={busy || !current || !next || !confirm}>
        {busy ? t.loading2 : t.resetPasswordBtn}
      </button>
    </form>
  );
}

/** Hesap sayfası: isim ve parola değiştirme. */
export function ProfileSettings({ onPasswordChanged }: { onPasswordChanged: () => void }) {
  const { lang } = useSettings();
  const t = UI[lang];
  return (
    <div className="card">
      <h2 style={{ fontSize: "1.05rem", fontWeight: 700, color: "var(--text)", marginBottom: 14 }}>
        ✎ {t.profileSettingsTitle}
      </h2>
      <NameForm />
      <div style={{ marginTop: 20, paddingTop: 20, borderTop: "1px solid var(--border)" }}>
        <PasswordForm onChanged={onPasswordChanged} />
      </div>
    </div>
  );
}
