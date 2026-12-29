// @vitest-environment happy-dom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../../i18n/I18n";
import type { DownloadListItem } from "../../types/download";
import { DownloadDetailsPanel } from "./DownloadDetailsPanel";

vi.mock("@tauri-apps/api/core", () => ({
  invoke: vi.fn(async (cmd: string) => (cmd === "list_download_mirrors" ? [] : null)),
}));

const baseItem: DownloadListItem = {
  id: "dl-1",
  sourceUrl: "https://example.com/archive.zip",
  resolvedUrl: null,
  filename: "archive.zip",
  destinationPath: "C:\\Downloads\\archive.zip",
  mimeType: "application/zip",
  etag: null,
  lastModified: null,
  rangeSupported: true,
  totalBytes: 1024,
  downloadedBytes: 512,
  status: "paused",
  queueId: null,
  priority: "normal",
  queuePosition: null,
  createdAt: 1700000000,
  startedAt: 1700000050,
  completedAt: null,
  attempts: 0,
  retryAt: null,
  errorCode: null,
  errorMessage: null,
};

describe("DownloadDetailsPanel", () => {
  let root: Root;

  beforeEach(() => {
    (globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
    document.body.innerHTML = '<div id="mount"></div>';
    root = createRoot(document.querySelector("#mount")!);
  });

  afterEach(async () => {
    await act(async () => root.unmount());
    document.body.replaceChildren();
  });

  it("renders action buttons even when the download has no errorMessage", async () => {
    const onAction = vi.fn();
    await act(async () => {
      root.render(
        <I18nProvider language="en">
          <DownloadDetailsPanel
            item={baseItem}
            metrics={undefined}
            history={undefined}
            activity={[]}
            queueName={undefined}
            onClose={vi.fn()}
            onAction={onAction}
            onRefreshSource={vi.fn()}
            onError={vi.fn()}
          />
        </I18nProvider>,
      );
    });

    const actions = document.querySelector(".details__actions");
    expect(actions).not.toBeNull();
    const resumeButton = Array.from(actions!.querySelectorAll("button")).find((button) =>
      button.textContent?.includes("Resume"),
    );
    expect(resumeButton).toBeDefined();
    await act(async () => resumeButton!.click());
    expect(onAction).toHaveBeenCalledWith(baseItem, "resume");
  });
});
