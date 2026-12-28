import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BankSms } from "./bankSms";
import { LIVE_REFRESH_MS } from "./hooks";
import { I18nProvider } from "./i18n";
import { Dashboard } from "./pages";
import { ThemeProvider } from "./preferences";

const json = (value: unknown) => Promise.resolve(new Response(JSON.stringify(value), { status: 200, headers: { "Content-Type": "application/json" } }));
const sms = (id: string, status: string, minute: number) => ({ event_id: id, device_id: "d1", device_name: "Bank phone", sender: "BANK", source: "bank", occurred_at: `2026-12-18T10:${minute}:00+00:00`, amount: "500.00", currency: "EGP", status, candidate_id: null, reason: null });
const mount = (page: React.ReactNode) => render(<ThemeProvider><I18nProvider><MemoryRouter>{page}</MemoryRouter></I18nProvider></ThemeProvider>);
const refresh = () => act(async () => { vi.advanceTimersByTime(LIVE_REFRESH_MS); });

afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); window.sessionStorage.clear(); localStorage.clear(); });

describe("what changed on a live page", () => {
  it("marks a new SMS and one that has just confirmed a receipt, only after a refresh", async () => {
    let items = [sms("e1", "UNUSED", 10)];
    vi.spyOn(globalThis, "fetch").mockImplementation((request) => String(request).includes("/bank-sms")
      ? json({ items, total: items.length, limit: 50, offset: 0, counts: {} })
      : json(String(request).includes("/shifts") ? { items: [], open: null } : { items: [], total: 0 }));
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { container } = mount(<BankSms token="t" />);
    expect(await screen.findAllByText("Bank phone")).not.toHaveLength(0);
    expect(container.querySelector("tr.sms-new, tr.sms-confirmed")).toBeNull();
    items = [sms("e2", "UNUSED", 20), sms("e1", "MATCHED", 10)];
    await refresh();
    await vi.waitFor(() => expect(container.querySelectorAll("tr.sms-new")).toHaveLength(1));
    expect(container.querySelectorAll("tr.sms-confirmed")).toHaveLength(1);
    expect(container.querySelector("tr.sms-confirmed .match-mark")).not.toBeNull();
  });

  it("ticks a warning that was dealt with, then leaves the all-clear", async () => {
    let alerts: unknown[] = [{ key: "sms:e1", kind: "sms_without_receipt", amount: "250.00", currency: "EGP", since: new Date().toISOString() }];
    vi.spyOn(globalThis, "fetch").mockImplementation((request) => {
      const url = String(request);
      if (url.includes("/alerts")) return json({ alerts });
      if (url.includes("/dashboard")) return json({ totals_by_currency: [], review_totals_by_currency: [], bank_sms_received_totals: [], transactions_by_device: [] });
      return json(url.includes("/shifts") ? { items: [], open: null } : {});
    });
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { container } = mount(<Dashboard token="t" />);
    await vi.waitFor(() => expect(container.querySelector(".alert-item")).not.toBeNull());
    alerts = [];
    await refresh();
    await vi.waitFor(() => expect(container.querySelector(".alert-item.leaving.solved .alert-tick")).not.toBeNull());
    const leaving = container.querySelector(".alert-item.leaving") as Element;
    // jsdom has no AnimationEvent, so React may be listening for the prefixed name.
    fireEvent.animationEnd(leaving);
    fireEvent(leaving, new Event("webkitAnimationEnd", { bubbles: true }));
    expect(container.querySelector(".alert-item")).toBeNull();
    expect(container.querySelector(".all-clear.just")).not.toBeNull();
  });
});
