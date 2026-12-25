import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MashaweerCard } from "./components/MashaweerCard";
import { I18nProvider } from "./i18n";
import { ThemeProvider } from "./preferences";

const json = (value: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(value), { status, headers: { "Content-Type": "application/json" } }));
const phone = (id: string) => ({ id, name: "Phone " + id });

function serve(link: object, answer = 200) {
  const writes: { method: string; body: unknown }[] = [];
  let now = { linked: false, device_id: null, last_ok_at: null, problem: null, devices: [phone("a")], ...link };
  vi.spyOn(globalThis, "fetch").mockImplementation((_, init) => {
    if (init?.method === "PUT" || init?.method === "DELETE") {
      writes.push({ method: init.method, body: init.body ? JSON.parse(String(init.body)) : null });
      if (answer !== 200) return json({ error: { code: "x", message: "x", request_id: "x" } }, answer);
      now = { ...now, linked: init.method === "PUT" };
    }
    return json(now);
  });
  return writes;
}
const mount = () => render(<ThemeProvider><I18nProvider><MashaweerCard token="t" /></I18nProvider></ThemeProvider>);

beforeEach(() => { vi.restoreAllMocks(); localStorage.clear(); });
afterEach(() => cleanup());

describe("the Mashaweer link", () => {
  it("links with the pasted code, then unlinks", async () => {
    const writes = serve({});
    mount();
    fireEvent.change(await screen.findByLabelText("Code from Mashaweer"), { target: { value: " code " } });
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByText("Linked. The first check runs within a minute.")).toBeInTheDocument();
    expect(screen.getByLabelText("New code (replaces the saved one)")).toHaveValue("");
    fireEvent.click(screen.getByRole("button", { name: "Unlink" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Unlink" })).toBeNull());
    expect(writes).toEqual([{ method: "PUT", body: { code: "code", device_id: "a" } }, { method: "DELETE", body: null }]);
  });

  it("lets the admin choose another phone", async () => {
    const writes = serve({ devices: [phone("a"), phone("b")] });
    mount();
    fireEvent.change(await screen.findByLabelText("Code from Mashaweer"), { target: { value: "code" } });
    expect(screen.getByLabelText("Photos join the receipts of")).toHaveValue("a");
    fireEvent.change(screen.getByLabelText("Photos join the receipts of"), { target: { value: "b" } });
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    await waitFor(() => expect(writes).toEqual([{ method: "PUT", body: { code: "code", device_id: "b" } }]));
  });

  it("has a second card for Mashaweer's fees, on its own address", async () => {
    const writes = serve({});
    render(<ThemeProvider><I18nProvider><MashaweerCard token="t" fees /></I18nProvider></ThemeProvider>);
    fireEvent.change(await screen.findByLabelText("Code from Mashaweer"), { target: { value: "code" } });
    expect(screen.getByRole("heading", { name: "Mashaweer fees" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    await waitFor(() => expect(writes).toHaveLength(1));
    expect(vi.mocked(fetch).mock.calls.every(([address]) => String(address).endsWith("/settings/mashaweer-fees"))).toBe(true);
  });

  it("shows the fees card to a company's admin only once it is linked there", async () => {
    serve({});
    const { container } = render(<ThemeProvider><I18nProvider><MashaweerCard token="t" fees linkedOnly /></I18nProvider></ThemeProvider>);
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(container.querySelector("form")).toBeNull();
    cleanup();
    serve({ linked: true, device_id: "a" });
    render(<ThemeProvider><I18nProvider><MashaweerCard token="t" fees linkedOnly /></I18nProvider></ThemeProvider>);
    expect(await screen.findByRole("heading", { name: "Mashaweer fees" })).toBeInTheDocument();
  });

  it("says what is wrong", async () => {
    serve({ linked: true, device_id: "a", problem: "key" }, 409);
    mount();
    expect(await screen.findByText(/no longer accepts this link/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("New code (replaces the saved one)"), { target: { value: "code" } });
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Mashaweer refused the code. Link again from the Mashaweer app.");
  });

  it("says when the shop's subscription there is without Relay", async () => {
    serve({ linked: true, device_id: "a", problem: "plan" }, 402);
    mount();
    expect(await screen.findByText(/subscription in Mashaweer is without Relay now/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("New code (replaces the saved one)"), { target: { value: "code" } });
    fireEvent.click(screen.getByRole("button", { name: "Link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The shop's subscription in Mashaweer is without Relay.");
  });

  it("cannot link before the bank phone is there", async () => {
    serve({ devices: [] });
    mount();
    expect(await screen.findByText(/First add a bank account/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Link" })).toBeNull();
  });
});
