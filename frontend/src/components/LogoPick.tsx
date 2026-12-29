import type { Dispatch, SetStateAction } from "react";
import { fitLogo } from "../branding";
import { useI18n } from "../i18n";
import { Icon } from "./Brand";

/** A logo just chosen (ready to send); null: remove; undefined: as saved. */
export type LogoChoice = { data: string; type: string; preview: string } | null | undefined;

const LOGO_TYPES = ["image/png", "image/jpeg", "image/webp"];
// The chosen picture, before it is fitted (fitLogo) into a small square.
const LOGO_MOST = 10 * 1024 * 1024;

/** The company's logo and its watermark switch (the platform's company page
 * and the company's own settings). */
export function LogoPick({ shown, watermark, disabled, onLogo, onWatermark, onNotice }: {
  shown: string | null; watermark: boolean; disabled?: boolean; onLogo: Dispatch<SetStateAction<LogoChoice>>;
  onWatermark: (value: boolean) => void; onNotice: (notice: { text: string; error: boolean } | null) => void;
}) {
  const { messages: m } = useI18n(); const g = m.branding;
  async function pick(file: File | undefined) {
    onNotice(null);
    if (!file) return;
    if (!LOGO_TYPES.includes(file.type)) { onNotice({ text: g.wrongType, error: true }); return; }
    if (file.size > LOGO_MOST) { onNotice({ text: g.tooBig, error: true }); return; }
    // Fitted whole into a white square, so it shows the same everywhere.
    const fitted = await fitLogo(file);
    if (fitted === "small" || fitted === "unreadable") { onNotice({ text: fitted === "small" ? g.tooSmall : g.unreadable, error: true }); return; }
    // A blob: preview (the portal's CSP allows blob: images, not data:).
    const preview = URL.createObjectURL(fitted.blob);
    const reader = new FileReader();
    reader.onload = () => onLogo((old) => { if (old) URL.revokeObjectURL(old.preview); return { data: String(reader.result).split(",")[1] ?? "", type: fitted.type, preview }; });
    reader.readAsDataURL(fitted.blob);
  }
  return <>
    <h3>{g.logo}</h3>
    <div className="logo-pick">{shown ? <img className="company-logo" src={shown} alt="" /> : <span className="logo-empty"><Icon name="company" size={22} /></span>}
      <label className="button-link quiet-button">{g.upload}<input type="file" accept={LOGO_TYPES.join(",")} hidden disabled={disabled} onChange={(event) => { void pick(event.target.files?.[0]); event.target.value = ""; }} /></label>
      {shown && <button type="button" className="quiet-button danger-text" disabled={disabled} onClick={() => onLogo(null)}>{g.remove}</button>}</div>
    <p className="hint">{g.logoHint}</p>
    {/* Always here, so it can be found: locked until there is a logo to show. */}
    <label className={"checkbox watermark-pick" + (shown ? "" : " locked")}><input type="checkbox" checked={!!shown && watermark} disabled={disabled || !shown} onChange={(event) => onWatermark(event.target.checked)} /><span><strong>{g.watermark}</strong><small>{shown ? g.watermarkHint : g.watermarkNeedsLogo}</small></span></label>
  </>;
}
