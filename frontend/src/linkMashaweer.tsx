import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, ApiError } from "./api";
import { companyName, type Company } from "./company";
import { formatMessage, useI18n } from "./i18n";

type Pairing = {
  admin: boolean; shop_name: string | null; company_id: string; company_name: string; company_name_ar: string | null; has_shop: boolean;
  linked: boolean; device_id: string | null; devices: { id: string; name: string }[];
  /** The companies this person may link: their own, or every one for the platform owner. */
  companies: Company[];
};

/**
 * Where Mashaweer's "Link Relay" button and its QR code lead: it says who asks
 * and which company it links, and links only when the person agrees. The
 * ticket in the address works once.
 */
export function LinkMashaweerPage({ token }: { token: string }) {
  const [query] = useSearchParams();
  // Another link starts over, with nothing left of the one before.
  return <LinkRequest key={query.toString()} token={token} query={query} />;
}

/** The phones of all branches, whichever the rest of the portal shows. */
const headers = { "X-Relay-Branch": "" };

function LinkRequest({ token, query }: { token: string; query: URLSearchParams }) {
  const { locale, messages: m } = useI18n(); const c = m.linkMashaweer; const go = useNavigate();
  const url = query.get("u") ?? ""; const publicKey = query.get("k") ?? ""; const ticket = query.get("t") ?? "";
  const [pairing, setPairing] = useState<Pairing | null>(null); const [phone, setPhone] = useState("");
  // The company chosen on this page; none yet: the one the portal is on.
  const [picked, setPicked] = useState("");
  const [busy, setBusy] = useState(false); const [done, setDone] = useState(false); const [error, setError] = useState("");
  const companies = pairing?.companies ?? [];
  const company = pairing ? companyName({ id: pairing.company_id, name: pairing.company_name, name_ar: pairing.company_name_ar }, locale) : "";
  // The fees are not left to whichever company the portal happens to be on.
  const mustPick = Boolean(pairing?.admin) && companies.length > 1 && !picked;
  // What is shown is still of another company than the one chosen.
  const stale = Boolean(picked) && pairing?.company_id !== picked;

  function why(failure: unknown) {
    const status = failure instanceof ApiError ? failure.status : 0;
    const known: Record<number, string> = { 402: c.unpaid, 403: c.notAllowed, 409: m.mashaweer.noPhone, 410: c.expired, 422: c.notMashaweer, 504: m.mashaweer.unreachable };
    return known[status] ?? m.mashaweer.failed;
  }

  useEffect(() => {
    let live = true;
    api<Pairing>("/settings/mashaweer-pair/info", token, { method: "POST", headers, body: JSON.stringify({ url, public_key: publicKey, ticket, ...(picked ? { company_id: picked } : {}) }) })
      .then((value) => { if (live) { setPairing(value); setError(""); } })
      .catch((failure) => { if (live) setError(why(failure)); });
    return () => { live = false; };
    // Asked once per link and company: a renewed sign-in or another language must not ask again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [picked]);

  const chosen = phone || pairing?.devices.find((item) => item.id === pairing.device_id)?.id || pairing?.devices[0]?.id || "";
  const ready = pairing !== null && !mustPick && !stale && pairing.devices.length > 0;
  async function link() {
    if (!pairing) return;
    setBusy(true); setError("");
    try {
      // The company that is named on the page, and no other.
      await api<Pairing>("/settings/mashaweer-pair", token, { method: "POST", headers, body: JSON.stringify({ url, public_key: publicKey, ticket, device_id: chosen, company_id: pairing.company_id }) });
      setDone(true);
    } catch (failure) {
      setError(why(failure));
    } finally { setBusy(false); }
  }
  function pick(id: string) { setPicked(id); setPhone(""); setError(""); }
  // The used ticket leaves the address bar with the page.
  const leave = () => go("/", { replace: true });

  return <div className="panel form-panel">
    <h2>{c.title}</h2>
    {done ? <>
      <p className="status success" role="status">{formatMessage(c.done, { company })}</p>
      <div className="form-actions"><button type="button" onClick={leave}>{c.close}</button></div>
    </> : <>
      {pairing && <>
        <p className="status">{c.who} <strong>{pairing.admin ? c.admin : formatMessage(c.shop, { shop: pairing.shop_name ?? "" })}</strong></p>
        <p className="hint">{pairing.admin ? c.whatFees : c.whatShop}</p>
        {companies.length > 1
          ? <label>{c.companyLabel}<select value={picked || (mustPick ? "" : pairing.company_id)} disabled={busy} onChange={(event) => pick(event.target.value)}>
            {mustPick && <option value="" disabled>{c.pickCompany}</option>}
            {companies.map((item) => <option key={item.id} value={item.id}>{companyName(item, locale)}</option>)}
          </select></label>
          : <p className="status">{formatMessage(c.company, { company })}</p>}
        {!mustPick && !stale && <>
          {pairing.admin && <p className={"status" + (pairing.has_shop ? " error" : "")}>{formatMessage(pairing.has_shop ? c.feesIntoShop : c.feesInto, { company })}</p>}
          {pairing.linked && <p className="hint">{c.replaces}</p>}
          {pairing.devices.length === 0 ? <p className="status error">{m.mashaweer.noPhone}</p>
            : <label>{c.phone}<select value={chosen} disabled={busy} onChange={(event) => setPhone(event.target.value)}>{pairing.devices.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
        </>}
        <p className="hint">{c.onlyIfYou}</p>
      </>}
      {(!pairing || stale) && !error && <p className="status loading" role="status"><span />{c.asking}</p>}
      {error && <p className="status error" role="alert">{error}</p>}
      <div className="form-actions">
        {pairing && <button type="button" disabled={busy || !ready} onClick={() => void link()}>{c.link}</button>}
        <button type="button" className="quiet-button" disabled={busy} onClick={leave}>{c.later}</button>
      </div>
    </>}
  </div>;
}
