/** What the Relay Operator app gives the page (window.RelayAuth). Older
 * installed apps have only the first three; newer ones only the rest. */
export type AppBridge = {
  hasSaved?(): boolean; unlock?(): void; offerSave?(email: string, password: string): void;
  /** The fingerprint lock for this account on this phone. */
  lockState?(email: string): "on" | "off" | "empty" | "none";
  /** Answered on window.__relayLock(ok) once the fingerprint was asked. */
  setLock?(email: string, on: boolean): void;
  signedIn?(email: string): void;
  /** The company's colour ("" for Relay's own) and the chosen theme, for the app's own screens. */
  brand?(color: string, text: string): void; theme?(theme: string): void;
};

export const appBridge = () => (window as { RelayAuth?: AppBridge }).RelayAuth;
