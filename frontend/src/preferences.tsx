import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { appBridge } from "./appBridge";

export type Theme = "system" | "light" | "dark";
const THEME_KEY = "relay.theme";
function savedTheme(): Theme { const value = localStorage.getItem(THEME_KEY); return value === "light" || value === "dark" || value === "system" ? value : "system"; }
/** "Auto": night glass when the device is in dark mode, and by itself from 7 in
 * the evening to 6 in the morning (as in the Mashaweer apps). */
export function autoTheme(deviceDark: boolean, hour: number): "light" | "dark" {
  return deviceDark || hour >= 19 || hour < 6 ? "dark" : "light";
}
function systemTheme(): "light" | "dark" { return autoTheme(matchMedia("(prefers-color-scheme: dark)").matches, new Date().getHours()); }

const ThemeContext = createContext<{ theme: Theme; setTheme: (theme: Theme) => void } | null>(null);
export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(savedTheme);
  useEffect(() => {
    const media = matchMedia("(prefers-color-scheme: dark)");
    const apply = () => { document.documentElement.dataset.theme = theme === "system" ? systemTheme() : theme; };
    localStorage.setItem(THEME_KEY, theme); apply();
    // The Operator app draws its own screens (lock, windows) the same way.
    try { appBridge()?.theme?.(theme); } catch { /* app without it */ }
    if (theme !== "system") return;
    // Also by the clock: looked at once a minute, and on coming back to the page.
    const timer = window.setInterval(apply, 60_000);
    media.addEventListener("change", apply); document.addEventListener("visibilitychange", apply);
    return () => { window.clearInterval(timer); media.removeEventListener("change", apply); document.removeEventListener("visibilitychange", apply); };
  }, [theme]);
  const value = useMemo(() => ({ theme, setTheme }), [theme]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}
export function useTheme() { const value = useContext(ThemeContext); if (!value) throw new Error("useTheme must be used within ThemeProvider"); return value; }
