import { useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import { useApi } from "../hooks";
import { useI18n } from "../i18n";

type Link = { linked: boolean; device_id: string | null; last_ok_at: string | null; problem: "key" | "plan" | "device" | "network" | null; devices: { id: string; name: string }[] };

/** The link with Mashaweer (the delivery app): couriers photograph customers' transfers, and a bank SMS confirms the order there. */
export function MashaweerCard({ token, fees = false, linkedOnly = false }: { token: string; fees?: boolean; linkedOnly?: boolean }) {
  const { locale, messages: m } = useI18n(); const c = m.mashaweer;
  // The second link is to Mashaweer's admin: the fees couriers and shops pay by transfer.
  const path = fees ? "/settings/mashaweer-fees" : "/settings/mashaweer";
  const { data, reload } = useApi<Link>(path, token);
  const [code, setCode] = useState(""); const [phone, setPhone] = useState(""); const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ text: string; error: boolean } | null>(null);
  if (!data || !Array.isArray(data.devices) || (linkedOnly && !data.linked)) return null;
  const phones = data.devices; const chosen = phone || phones.find((item) => item.id === data.device_id)?.id || phones[0]?.id || "";
  async function send(method: "PUT" | "DELETE", body: object | undefined, done: string) {
    setBusy(true); setNotice(null);
    try {
      await api<Link>(path, token, { method, ...(body ? { body: JSON.stringify(body) } : {}) });
      setCode(""); setNotice({ text: done, error: false }); reload();
    } catch (failure) {
      const status = failure instanceof ApiError ? failure.status : 0;
      setNotice({ text: status === 422 ? c.badCode : status === 409 ? c.refused : status === 402 ? c.unpaid : status === 504 ? c.unreachable : c.failed, error: true });
    } finally { setBusy(false); }
  }
  const submit = (event: FormEvent) => { event.preventDefault(); void send("PUT", { code: code.trim(), device_id: chosen }, c.saved); };
  const state = data.problem ? c.problems[data.problem] : data.last_ok_at ? c.working + " " + new Date(data.last_ok_at).toLocaleString(locale === "ar" ? "ar-EG" : "en-GB", { timeZone: "Africa/Cairo", dateStyle: "medium", timeStyle: "short" }) : c.waiting;
  return <form className="panel form-panel" onSubmit={submit}><h2>{fees ? c.feesTitle : c.title}</h2><p className="hint">{fees ? c.feesHint : c.hint}</p>
    {data.linked && <p className={"status" + (data.problem ? " error" : "")}>{state}</p>}
    {phones.length === 0 ? <p className="hint">{c.noPhone}</p> : <details>
      {/* Mashaweer links by itself now; a code is what its older versions show. */}
      <summary>{c.oldCode}</summary>
      {phones.length > 1 && <label>{c.phone}<select value={chosen} required disabled={busy} onChange={(event) => setPhone(event.target.value)}>{phones.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
      <label>{data.linked ? c.newCode : c.code}<input type="password" dir="ltr" autoComplete="off" value={code} maxLength={1000} required disabled={busy} onChange={(event) => setCode(event.target.value)} /></label>
      <div className="form-actions"><button type="submit" disabled={busy || !code.trim() || !chosen}>{c.save}</button></div>
    </details>}
    {data.linked && <div className="form-actions"><button type="button" className="quiet-button" disabled={busy} onClick={() => void send("DELETE", undefined, c.removed)}>{c.remove}</button></div>}
    {notice && <p className={"status" + (notice.error ? " error" : "")} role={notice.error ? "alert" : "status"}>{notice.text}</p>}
  </form>;
}
