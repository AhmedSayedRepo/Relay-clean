import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "./i18n";
import { LinkMashaweerPage } from "./linkMashaweer";
import { ThemeProvider } from "./preferences";

const json = (value: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(value), { status, headers: { "Content-Type": "application/json" } }));
const opened = "/link-mashaweer?u=https%3A%2F%2Fexample.supabase.co&k=sb_publishable_test&t=" + "ab".repeat(32);
const asked = { url: "https://example.supabase.co", public_key: "sb_publishable_test", ticket: "ab".repeat(32) };

function serve(pairing: object, info = 200, link = 200) {
  const writes: { path: string; body: unknown }[] = [];
  const now = { admin: false, shop_name: "Test shop", linked: false, device_id: null, devices: [{ id: "a", name: "Phone a" }], ...pairing };
  vi.spyOn(globalThis, "fetch").mockImplementation((address, init) => {
    const path = String(address).replace("/api/v1", "");
    writes.push({ path, body: JSON.parse(String(init?.body)) });
    const status = path.endsWith("/info") ? info : link;
    return status === 200 ? json(now) : json({ error: { code: "x", message: "x", request_id: "x" } }, status);
  });
  return writes;
}
const mount = () => render(<ThemeProvider><I18nProvider><MemoryRouter initialEntries={[opened]}><Routes>
  <Route path="/link-mashaweer" element={<LinkMashaweerPage token="t" />} />
  <Route path="*" element={<p>home</p>} />
</Routes></MemoryRouter></I18nProvider></ThemeProvider>);

beforeEach(() => { vi.restoreAllMocks(); localStorage.clear(); });
afterEach(() => cleanup());

describe("linking from Mashaweer", () => {
  it("says who asks, and links only when the person agrees", async () => {
    const writes = serve({});
    mount();
    expect(await screen.findByText("Mashaweer: Test shop")).toBeInTheDocument();
    expect(writes).toEqual([{ path: "/settings/mashaweer-pair/info", body: asked }]);
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByText(/it will say Relay is linked/)).toBeInTheDocument();
    expect(writes[1]).toEqual({ path: "/settings/mashaweer-pair", body: { ...asked, device_id: "a" } });
  });

  it("names Mashaweer's administration, and warns that the old link goes", async () => {
    serve({ admin: true, shop_name: null, linked: true });
    mount();
    expect(await screen.findByText("Mashaweer: the administration")).toBeInTheDocument();
    expect(screen.getByText(/takes the place of the link/)).toBeInTheDocument();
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
    expect(screen.queryByRole("button", { name: "Link" })).toBeNull();
    await waitFor(() => expect(screen.getByRole("button", { name: "Not now" })).toBeEnabled());
  });
});
