import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "./i18n";
import { PlatformPage } from "./platform";
import { ThemeProvider } from "./preferences";

const json = (value: unknown) => Promise.resolve(new Response(JSON.stringify(value), { status: 200, headers: { "Content-Type": "application/json" } }));
const request = { id: "r1", company_name: "Green Mart", contact_name: "Sara", email: "sara@green.eg", phone: "01012345678", branches: 2, notes: null, created_at: "2026-12-21T16:43:00+00:00" };

afterEach(() => { cleanup(); vi.restoreAllMocks(); localStorage.clear(); });

function mount(path: string) {
  vi.spyOn(globalThis, "fetch").mockImplementation((input) => String(input).includes("/platform/requests") ? json({ items: [request] }) : json({ items: [] }));
  return render(<ThemeProvider><I18nProvider><MemoryRouter initialEntries={[path]}><PlatformPage token="t" /></MemoryRouter></I18nProvider></ThemeProvider>);
}

describe("platform page", () => {
  it("opens on the requests tab from the new-request email's link", async () => {
    mount("/platform?tab=requests");
    expect(await screen.findByText("sara@green.eg")).toBeTruthy();
  });
  it("opens on companies otherwise", async () => {
    mount("/platform");
    await screen.findAllByRole("tab");
    expect(screen.queryByText("sara@green.eg")).toBeNull();
  });
});
