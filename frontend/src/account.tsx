import { FormEvent, useEffect, useState } from "react";
import { ApiError, send } from "./api";
import { appBridge } from "./appBridge";
import { PageHeading, Status } from "./components/Layout";
import { useApi } from "./hooks";
import { useI18n } from "./i18n";

function PasswordCard({ token }: { token: string }) {
  const { messages: m } = useI18n();
  const [state, setState] = useState<"idle" | "busy" | "done">("idle"); const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const element = event.currentTarget; const form = new FormData(element);
    const next = String(form.get("new") || "");
    if (next !== String(form.get("confirm") || "")) { setError(m.recovery.mismatch); return; }
    if (next.length < 12) { setError(m.recovery.tooShort); return; }
    setState("busy"); setError("");
    try {
      await send("/auth/password", { current_password: form.get("current"), new_password: next }, { token });
      element.reset(); setState("done");
    } catch (reason) { setError(reason instanceof ApiError && reason.status === 401 ? m.account.wrongPassword : m.account.failed); setState("idle"); }
  }
  return <article className="panel account-panel">
    <h2>{m.account.passwordTitle}</h2>
    {error && <p className="status error" role="alert">{error}</p>}
    {state === "done" && <p className="status success" role="status">{m.account.changed}</p>}
    <form className="stack-form" onSubmit={(event) => void submit(event)}>
      <label>{m.account.currentPassword}<input name="current" type="password" autoComplete="current-password" required /></label>
      <label>{m.account.newPassword}<input name="new" type="password" autoComplete="new-password" minLength={12} maxLength={1024} required /></label>
      <label>{m.account.confirmPassword}<input name="confirm" type="password" autoComplete="new-password" required /></label>
      <p className="hint">{m.recovery.passwordRule}</p>
      <button disabled={state === "busy"} type="submit">{state === "busy" ? m.account.changing : m.account.change}</button>
    </form>
  </article>;
}

/** Operator app only: open it with a fingerprint or face. No password is kept;
 * signing out means typing the password again. */
function AppLockCard({ email }: { email: string }) {
  const { messages: m } = useI18n(); const a = m.account;
  const read = () => { try { return appBridge()?.lockState?.(email) ?? "none"; } catch { return "none" as const; } };
  const [state, setState] = useState(read); const [failed, setFailed] = useState(false);
  useEffect(() => {
    // The app answers here after asking for the fingerprint.
    const target = window as { __relayLock?: (ok: boolean) => void };
    target.__relayLock = (ok) => { setFailed(!ok); setState(read()); };
    // Back from the phone's settings with a fingerprint just saved.
    const back = () => setState(read());
    document.addEventListener("visibilitychange", back);
    return () => { delete target.__relayLock; document.removeEventListener("visibilitychange", back); };
  });
  if (state === "none") return null;
  return <article className="panel">
    <h2>{a.lockTitle}</h2>
    {failed && <p className="status error" role="alert">{a.lockFailed}</p>}
    {state === "empty" ? <p className="hint">{a.lockEmpty}</p> : <>
      <label className="toggle-row"><input type="checkbox" checked={state === "on"} onChange={(event) => { setFailed(false); appBridge()?.setLock?.(email, event.target.checked); }} />{a.lockSwitch}</label>
      <p className="hint">{a.lockHint}</p>
    </>}
  </article>;
}

export function Account({ token }: { token: string }) {
  const { messages: m } = useI18n();
  const { data, error, loading } = useApi<{ email: string }>("/auth/me", token);
  return <section>
    <PageHeading title={m.pages.account[0]} description={m.pages.account[1]} help="privacy-security" />
    <Status loading={loading} error={error} />
    {data && <p className="signed-in">{m.account.signedInAs} <strong dir="ltr">{data.email}</strong></p>}
    <div className="two-column">
      <PasswordCard token={token} />
      {data && <AppLockCard email={data.email} />}
    </div>
  </section>;
}
