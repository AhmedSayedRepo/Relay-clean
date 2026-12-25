import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "./i18n";
import { LinkMashaweerPage } from "./linkMashaweer";
import { ThemeProvider } from "./preferences";
import { RoleContext } from "./role";

const json = (value: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(value), { status, headers: { "Content-Type": "application/json" } }));
const opened = "/link-mashaweer?u=https%3A%2F%2Fexample.supabase.co&k=sb_publishable_test&t=" + "ab".repeat(32);
const asked = { url: "https://example.supabase.co", public_key: "sb_publishable_test", ticket: "ab".repeat(32) };

const two = [{ id: "c1", name: "Test company", name_ar: null }, { id: "c2", name: "Mashaweer", name_ar: null }];

function serve(pairing: object, info = 200, link = 200) {
  const writes: { path: string; body: unknown }[] = [];
  const now = { admin: false, shop_name: "Test shop", company_id: "c1", company_name: "Test company", company_name_ar: null, has_shop: false, linked: false, device_id: null, devices: [{ id: "a", name: "Phone a" }], companies: two.slice(0, 1), ...pairing };
  vi.spyOn(globalThis, "fetch").mockImplementation((address, init) => {
    const path = String(address).replace("/api/v1", "");
    const body = JSON.parse(String(init?.body)) as { company_id?: string };
    writes.push({ path, body });
    const company = body.company_id;
    const status = path.endsWith("/info") ? info : link;
    const answer = company === "c2" ? { ...now, company_id: "c2", company_name: "Mashaweer", has_shop: false, devices: [{ id: "b", name: "Phone b" }] } : now;
    return status === 200 ? json(answer) : json({ error: { code: "x", message: "x", request_id: "x" } }, status);
  });
  return writes;
}
// The portal knows only its own company; the page offers those the server names.
const mount = () => render(<ThemeProvider><I18nProvider><RoleContext.Provider value={{ role: "ADMIN", granted: [], companies: two.slice(0, 1), company: "c1" }}><MemoryRouter initialEntries={[opened]}><Routes>
  <Route path="/link-mashaweer" element={<LinkMashaweerPage token="t" />} />
  <Route path="*" element={<p>home</p>} />
</Routes></MemoryRouter></RoleContext.Provider></I18nProvider></ThemeProvider>);

beforeEach(() => { vi.restoreAllMocks(); localStorage.clear(); });
afterEach(() => cleanup());

describe("linking from Mashaweer", () => {
  it("says who asks, and links only when the person agrees", async () => {
    const writes = serve({});
    mount();
    expect(await screen.findByText("Mashaweer: Test shop")).toBeInTheDocument();
    expect(screen.getByText("It links to the company Test company.")).toBeInTheDocument();
    expect(writes).toEqual([{ path: "/settings/mashaweer-pair/info", body: asked }]);
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByText(/it will say Relay is linked/)).toBeInTheDocument();
    expect(writes[1]).toEqual({ path: "/settings/mashaweer-pair", body: { ...asked, device_id: "a", company_id: "c1" } });
  });

  it("names Mashaweer's administration, and warns that the old link goes", async () => {
    serve({ admin: true, shop_name: null, linked: true });
    mount();
    expect(await screen.findByText("Mashaweer: the administration")).toBeInTheDocument();
    expect(screen.getByText(/takes the place of the link/)).toBeInTheDocument();
  });

  it("has the person choose the company for the fees, and links that one", async () => {
    const writes = serve({ admin: true, shop_name: null, has_shop: true, companies: two });
    mount();
    const select = await screen.findByLabelText("The company it links to");
    expect(select).toHaveValue("");
    expect(screen.getByRole("button", { name: "Link" })).toBeDisabled();
    fireEvent.change(select, { target: { value: "c1" } });
    expect(await screen.findByText(/already linked to a shop/)).toBeInTheDocument();
    fireEvent.change(select, { target: { value: "c2" } });
    expect(await screen.findByLabelText("The bank's SMS come to")).toHaveValue("b");
    expect(screen.queryByText(/already linked to a shop/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByText(/Linked to Mashaweer\./)).toBeInTheDocument();
    expect(writes.map((write) => (write.body as { company_id?: string }).company_id)).toEqual([undefined, "c1", "c2", "c2"]);
    expect(writes[3]).toEqual({ path: "/settings/mashaweer-pair", body: { ...asked, device_id: "b", company_id: "c2" } });
  });

  it("links nothing on Not now", async () => {
    const writes = serve({});
    mount();
    await screen.findByText("Mashaweer: Test shop");
    fireEvent.click(screen.getByRole("button", { name: "Not now" }));
    expect(await screen.findByText("home")).toBeInTheDocument();
    expect(writes).toHaveLength(1);
  });

  it("says when the ticket was used or is too old", async () => {
    serve({}, 410);
    mount();
    expect(await screen.findByRole("alert")).toHaveTextContent("expired or was used");
    expect(screen.queryByRole("button", { name: "Link" })).toBeNull();
  });

  it("refuses a link from somewhere else", async () => {
    serve({}, 422);
    mount();
    expect(await screen.findByRole("alert")).toHaveTextContent("not from Mashaweer");
  });

  it("cannot link before the bank phone is there", async () => {
    serve({ devices: [] });
    mount();
    expect(await screen.findByText(/First add a bank account/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Link" })).toBeDisabled();
    await waitFor(() => expect(screen.getByRole("button", { name: "Not now" })).toBeEnabled());
  });
});
