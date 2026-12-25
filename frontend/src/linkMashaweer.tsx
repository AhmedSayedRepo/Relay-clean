import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, ApiError } from "./api";
import { companyName } from "./company";
import { formatMessage, useI18n } from "./i18n";
import { useRole } from "./role";

type Pairing = { admin: boolean; shop_name: string | null; linked: boolean; device_id: string | null; devices: { id: string; name: string }[] };

/**
 * Where Mashaweer's "Link Relay" button and its QR code lead: it says who asks,
 * and links only when the person agrees. The ticket in the address works once.
 */
export function LinkMashaweerPage({ token }: { token: string }) {
  const [query] = useSearchParams();
  // Another link starts over, with nothing left of the one before.
  return <LinkRequest key={query.toString()} token={token} query={query} />;
}

function LinkRequest({ token, query }: { token: string; query: URLSearchParams }) {
  const { locale, messages: m } = useI18n(); const c = m.linkMashaweer; const access = useRole(); const go = useNavigate();
  const url = query.get("u") ?? ""; const publicKey = query.get("k") ?? ""; const ticket = query.get("t") ?? "";
  const [pairing, setPairing] = useState<Pairing | null>(null); const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false); const [done, setDone] = useState(false); const [error, setError] = useState("");
  const company = access.companies && access.companies.length > 1 ? companyName(access.companies.find((item) => item.id === access.company), locale) : "";

  function why(failure: unknown) {
    const status = failure instanceof ApiError ? failure.status : 0;
    const known: Record<number, string> = { 402: c.unpaid, 403: c.notAllowed, 409: m.mashaweer.noPhone, 410: c.expired, 422: c.notMashaweer, 504: m.mashaweer.unreachable };
    return known[status] ?? m.mashaweer.failed;
  }

  useEffect(() => {
    let live = true;
    api<Pairing>("/settings/mashaweer-pair/info", token, { method: "POST", body: JSON.stringify({ url, public_key: publicKey, ticket }) })
      .then((value) => { if (live) setPairing(value); })
      .catch((failure) => { if (live) setError(why(failure)); });
    return () => { live = false; };
    // Asked once per link: a renewed sign-in or another language must not ask again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const chosen = phone || pairing?.devices.find((item) => item.id === pairing.device_id)?.id || pairing?.devices[0]?.id || "";
  async function link() {
    setBusy(true); setError("");
    try {
      await api<Pairing>("/settings/mashaweer-pair", token, { method: "POST", body: JSON.stringify({ url, public_key: publicKey, ticket, device_id: chosen }) });
      setDone(true);
    } catch (failure) {
      setError(why(failure));
    } finally { setBusy(false); }
  }
  // The used ticket leaves the address bar with the page.
  const leave = () => go("/", { replace: true });

  return <div className="panel form-panel">
    <h2>{c.title}</h2>
    {done ? <>
      <p className="status success" role="status">{c.done}</p>
      <div className="form-actions"><button type="button" onClick={leave}>{c.close}</button></div>
    </> : <>
      {pairing && <>
        <p className="status">{c.who} <strong>{pairing.admin ? c.admin : formatMessage(c.shop, { shop: pairing.shop_name ?? "" })}</strong></p>
        <p className="hint">{pairing.admin ? c.whatFees : c.whatShop}</p>
        {company && <p className="hint">{formatMessage(c.company, { company })}</p>}
        {pairing.linked && <p className="hint">{c.replaces}</p>}
        {pairing.devices.length === 0 ? <p className="status error">{m.mashaweer.noPhone}</p>
          : <label>{c.phone}<select value={chosen} disabled={busy} onChange={(event) => setPhone(event.target.value)}>{pairing.devices.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
        <p className="hint">{c.onlyIfYou}</p>
      </>}
      {!pairing && !error && <p className="status loading" role="status"><span />{c.asking}</p>}
      {error && <p className="status error" role="alert">{error}</p>}
      <div className="form-actions">
        {pairing && pairing.devices.length > 0 && <button type="button" disabled={busy} onClick={() => void link()}>{c.link}</button>}
        <button type="button" className="quiet-button" disabled={busy} onClick={leave}>{c.later}</button>
      </div>
    </>}
  </div>;
}
