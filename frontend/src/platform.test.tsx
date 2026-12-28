import { cleanup, render, screen, fireEvent, within } from "@testing-library/react";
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
  it("says on the company's own card why the owner was not removed", async () => {
    const company = { id: "c1", name: "Sweet Corner", name_ar: null, status: "ACTIVE", created_at: "2026-12-21T16:43:00+00:00", owner_email: null, owner_pending: false, branches: 1, devices: 0, users: 1, receipts_month: 0, last_activity: null, plan: null, paid_until: null, billing: "none", stops_on: null, member: true };
    vi.spyOn(window, "confirm").mockReturnValue(true);
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => init?.method === "DELETE"
      ? Promise.resolve(new Response(JSON.stringify({ error: { message: "This company has no other admin." } }), { status: 409 }))
      : json({ items: String(input).includes("/platform/companies") ? [company] : [] }));
    render(<ThemeProvider><I18nProvider><MemoryRouter initialEntries={["/platform"]}><PlatformPage token="t" /></MemoryRouter></I18nProvider></ThemeProvider>);
    fireEvent.click(await screen.findByRole("button", { name: "Remove myself" }));
    const card = screen.getByText("Sweet Corner").closest("li") as HTMLElement;
    expect((await within(card).findByRole("alert")).textContent).toMatch(/only admin/);
  });
});
