// @vitest-environment happy-dom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../../i18n/I18n";
import type { DownloadStats } from "../../types/download";
import { StatsPage } from "./StatsPage";

const invokeMock = vi.fn();
vi.mock("@tauri-apps/api/core", () => ({
  invoke: (...args: unknown[]) => invokeMock(...args),
}));

const sampleStats: DownloadStats = {
  periodCompleted: 3,
  allCompleted: 10,
  allCompletedBytes: 10240,
  periodDomesticBytes: 1024,
  periodInternationalBytes: 2048,
  failed: 0,
  active: 1,
  days: [{ day: "2026-12-28", domesticBytes: 1024, internationalBytes: 2048, completed: 3 }],
  topHosts: [],
  extensions: [],
  largest: null,
};

describe("StatsPage", () => {
  let root: Root;

  beforeEach(() => {
    (globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
    document.body.innerHTML = '<div id="mount"></div>';
    root = createRoot(document.querySelector("#mount")!);
    invokeMock.mockReset();
  });

  afterEach(async () => {
    await act(async () => root.unmount());
    document.body.replaceChildren();
  });

  it("shows a loading state while fetching stats", async () => {
    invokeMock.mockReturnValue(new Promise(() => {}));
    await act(async () => {
      root.render(
        <I18nProvider language="en">
          <StatsPage onError={vi.fn()} />
        </I18nProvider>,
      );
    });
    expect(document.querySelector(".stats-page--state")?.getAttribute("aria-busy")).toBe("true");
    expect(document.body.textContent).toContain("Loading statistics");
  });

  it("shows a recoverable error with retry when loading fails", async () => {
    const onError = vi.fn();
    invokeMock.mockRejectedValueOnce(new Error("database busy")).mockResolvedValueOnce(sampleStats);

    await act(async () => {
      root.render(
        <I18nProvider language="en">
          <StatsPage onError={onError} />
        </I18nProvider>,
      );
    });

    expect(onError).toHaveBeenCalledWith("Error: database busy");
    const alert = document.querySelector('[role="alert"]');
    expect(alert).not.toBeNull();
    expect(alert?.textContent).toContain("database busy");

    const retry = alert!.querySelector("button")!;
    await act(async () => retry.click());

    expect(document.querySelector(".stats-kpis")).not.toBeNull();
    expect(document.querySelector('[role="alert"]')).toBeNull();
  });
});
