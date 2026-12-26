import { describe, expect, it } from "vitest";
import { autoTheme } from "./preferences";

describe("auto theme", () => {
  it("is dark from 7 in the evening to 6 in the morning", () => {
    expect(autoTheme(false, 18)).toBe("light");
    expect(autoTheme(false, 19)).toBe("dark");
    expect(autoTheme(false, 0)).toBe("dark");
    expect(autoTheme(false, 5)).toBe("dark");
    expect(autoTheme(false, 6)).toBe("light");
  });
  it("stays dark when the device is in dark mode", () => {
    expect(autoTheme(true, 12)).toBe("dark");
  });
});
