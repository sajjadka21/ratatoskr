
import { changeAppearance, resolveAppearance, type AppearanceMode } from "./utils/appearance";

function nextAppearance(preferences: UiPreferences): UiPreferences {
  const cycle: AppearanceMode[] = ["dark", "light", "system"];
  return changeAppearance(preferences, cycle[(cycle.indexOf(resolveAppearance(preferences, true).mode) + 1) % cycle.length]);
}
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Trash2 } from "lucide-react";
import type { KeyboardEvent as ReactKeyboardEvent, MouseEvent as ReactMouseEvent, SyntheticEvent } from "react";

import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";

import { AddDownloadModal, type AddDownloadAction, type DuplicateChoice } from "./components/downloads/AddDownloadModal";
import { Welcome } from "./components/onboarding/Welcome";
import { SHOW_WELCOME_EVENT } from "./utils/appEvents";
import { BulkActionBar, type BulkAction } from "./components/downloads/BulkActionBar";
import { DownloadContextMenu } from "./components/downloads/DownloadContextMenu";
import { MobileHandoffDialog } from "./components/downloads/MobileHandoffDialog";
import { DownloadDetailsPanel, type ActivityEntry } from "./components/downloads/DownloadDetailsPanel";
import { DownloadTable, downloadDate, type SortKey, type SortState } from "./components/downloads/DownloadTable";
import { RefreshLinkDialog } from "./components/downloads/RefreshLinkDialog";
import { RemoveHistoryDialog } from "./components/downloads/RemoveHistoryDialog";
import { ThroughputBand } from "./components/downloads/ThroughputBand";
import { CategoriesPage } from "./components/categories/CategoriesPage";
import { StatsPage } from "./components/stats/StatsPage";
import { CompletionBanner } from "./components/feedback/CompletionBanner";
import { UpdatePrompt } from "./components/update/UpdatePrompt";
import { CloseDialog } from "./components/feedback/CloseDialog";
import { ViewBoundary } from "./components/feedback/ViewBoundary";
import { Toasts, type Toast, type ToastKind } from "./components/feedback/Toasts";
import { AppShell } from "./components/layout/AppShell";
import type { DownloadSection, SidebarCounts, WorkspacePage } from "./components/layout/Sidebar";
import { LinkGrabberPage } from "./components/linkgrabber/LinkGrabberPage";
import { QuickQueueControls } from "./components/queues/QuickQueueControls";
import { QueueSettingsDialog } from "./components/queues/QueueSettingsDialog";
import { QueuePage } from "./components/queues/QueuePage";
import { SettingsPage, type AddDownloadInputMode } from "./components/settings/SettingsPage";
import { useQueues } from "./hooks/useQueues";
import { useThroughputHistory } from "./hooks/useThroughputHistory";
import { useI18n } from "./i18n/I18n";
import { engineReasonText, friendlyError, noticeText } from "./utils/notices";
import { isVideoPage } from "./utils/videoPages";
import { CommandPalette } from "./components/common/CommandPalette";
import type { PaletteCommand } from "./utils/commandSearch";
import { messages, type MessageKey } from "./i18n/messages";
import type {
  CompletionActionEvent,
  DownloadListItem,
  DownloadSettings,
  RestoreOutcome,
  TrafficSummary,
  TaskAction,
  TransferMetricsMap,
  UiPreferences,
} from "./types/download";
import { extractHttpUrls } from "./utils/downloadLinks";
import { displayName } from "./utils/fileKind";

import "./App.css";

type ComponentHealth = { status: "ready" | "error"; message: string | null };
type HealthCheckResponse = { core: ComponentHealth; storage: ComponentHealth; database: ComponentHealth };

type DownloadTaskEvent = {
  kind: "progress" | "updated" | "removed";
  downloadId: string;
  downloadedBytes: number;
  totalBytes: number | null;
  bytesPerSecond: number | null;
  etaSeconds: number | null;
  activeConnections: number | null;
  maxConnections: number | null;
  adaptiveReason: string | null;
  status: string;
  download: DownloadListItem | null;
};

const DOWNLOAD_TASK_EVENT = "download-task-event";
const LINK_INTAKE_EVENT = "link-intake";
const CLIPBOARD_LINKS_EVENT = "clipboard-links";
const TRAY_ACTION_EVENT = "tray-action";
const FOCUS_DOWNLOAD_EVENT = "focus-download";
const COMPLETION_ACTION_EVENT = "completion-action";

/// Statuses a late progress event may move to "downloading". A progress event
/// that arrives after a pause, cancel or completion must not revive the row.
const PROGRESS_ACCEPTING_STATUSES = new Set(["created", "probing", "queued", "retrying", "downloading"]);
const ACTIVE_STATUSES = new Set(["created", "probing", "downloading", "paused", "retrying", "finalizing"]);
const RESUMABLE_STATUSES = new Set(["paused", "retrying"]);
const ACTIVITY_LIMIT = 30;
/// More links than this, started together, run through a queue instead.
const BATCH_START_LIMIT = 3;

const TOAST_DURATION_MS: Record<ToastKind, number> = { success: 4_000, info: 5_000, error: 9_000 };

const SECTION_TITLES: Record<DownloadSection, MessageKey> = {
  all: "nav.all",
  active: "nav.active",
  queued: "nav.queued",
  completed: "nav.completed",
  failed: "nav.failed",
};

const PAGE_TITLES: Record<Exclude<WorkspacePage, "downloads">, MessageKey> = {
  linkgrabber: "nav.linkGrabber",
  categories: "nav.categories",
  queues: "nav.queues",
  stats: "nav.stats",
  settings: "nav.settings",
};

function matchesSection(section: DownloadSection, status: string): boolean {
  switch (section) {
    case "all":
      return true;
    case "active":
      return ACTIVE_STATUSES.has(status);
    case "queued":
      return status === "queued";
    case "completed":
      return status === "completed";
    case "failed":
      return status === "failed" || status === "cancelled";
  }
}

function isTypingTarget(target: EventTarget | null): boolean {
  const element = target as HTMLElement | null;
  return Boolean(
    element && (["INPUT", "TEXTAREA", "SELECT"].includes(element.tagName) || element.isContentEditable),
  );
}

type AppProps = {
  preferences: UiPreferences;
  onPreferencesChange: (preferences: UiPreferences) => void;
};

function hostOf(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return "";
  }
}

function App({ preferences, onPreferencesChange }: AppProps) {
  const { t, fmt, language } = useI18n();

  const [health, setHealth] = useState<HealthCheckResponse | null>(null);
  const [downloads, setDownloads] = useState<DownloadListItem[]>([]);
  // What happens once everything has finished; the engine clears it after
  // it has run, so it is read again whenever a completion action is heard.
  const [afterAll, setAfterAll] = useState("none");
  const refreshAfterAll = useCallback(() => {
    invoke<string>("get_after_all")
      .then(setAfterAll)
      .catch(() => {});
  }, []);
  useEffect(refreshAfterAll, [refreshAfterAll]);

  // The first-run guide; also opened again from Settings.
  const [welcomeOpen, setWelcomeOpen] = useState(false);
  useEffect(() => {
    invoke<boolean>("get_onboarding_done")
      .then((done) => {
        if (!done) setWelcomeOpen(true);
      })
      .catch(() => {});
    const reopen = () => setWelcomeOpen(true);
    window.addEventListener(SHOW_WELCOME_EVENT, reopen);
    return () => window.removeEventListener(SHOW_WELCOME_EVENT, reopen);
  }, []);
  // Links already in the list, without the quality fragment, to warn about
  // adding one twice.
  const finishedDownloads = useMemo(
    () => downloads.filter((download) => download.status.toLowerCase() === "completed"),
    [downloads],
  );
  const knownLinks = useMemo(
    () => new Set(downloads.map((download) => download.sourceUrl.split("#")[0])),
    [downloads],
  );
  const [page, setPage] = useState<WorkspacePage>("downloads");
  const [settingsInitialGroup, setSettingsInitialGroup] = useState<"general" | "downloads" | "network" | "browser" | "system">("general");
  const [section, setSection] = useState<DownloadSection>("all");
  const [sort, setSort] = useState<SortState>({ key: "date", descending: true });
  const [searchQuery, setSearchQuery] = useState("");

  const [inputMode, setInputMode] = useState<AddDownloadInputMode>("clipboard");
  const [ctrlVAutoAdd, setCtrlVAutoAdd] = useState(false);
  const [settingsSaving, setSettingsSaving] = useState(false);
  const [settingsError, setSettingsError] = useState<string | null>(null);
  const [downloadSettings, setDownloadSettings] = useState<DownloadSettings | null>(null);

  const [focusedId, setFocusedId] = useState<string | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [detailsId, setDetailsId] = useState<string | null>(null);
  const [closeDialogOpen, setCloseDialogOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(() => new Set());
  const lastSelectedIndex = useRef<number | null>(null);
  /// When each download's row last came from an engine event.
  const lastEventAt = useRef(new Map<string, number>());

  const [contextMenu, setContextMenu] = useState<{ item: DownloadListItem; x: number; y: number } | null>(null);
  const [phoneSource, setPhoneSource] = useState<string | null>(null);
  const [removeCandidates, setRemoveCandidates] = useState<DownloadListItem[]>([]);
  const [removingHistory, setRemovingHistory] = useState(false);
  const [removeHistoryError, setRemoveHistoryError] = useState<string | null>(null);
  const [refreshCandidate, setRefreshCandidate] = useState<DownloadListItem | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [url, setUrl] = useState("");
  const [queueSettingsId, setQueueSettingsId] = useState<string | null>(null);
  const duplicateLinks = useMemo(() => extractHttpUrls(url).filter((link) => knownLinks.has(link.split("#")[0]!)), [url, knownLinks]);
  const duplicateRecords = useMemo(() => downloads.filter((item) => duplicateLinks.some((link) => item.sourceUrl.split("#")[0] === link.split("#")[0])), [downloads, duplicateLinks]);
  const [addError, setAddError] = useState<string | null>(null);
  const [creatingTasks, setCreatingTasks] = useState(false);

  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextToastId = useRef(1);
  const [completionAction, setCompletionAction] = useState<CompletionActionEvent | null>(null);
  const [linkIntake, setLinkIntake] = useState<{ id: number; urls: string[] } | null>(null);

  const [liveMetrics, setLiveMetrics] = useState<TransferMetricsMap>({});
  const [nowSeconds, setNowSeconds] = useState(() => Math.floor(Date.now() / 1000));
  const startingTaskIds = useRef(new Set<string>());

  // Per-download activity seen while the window is open: status changes and
  // the engine's own explanations of its connection decisions.
  const [activity, setActivity] = useState<Record<string, ActivityEntry[]>>({});
  const knownStatus = useRef(new Map<string, string>());
  const knownReason = useRef(new Map<string, string>());
  const downloadsRef = useRef<DownloadListItem[]>([]);

  const recordActivity = useCallback((id: string, entry: ActivityEntry) => {
    setActivity((current) => {
      const list = current[id] ?? [];
      return { ...current, [id]: [...list, entry].slice(-ACTIVITY_LIMIT) };
    });
  }, []);

  const noteStatus = useCallback(
    (id: string, status: string) => {
      const previous = knownStatus.current.get(id);
      knownStatus.current.set(id, status);
      if (previous !== undefined && previous !== status) {
        recordActivity(id, { at: Date.now(), kind: "status", status });
      }
    },
    [recordActivity],
  );

  // ---- feedback -----------------------------------------------------------

  const dismissToast = useCallback((id: number) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  /// Feedback that does not belong to an open dialog. Identical messages
  /// collapse so a failing bulk action cannot flood the screen.
  const translateRef = useRef(t);
  translateRef.current = t;
  const notify = useCallback(
    (kind: ToastKind, raw: string) => {
      const message = kind === "error" ? friendlyError(raw, translateRef.current) : raw;
      const id = nextToastId.current++;
      setToasts((current) => [...current.filter((toast) => toast.message !== message).slice(-3), { id, kind, message }]);
      window.setTimeout(() => dismissToast(id), TOAST_DURATION_MS[kind]);
    },
    [dismissToast],
  );
  const reportError = useCallback((message: string) => notify("error", message), [notify]);
  const reportSaved = useCallback((message: string) => notify("success", message), [notify]);

  // A restore chosen before the last restart reports how it went, once.
  useEffect(() => {
    invoke<RestoreOutcome | null>("take_restore_outcome")
      .then((outcome) => {
        if (!outcome) return;
        if (outcome.restored) notify("success", t("backup.restored"));
        else notify("error", t("backup.refused", { reason: outcome.reason ?? "" }));
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ---- engine state -------------------------------------------------------

  const refreshDownloads = useCallback(async () => {
    const items = await invoke<DownloadListItem[]>("list_downloads");
    for (const item of items) knownStatus.current.set(item.id, item.status.toLowerCase());
    setDownloads(items);
  }, []);

  const upsertDownloads = useCallback(
    (records: DownloadListItem[]) => {
      for (const record of records) noteStatus(record.id, record.status.toLowerCase());
      setDownloads((current) => {
        const next = new Map(current.map((item) => [item.id, item]));
        for (const record of records) next.set(record.id, record);
        return [...next.values()].sort(
          (left, right) => right.createdAt - left.createdAt || left.id.localeCompare(right.id),
        );
      });
    },
    [noteStatus],
  );

  const updateDownloadProgress = useCallback(
    (
      downloadId: string,
      downloadedBytes: number,
      totalBytes: number | null,
      bytesPerSecond: number | null = null,
      etaSeconds: number | null = null,
      activeConnections: number | null = null,
      maxConnections: number | null = null,
      adaptiveReason: string | null = null,
    ) => {
      const known = downloadsRef.current.find((item) => item.id === downloadId);
      if (known && PROGRESS_ACCEPTING_STATUSES.has(known.status.toLowerCase())) {
        noteStatus(downloadId, "downloading");
        if (adaptiveReason && knownReason.current.get(downloadId) !== adaptiveReason) {
          knownReason.current.set(downloadId, adaptiveReason);
          recordActivity(downloadId, {
            at: Date.now(),
            kind: "engine",
            text: engineReasonText(adaptiveReason, latestT.current) ?? adaptiveReason,
          });
        }
      }

      setDownloads((current) => {
        const index = current.findIndex((item) => item.id === downloadId);
        if (index < 0) return current;
        const item = current[index];
        if (!PROGRESS_ACCEPTING_STATUSES.has(item.status.toLowerCase())) return current;
        // Replace only the row that moved so every other row keeps its
        // identity and memoised rows skip rendering.
        const next = current.slice();
        next[index] = { ...item, downloadedBytes, totalBytes: totalBytes ?? item.totalBytes, status: "downloading" };
        return next;
      });

      setLiveMetrics((current) => ({
        ...current,
        [downloadId]: { bytesPerSecond, etaSeconds, activeConnections, maxConnections, adaptiveReason },
      }));
    },
    [noteStatus, recordActivity],
  );

  /// A task that stopped moving loses its live rate instead of freezing it.
  const clearLiveMetrics = useCallback((downloadId: string) => {
    setLiveMetrics((current) => {
      if (!(downloadId in current)) return current;
      const next = { ...current };
      delete next[downloadId];
      return next;
    });
  }, []);

  // Set further down, once everything it uses exists.
  const applyUpdatedRecord = useRef<(record: DownloadListItem) => void>(() => undefined);
  const onQueueTaskUpdated = useCallback(
    (record: DownloadListItem) => applyUpdatedRecord.current(record),
    [],
  );
  const {
    queues,
    refreshQueues,
    createQueue,
    startQueue,
    stopQueue,
    setQueueEnabled,
    setQueueLimits,
    reorderQueue,
    moveQueuedDownload,
    removeFromQueue,
  } = useQueues({
    upsertDownloads,
    updateDownloadProgress,
    clearLiveMetrics,
    refreshDownloads,
    onTaskUpdated: onQueueTaskUpdated,
    defaultQueueName: t("queue.defaultName"),
  });

  const [quickQueueId, setQuickQueueId] = useState("default");
  const [quickQueueBusy, setQuickQueueBusy] = useState(false);
  const quickQueuePending = useRef(false);
  const quickQueue = queues.find((queue) => queue.id === quickQueueId) ?? queues[0];

  async function toggleQuickQueue() {
    if (!quickQueue || !quickQueue.enabled || quickQueuePending.current || !allReady) return;
    quickQueuePending.current = true;
    setQuickQueueBusy(true);
    try {
      await runQueueAction(() => quickQueue.state === "running" ? stopQueue(quickQueue.id) : startQueue(quickQueue.id));
    } finally {
      quickQueuePending.current = false;
      setQuickQueueBusy(false);
    }
  }

  // The usage chip follows traffic without being a live counter: a refresh
  // every 20 seconds, and whenever the downloads page comes back into view.
  const [traffic, setTraffic] = useState<TrafficSummary | null>(null);
  useEffect(() => {
    if (page !== "downloads") return;
    let cancelled = false;
    const load = () =>
      invoke<TrafficSummary>("get_traffic_summary")
        .then((summary) => {
          if (!cancelled) setTraffic(summary);
        })
        .catch(() => {});
    void load();
    const timer = window.setInterval(() => void load(), 20_000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [page]);

  // The list also changes from outside this window (the browser extension, the command line, another
  // window), so look again every few seconds and whenever the window comes back. Ctrl+R and F5 do the
  // same instead of reloading the page and losing what is open.
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === "visible") void refreshDownloads().catch(() => undefined);
    };
    const timer = window.setInterval(refresh, 4000);
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "F5" || ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "r")) {
        event.preventDefault();
        refresh();
      }
    };
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("keydown", onKey);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("keydown", onKey);
    };
  }, [refreshDownloads]);

  useEffect(() => {
    void Promise.all([
      invoke<HealthCheckResponse>("health_check").then(setHealth),
      refreshDownloads(),
      invoke<AddDownloadInputMode>("get_add_download_input_mode").then(setInputMode),
      invoke<DownloadSettings>("get_download_settings").then(setDownloadSettings),
      refreshQueues(),
    ]).catch((reason) => notify("error", t("toast.couldNotLoad", { reason: String(reason) })));
    // Loading happens once; the language only affects the error text.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Engine events go to the whole window, so transfers this session did not
  // start (a queue resumed at launch, a browser handoff) still update the list.
  const latestT = useRef(t);
  latestT.current = t;
  const latestLanguage = useRef(language);
  latestLanguage.current = language;
  // A row the engine changed, from a single download or a queue: announce
  // how it ended and show it. Kept in a ref so listeners never go stale.
  applyUpdatedRecord.current = (record) => {
    const status = record.status.toLowerCase();
    const name = displayName(record);
    if (status === "completed") {
      notify("success", latestT.current("toast.completed", { name }));
    } else if (status === "failed") {
      notify(
        "error",
        record.errorMessage
          ? latestT.current("toast.failedWithReason", {
              name,
              reason:
                noticeText(record.errorCode, record.errorMessage, latestT.current, latestLanguage.current) ??
                record.errorMessage,
            })
          : latestT.current("toast.failed", { name }),
      );
    }
    clearLiveMetrics(record.id);
    lastEventAt.current.set(record.id, performance.now());
    upsertDownloads([record]);
  };
  useEffect(() => {
    const subscription = listen<DownloadTaskEvent>(DOWNLOAD_TASK_EVENT, ({ payload }) => {
      if (payload.kind === "removed") {
        clearLiveMetrics(payload.downloadId);
        setDownloads((current) => current.filter((item) => item.id !== payload.downloadId));
        return;
      }
      if (payload.kind === "updated" && payload.download) {
        applyUpdatedRecord.current(payload.download);
        return;
      }
      updateDownloadProgress(
        payload.downloadId,
        payload.downloadedBytes,
        payload.totalBytes,
        payload.bytesPerSecond,
        payload.etaSeconds,
        payload.activeConnections,
        payload.maxConnections,
        payload.adaptiveReason,
      );
    });
    return () => void subscription.then((unlisten) => unlisten());
  }, [upsertDownloads, updateDownloadProgress, clearLiveMetrics, notify]);

  // A finished queue can schedule sleep, shutdown or closing the app.
  useEffect(() => {
    const subscription = listen<CompletionActionEvent>(COMPLETION_ACTION_EVENT, ({ payload }) => {
      refreshAfterAll();
      if (payload.state === "pending") {
        setCompletionAction(payload);
        return;
      }
      setCompletionAction((current) => (current && current.id === payload.id ? null : current));
      if (payload.state === "skipped" && payload.message) notify("info", payload.message);
      else if (payload.state === "cancelled") notify("info", latestT.current("toast.cancelledAction"));
    });
    return () => void subscription.then((unlisten) => unlisten());
  }, [notify]);

  // Links from the browser's "Send selected links" open in LinkGrabber.
  useEffect(() => {
    async function collectIntake() {
      try {
        const urls = await invoke<string[]>("take_pending_link_intake");
        if (urls.length === 0) return;
        // A video page sent from the browser opens the Add dialog, where its
        // quality can be chosen; other links go to LinkGrabber for review.
        if (urls.length <= 20 && urls.every((link) => isVideoPage(link))) {
          if (modalOpenRef.current) {
            setUrl((current) => [...new Set([...extractHttpUrls(current), ...urls])].join("\n"));
            return;
          }
          setAddError(null);
          setUrl(urls.join("\n"));
          setModalOpen(true);
          return;
        }
        setLinkIntake((current) => ({ id: (current?.id ?? 0) + 1, urls }));
        setPage("linkgrabber");
      } catch (reason) {
        console.warn("Could not collect browser links:", reason);
      }
    }
    void collectIntake();
    const subscription = listen(LINK_INTAKE_EVENT, () => void collectIntake());
    return () => void subscription.then((unlisten) => unlisten());
  }, []);

  // "Show in Ratatosk" in a small download window: open that download.
  useEffect(() => {
    const subscription = listen<string>(FOCUS_DOWNLOAD_EVENT, ({ payload }) => {
      setPage("downloads");
      setSection("all");
      setFocusedId(payload);
      setDetailsId(payload);
      setSelectedIds(new Set([payload]));
      setDetailsOpen(true);
    });
    return () => void subscription.then((unlisten) => unlisten());
  }, []);

  // The tray menu's "Add link" and "Resume all".
  const trayActions = useRef<(action: string) => void>(() => undefined);
  trayActions.current = (action) => {
    if (action === "add" && !overlayOpen) void openAddDownload();
    else if (action === "resume-all") void resumeAll();
  };
  useEffect(() => {
    const subscription = listen<string>(TRAY_ACTION_EVENT, ({ payload }) => trayActions.current(payload));
    return () => void subscription.then((unlisten) => unlisten());
  }, []);

  // A download link copied anywhere opens the Add dialog with it filled in;
  // links copied while the dialog is open are added to what it holds.
  const modalOpenRef = useRef(false);
  modalOpenRef.current = modalOpen;
  useEffect(() => {
    const subscription = listen<string[]>(CLIPBOARD_LINKS_EVENT, ({ payload }) => {
      if (!payload.length) return;
      if (modalOpenRef.current) {
        setUrl((current) => [...new Set([...extractHttpUrls(current), ...payload])].join("\n"));
        return;
      }
      setAddError(null);
      setUrl(payload.join("\n"));
      setModalOpen(true);
    });
    return () => void subscription.then((unlisten) => unlisten());
  }, []);

  const hasPendingRetry = downloads.some((item) => item.status.toLowerCase() === "retrying" && item.retryAt !== null);
  useEffect(() => {
    if (!hasPendingRetry) return;
    setNowSeconds(Math.floor(Date.now() / 1000));
    const timer = window.setInterval(() => setNowSeconds(Math.floor(Date.now() / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [hasPendingRetry]);

  // ---- derived views ------------------------------------------------------

  downloadsRef.current = downloads;

  const allReady =
    health?.core.status === "ready" && health?.storage.status === "ready" && health?.database.status === "ready";
  const engineState = allReady ? "ready" : health ? "down" : "checking";

  const counts = useMemo<SidebarCounts>(() => {
    const result: SidebarCounts = { all: downloads.length, active: 0, queued: 0, completed: 0, failed: 0 };
    for (const item of downloads) {
      const status = item.status.toLowerCase();
      for (const key of ["active", "queued", "completed", "failed"] as const) {
        if (matchesSection(key, status)) result[key] += 1;
      }
    }
    return result;
  }, [downloads]);

  // What actually came over the network today, the same figure the traffic
  // chip and Statistics show; finished files only until that is known.
  const bytesToday = useMemo(() => {
    if (traffic) return traffic.todayDomesticBytes + traffic.todayInternationalBytes;
    const midnight = new Date();
    midnight.setHours(0, 0, 0, 0);
    const since = midnight.getTime() / 1000;
    return downloads.reduce(
      (sum, item) =>
        sum +
        (item.status.toLowerCase() === "completed" && (item.completedAt ?? 0) >= since
          ? item.totalBytes ?? item.downloadedBytes
          : 0),
      0,
    );
  }, [downloads, traffic]);

  const visibleDownloads = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const filtered = downloads.filter((item) => {
      if (!matchesSection(section, item.status.toLowerCase())) return false;
      if (!query) return true;
      return [item.filename, item.sourceUrl, item.resolvedUrl, item.destinationPath, item.mimeType]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(query);
    });

    const progress = (item: DownloadListItem) =>
      item.totalBytes ? item.downloadedBytes / item.totalBytes : item.status.toLowerCase() === "completed" ? 1 : 0;
    const compare: Record<SortKey, (a: DownloadListItem, b: DownloadListItem) => number> = {
      added: (a, b) => a.createdAt - b.createdAt,
      date: (a, b) => downloadDate(a) - downloadDate(b),
      name: (a, b) => displayName(a).localeCompare(displayName(b), language),
      progress: (a, b) => progress(a) - progress(b),
      speed: (a, b) => (liveMetrics[a.id]?.bytesPerSecond ?? -1) - (liveMetrics[b.id]?.bytesPerSecond ?? -1),
      size: (a, b) => (a.totalBytes ?? 0) - (b.totalBytes ?? 0),
    };
    const direction = sort.descending ? -1 : 1;
    return filtered.sort((a, b) => direction * compare[sort.key](a, b) || a.id.localeCompare(b.id));
    // Speed sorting re-orders live; everything else only when data changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [downloads, section, searchQuery, sort, language, sort.key === "speed" ? liveMetrics : null]);

  const queueNames = useMemo(() => new Map(queues.map((queue) => [queue.id, queue.name])), [queues]);
  const history = useThroughputHistory(downloads, liveMetrics);

  const throughput = useMemo(() => {
    let bytesPerSecond = 0;
    let active = 0;
    let remainingBytes = 0;
    let unknownRemaining = false;
    for (const item of downloads) {
      if (item.status.toLowerCase() !== "downloading") continue;
      active += 1;
      bytesPerSecond += liveMetrics[item.id]?.bytesPerSecond ?? 0;
      if (item.totalBytes) remainingBytes += Math.max(0, item.totalBytes - item.downloadedBytes);
      else unknownRemaining = true;
    }
    const eta = active && bytesPerSecond > 0 && !unknownRemaining ? remainingBytes / bytesPerSecond : null;
    return { bytesPerSecond, active, eta };
  }, [downloads, liveMetrics]);

  const resumableCount = downloads.filter((item) => RESUMABLE_STATUSES.has(item.status.toLowerCase())).length;
  const focusedDownload = detailsOpen ? downloads.find((item) => item.id === detailsId) ?? null : null;
  const selectedDownloads = useMemo(
    () => downloads.filter((item) => selectedIds.has(item.id)),
    [downloads, selectedIds],
  );

  // ---- tray ---------------------------------------------------------------

  const trayTooltip =
    throughput.active > 0
      ? t("tray.active", {
          speed: fmt.rate(throughput.bytesPerSecond) ?? "",
          count: fmt.number(throughput.active),
        })
      : t("tray.idle");
  const lastTrayLanguage = useRef<string | null>(null);
  useEffect(() => {
    const timer = window.setTimeout(() => {
      const labels =
        lastTrayLanguage.current === language
          ? null
          : {
              show: t("tray.show"),
              add: t("tray.add"),
              resumeAll: t("tray.resumeAll"),
              pauseAll: t("tray.pauseAll"),
              quit: t("tray.quit"),
            };
      lastTrayLanguage.current = language;
      void invoke("set_tray_status", { tooltip: trayTooltip, labels }).catch(() => {});
    }, 1500);
    return () => window.clearTimeout(timer);
  }, [trayTooltip, language, t]);

  // ---- task actions -------------------------------------------------------

  /// A command answers with the row as it was when the command ran. A
  /// transfer can finish or fail before that answer arrives (an event
  /// published the newer row), and the answer must not overwrite it.
  async function applyCommandResult(id: string, pending: Promise<DownloadListItem>) {
    const sentAt = performance.now();
    const record = await pending;
    if ((lastEventAt.current.get(id) ?? 0) < sentAt) upsertDownloads([record]);
  }

  async function startPersistedTask(id: string) {
    if (startingTaskIds.current.has(id)) return;
    startingTaskIds.current.add(id);
    try {
      await applyCommandResult(id, invoke<DownloadListItem>("start_download", { id }));
    } catch (reason) {
      notify("error", t("toast.startFailed", { reason: String(reason) }));
      await refreshDownloads().catch(() => undefined);
    } finally {
      startingTaskIds.current.delete(id);
    }
  }

  /// Every control goes straight to Rust, which owns the lifecycle and
  /// refuses anything its state machine does not allow.
  async function runTaskAction(item: DownloadListItem, action: TaskAction) {
    setContextMenu(null);
    try {
      switch (action) {
        case "start":
        case "retry":
          await startPersistedTask(item.id);
          break;
        case "resume":
          await applyCommandResult(item.id, invoke<DownloadListItem>("resume_download", { id: item.id }));
          break;
        case "restart":
          await applyCommandResult(item.id, invoke<DownloadListItem>("restart_download", { id: item.id }));
          break;
        case "pause":
          await invoke<DownloadListItem>("pause_download", { id: item.id });
          break;
        case "cancel":
          await applyCommandResult(item.id, invoke<DownloadListItem>("cancel_download", { id: item.id }));
          break;
      }
    } catch (reason) {
      notify(
        "error",
        t("toast.couldNot", {
          action: t(`action.${action}` as MessageKey),
          name: displayName(item),
          reason: String(reason),
        }),
      );
      await refreshDownloads().catch(() => undefined);
    }
  }

  async function runBulkAction(action: BulkAction) {
    // Removing asks first, and can delete the files too.
    if (action === "remove") {
      setRemoveCandidates(selectedDownloads);
      return;
    }
    const failures: string[] = [];
    for (const item of selectedDownloads) {
      try {
        switch (action) {
          case "start":
          case "retry":
            await startPersistedTask(item.id);
            break;
          case "pause":
            await invoke("pause_download", { id: item.id });
            break;
          case "resume":
            await invoke("resume_download", { id: item.id });
            break;
          case "cancel":
            await invoke("cancel_download", { id: item.id });
            break;
        }
      } catch (reason) {
        failures.push(String(reason));
      }
    }
    if (failures.length) notify("error", t("toast.bulkFailed", { reason: failures[0] }));
    await refreshDownloads().catch(() => undefined);
    clearSelection();
  }

  async function runBulkQueue(queueId: string) {
    for (const item of selectedDownloads) {
      try {
        if (item.queueId) await moveQueuedDownload(item.id, queueId);
        else await invoke("enqueue_download_task", { id: item.id, queueId, priority: null });
      } catch (reason) {
        notify("error", t("toast.queueFailed", { reason: String(reason) }));
      }
    }
    await refreshDownloads().catch(() => undefined);
    clearSelection();
  }

  async function pauseAll() {
    try {
      const count = await invoke<number>("pause_all_downloads");
      if (count > 0) notify("info", t("toast.pausedAll", { count: fmt.number(count) }));
    } catch (reason) {
      notify("error", String(reason));
    }
  }

  async function resumeAll() {
    for (const item of downloads) {
      if (!RESUMABLE_STATUSES.has(item.status.toLowerCase())) continue;
      try {
        await applyCommandResult(item.id, invoke<DownloadListItem>("resume_download", { id: item.id }));
      } catch (reason) {
        notify("error", t("toast.bulkFailed", { reason: String(reason) }));
      }
    }
  }

  async function setSpeedLimit(limit: number | null) {
    try {
      setDownloadSettings(await invoke<DownloadSettings>("set_global_speed_limit", { bytesPerSecond: limit }));
    } catch (reason) {
      notify("error", String(reason));
    }
  }

  async function submitRefreshedLink(item: DownloadListItem, sourceUrl: string) {
    try {
      upsertDownloads([await invoke<DownloadListItem>("refresh_download_source", { id: item.id, sourceUrl })]);
      setRefreshCandidate(null);
    } catch (reason) {
      await refreshDownloads().catch(() => undefined);
      throw t("toast.refreshFailed", { reason: String(reason) });
    }
  }

  async function runQueueAction(action: () => Promise<unknown>) {
    try {
      await action();
    } catch (reason) {
      notify("error", t("toast.queueFailed", { reason: String(reason) }));
      await refreshDownloads().catch(() => undefined);
    }
  }

  async function assignToQueue(item: DownloadListItem, queueId: string) {
    await runQueueAction(() =>
      item.queueId
        ? moveQueuedDownload(item.id, queueId)
        : invoke<DownloadListItem>("enqueue_download_task", { id: item.id, queueId, priority: null }).then(
            (record) => upsertDownloads([record]),
          ),
    );
  }

  // ---- add download -------------------------------------------------------

  async function createDownloadTasks(
    action: AddDownloadAction,
    inputValue = url,
    folder: string | null = null,
    duplicateChoice: DuplicateChoice = "single-copy",
  ) {
    // LinkGrabber submits without the dialog, so its errors need a toast.
    const report = modalOpen ? setAddError : (message: string) => notify("error", message);
    const detectedLinks = extractHttpUrls(inputValue);
    if (detectedLinks.length === 0) return report(t("toast.noLinks"));
    const links = duplicateChoice === "new-only"
      ? detectedLinks.filter((link) => !knownLinks.has(link.split("#")[0]!))
      : detectedLinks;
    if (links.length === 0) {
      setModalOpen(false);
      setUrl("");
      notify("info", t("add.duplicateNoneNew"));
      return;
    }
    if (!allReady) return report(t("toast.engineNotReady"));

    setCreatingTasks(true);
    setAddError(null);
    const failedLinks: string[] = [];
    const created: DownloadListItem[] = [];

    try {
      let targetQueueId: string | null = action.kind === "queue" ? action.queueId : null;
      if (action.kind === "create-queue") {
        const queue = await createQueue({
          name: action.queueName,
          maxConcurrent: 1,
          maxConcurrentPerHost: 1,
          defaultPriority: "normal",
        });
        targetQueueId = queue.id;
      }
      // Many links started at once (a whole playlist, say) would all download
      // side by side; they go through a queue that runs a few at a time.
      const throughQueue = action.kind === "start-now" && links.length > BATCH_START_LIMIT;
      if (throughQueue) {
        const name = t("add.batchQueueName");
        // Found by its name in either language, so switching language does
        // not make a second one.
        const names = new Set([name, messages.en["add.batchQueueName"], messages.fa["add.batchQueueName"]]);
        const existing = queues.find((queue) => names.has(queue.name));
        targetQueueId =
          existing?.id ??
          (
            await createQueue({
              name,
              maxConcurrent: 1,
              maxConcurrentPerHost: 1,
              defaultPriority: "normal",
            })
          ).id;
      }

      for (const link of links) {
        let task: DownloadListItem;
        try {
          task = await invoke<DownloadListItem>("create_download_task", {
            url: link,
            directory: folder,
          });
        } catch (reason) {
          console.error("Task creation failed:", reason);
          failedLinks.push(link);
          continue;
        }
        if (targetQueueId) {
          try {
            task = await invoke<DownloadListItem>("enqueue_download_task", {
              id: task.id,
              queueId: targetQueueId,
              priority: null,
            });
          } catch {
            report(t("toast.queueAssignFailed"));
          }
        }
        created.push(task);
        upsertDownloads([task]);
      }

      if (created.length > 0) {
        setUrl("");
        setModalOpen(false);
        setPage("downloads");
      }
      if (failedLinks.length > 0) {
        setUrl(failedLinks.join("\n"));
        report(
          t("toast.someNotCreated", {
            failed: fmt.number(failedLinks.length),
            total: fmt.number(links.length),
          }),
        );
      }
      if (throughQueue && targetQueueId && created.length > 0) {
        try {
          await startQueue(targetQueueId);
          notify("info", t("toast.batchQueued", { count: fmt.number(created.length) }));
        } catch (reason) {
          notify("error", t("toast.queueFailed", { reason: String(reason) }));
        }
      } else if (action.kind === "start-now") {
        for (const task of created) void startPersistedTask(task.id);
      }
    } catch (reason) {
      report(String(reason));
    } finally {
      setCreatingTasks(false);
    }
  }

  async function openAddDownload() {
    setAddError(null);
    if (inputMode === "clipboard") {
      try {
        const clipboard = (await invoke<string[]>("read_clipboard_links")).join("\n");
        setUrl(clipboard);
      } catch {
        setUrl("");
      }
    } else {
      setUrl("");
    }
    setModalOpen(true);
  }

  useEffect(() => {
    let current = true;
    void invoke<boolean>("get_ctrl_v_auto_add").then((enabled) => { if (current) setCtrlVAutoAdd(enabled); }).catch(() => {});
    return () => { current = false; };
  }, []);

  const createDownloadTasksRef = useRef(createDownloadTasks);
  createDownloadTasksRef.current = createDownloadTasks;

  useEffect(() => {
    if (!ctrlVAutoAdd) return;
    const handlePasteShortcut = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== "v" || isTypingTarget(event.target) || modalOpen || welcomeOpen || creatingTasks) return;
      event.preventDefault();
      void invoke<string[]>("read_clipboard_links").then((links) => {
        if (links.length) return createDownloadTasksRef.current({ kind: "start-now" }, links.join("\n"));
        notify("info", t("toast.noLinks"));
      }).catch((reason) => notify("error", String(reason)));
    };
    window.addEventListener("keydown", handlePasteShortcut, true);
    return () => window.removeEventListener("keydown", handlePasteShortcut, true);
  }, [ctrlVAutoAdd, modalOpen, welcomeOpen, creatingTasks, t]);

  // ---- selection ----------------------------------------------------------

  function clearSelection() {
    setSelectedIds(new Set());
    lastSelectedIndex.current = null;
  }

  function selectDownload(item: DownloadListItem, index: number, event: SyntheticEvent) {
    const pointer = event as ReactMouseEvent;
    const keyboard = event as ReactKeyboardEvent;
    const additive = pointer.ctrlKey || pointer.metaKey || keyboard.ctrlKey || keyboard.metaKey;
    const range = pointer.shiftKey || keyboard.shiftKey;
    const previous = lastSelectedIndex.current;

    setFocusedId(item.id);
    lastSelectedIndex.current = index;
    setSelectedIds((current) => {
      if (range && previous !== null) {
        const [from, to] = [Math.min(previous, index), Math.max(previous, index)];
        return new Set(visibleDownloads.slice(from, to + 1).map((download) => download.id));
      }
      if (additive) {
        const next = new Set(current);
        if (next.has(item.id)) next.delete(item.id);
        else next.add(item.id);
        return next;
      }
      return new Set([item.id]);
    });
  }

  function moveFocus(step: number, extend: boolean) {
    if (visibleDownloads.length === 0) return;
    const current = visibleDownloads.findIndex((item) => item.id === focusedId);
    const index = Math.max(0, Math.min(visibleDownloads.length - 1, current < 0 ? 0 : current + step));
    const item = visibleDownloads[index];
    setFocusedId(item.id);
    if (extend && lastSelectedIndex.current !== null) {
      const [from, to] = [Math.min(lastSelectedIndex.current, index), Math.max(lastSelectedIndex.current, index)];
      setSelectedIds(new Set(visibleDownloads.slice(from, to + 1).map((download) => download.id)));
    } else {
      lastSelectedIndex.current = index;
      setSelectedIds(new Set([item.id]));
    }
  }

  // Stable handlers for the memoised rows; they read this render's logic.
  const rowHandlers = useRef({
    select: selectDownload,
    action: (item: DownloadListItem, action: TaskAction) => void runTaskAction(item, action),
    contextMenu: (item: DownloadListItem, x: number, y: number) => setContextMenu({ item, x, y }),
  });
  rowHandlers.current = {
    select: selectDownload,
    action: (item, action) => void runTaskAction(item, action),
    contextMenu: (item, x, y) => setContextMenu({ item, x, y }),
  };
  const handleRowSelect = useCallback(
    (item: DownloadListItem, index: number, event: SyntheticEvent) => rowHandlers.current.select(item, index, event),
    [],
  );
  const handleRowDetails = useCallback((item: DownloadListItem) => {
    setFocusedId(item.id);
    setDetailsId(item.id);
    setSelectedIds((current) => current.has(item.id) ? current : new Set([item.id]));
    lastSelectedIndex.current = null;
    setDetailsOpen(true);
  }, []);
  const handleRowAction = useCallback(
    (item: DownloadListItem, action: TaskAction) => rowHandlers.current.action(item, action),
    [],
  );
  const handleOpenFile = useCallback(
    (item: DownloadListItem) =>
      void invoke("open_download_file", { id: item.id }).catch((reason) =>
        reportError(t("context.openFailed", { reason: String(reason) })),
      ),
    [reportError, t],
  );
  const handleShowInFolder = useCallback(
    (item: DownloadListItem) =>
      void invoke("reveal_download_file", { id: item.id }).catch((reason) =>
        reportError(t("context.revealFailed", { reason: String(reason) })),
      ),
    [reportError, t],
  );
  const handleRowContextMenu = useCallback(
    (item: DownloadListItem, x: number, y: number) => rowHandlers.current.contextMenu(item, x, y),
    [],
  );

  // ---- command palette ----------------------------------------------------

  const paletteCommands: PaletteCommand[] = (() => {
    const commands: PaletteCommand[] = [
      { id: "add", group: "action", label: t("nav.addLink"), hint: "Ctrl+N", keywords: "add new link url download افزودن", run: () => void openAddDownload() },
      { id: "pause-all", group: "action", label: t("band.pauseAll"), keywords: "pause all stop توقف", run: () => void pauseAll() },
      { id: "resume-all", group: "action", label: t("band.resumeAll"), keywords: "resume all continue start ادامه", run: () => void resumeAll() },
      { id: "limit-none", group: "action", label: t("palette.limitNone"), keywords: "speed limit unlimited سرعت", run: () => void setSpeedLimit(null) },
      { id: "limit-1m", group: "action", label: t("palette.limitTo", { rate: fmt.rate(1024 * 1024) ?? "" }), keywords: "speed limit 1 mb سرعت", run: () => void setSpeedLimit(1024 * 1024) },
      { id: "limit-5m", group: "action", label: t("palette.limitTo", { rate: fmt.rate(5 * 1024 * 1024) ?? "" }), keywords: "speed limit 5 mb سرعت", run: () => void setSpeedLimit(5 * 1024 * 1024) },
      {
        id: "language",
        group: "action",
        label: preferences.language === "fa" ? "Switch to English" : "تغییر زبان به فارسی",
        keywords: "language english persian farsi زبان",
        run: () => onPreferencesChange({ ...preferences, language: preferences.language === "fa" ? "en" : "fa" }),
      },
      {
        id: "theme",
        group: "action",
        label: t("palette.theme"),
        keywords: "theme dark light mode تم تیره روشن",
        run: () =>
          onPreferencesChange({
            ...preferences,
            ...nextAppearance(preferences),
          }),
      },
      { id: "go-downloads", group: "go", label: t("nav.all"), keywords: "downloads list دانلودها", run: () => goToSection("all") },
      { id: "go-active", group: "go", label: t("nav.active"), keywords: "active downloading", run: () => goToSection("active") },
      { id: "go-failed", group: "go", label: t("nav.failed"), keywords: "failed errors attention", run: () => goToSection("failed") },
      { id: "go-grabber", group: "go", label: t("nav.linkGrabber"), keywords: "link grabber collect", run: () => goToPage("linkgrabber") },
      { id: "go-queues", group: "go", label: t("nav.queues"), keywords: "queues schedule", run: () => goToPage("queues") },
      { id: "go-categories", group: "go", label: t("nav.categories"), keywords: "categories folders", run: () => goToPage("categories") },
      { id: "go-stats", group: "go", label: t("nav.stats"), keywords: "statistics stats chart traffic آمار", run: () => goToPage("stats") },
      { id: "go-settings", group: "go", label: t("nav.settings"), hint: "Ctrl+,", keywords: "settings preferences options proxy quota", run: () => goToPage("settings") },
      { id: "quit", group: "action", label: t("close.quit"), keywords: "quit exit close خروج بستن", run: () => void invoke("request_close_confirmation").catch((reason) => notify("error", String(reason))) },
    ];
    for (const item of downloads.slice(0, 500)) {
      commands.push({
        id: `download-${item.id}`,
        group: "download",
        label: displayName(item),
        hint: t(`status.${item.status.toLowerCase()}` as MessageKey),
        keywords: hostOf(item.sourceUrl),
        run: () => {
          goToSection("all");
          setFocusedId(item.id);
          setDetailsId(item.id);
          setSelectedIds(new Set([item.id]));
          setDetailsOpen(true);
        },
      });
    }
    return commands;
  })();

  // ---- keyboard -----------------------------------------------------------

  const overlayOpen =
    closeDialogOpen ||
    modalOpen ||
    paletteOpen ||
    welcomeOpen ||
    Boolean(contextMenu) ||
    phoneSource !== null ||
    queueSettingsId !== null ||
    removeCandidates.length > 0 ||
    Boolean(refreshCandidate);
  const keyboard = useRef<(event: KeyboardEvent) => void>(() => {});
  keyboard.current = (event: KeyboardEvent) => {
    const control = event.ctrlKey || event.metaKey;

    // Shortcuts go by the key's place, so they work with a Persian layout too.
    const code = event.code;
    if (control && (code === "KeyK" || (event.shiftKey && code === "KeyP"))) {
      event.preventDefault();
      if (phoneSource !== null) return;
      setPaletteOpen((open) => !open);
      return;
    }
    if (control && code === "KeyN") {
      event.preventDefault();
      if (!overlayOpen) void openAddDownload();
      return;
    }
    // Leaving the page behind an open dialog would strand the dialog.
    if (control && (code === "Comma" || code === "KeyF") && overlayOpen) return;
    if (control && code === "Comma") {
      event.preventDefault();
      goToPage("settings");
      return;
    }
    if (control && code === "KeyF") {
      event.preventDefault();
      setPage("downloads");
      window.setTimeout(() => document.getElementById("download-search")?.focus(), 0);
      return;
    }
    if (overlayOpen || isTypingTarget(event.target)) return;
    if (control && event.shiftKey && code === "KeyQ") {
      event.preventDefault();
      void toggleQuickQueue();
      return;
    }
    if (page !== "downloads") return;

    if (control && code === "KeyA") {
      event.preventDefault();
      setSelectedIds(new Set(visibleDownloads.map((item) => item.id)));
    } else if (event.key === "Escape") {
      if (selectedIds.size > 1) clearSelection();
      else setDetailsOpen(false);
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      moveFocus(event.key === "ArrowDown" ? 1 : -1, event.shiftKey);
    } else if (
      event.key === " " &&
      selectedDownloads.length > 0 &&
      (event.target as HTMLElement | null)?.tagName !== "BUTTON"
    ) {
      event.preventDefault();
      for (const item of selectedDownloads) {
        const status = item.status.toLowerCase();
        if (status === "downloading" || status === "probing") void runTaskAction(item, "pause");
        else if (status === "paused" || status === "retrying") void runTaskAction(item, "resume");
        else if (status === "created") void runTaskAction(item, "start");
      }
    } else if (event.key === "Delete" && selectedDownloads.length > 0) {
      event.preventDefault();
      setRemoveCandidates(selectedDownloads);
    }
  };
  useEffect(() => {
    const handler = (event: KeyboardEvent) => keyboard.current(event);
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  // ---- settings -----------------------------------------------------------

  async function changeInputMode(mode: AddDownloadInputMode) {
    if (mode === inputMode || settingsSaving) return;
    setSettingsSaving(true);
    setSettingsError(null);
    try {
      await invoke<void>("set_add_download_input_mode", { mode });
      setInputMode(mode);
    } catch (reason) {
      setSettingsError(String(reason));
    } finally {
      setSettingsSaving(false);
    }
  }

  async function confirmRemove(deleteFile: boolean) {
    if (removeCandidates.length === 0) return;
    setRemovingHistory(true);
    setRemoveHistoryError(null);
    const removed = new Set<string>();
    let failure: string | null = null;
    for (const item of removeCandidates) {
      try {
        await invoke<void>("remove_download", {
          id: item.id,
          deleteFile: deleteFile && Boolean(item.destinationPath),
        });
        removed.add(item.id);
      } catch (reason) {
        failure ??= String(reason);
      }
    }
    if (focusedId && removed.has(focusedId)) setDetailsOpen(false);
    setSelectedIds((current) => new Set([...current].filter((id) => !removed.has(id))));
    await refreshDownloads().catch(() => undefined);
    setRemovingHistory(false);
    if (failure) {
      setRemoveCandidates((current) => current.filter((item) => !removed.has(item.id)));
      setRemoveHistoryError(friendlyError(failure, t));
    } else {
      setRemoveCandidates([]);
    }
  }

  function goToSection(next: DownloadSection) {
    setPage("downloads");
    setSection(next);
    clearSelection();
    // The details panel belongs to the list it was opened from.
    const focused = downloads.find((item) => item.id === focusedId);
    if (!focused || !matchesSection(next, focused.status.toLowerCase())) setDetailsOpen(false);
  }

  function goToPage(next: WorkspacePage) {
    if (next === "settings") setSettingsInitialGroup("general");
    setPage(next);
    setContextMenu(null);
  }

  function toggleSort(key: SortKey) {
    setSort((current) =>
      current.key === key ? { key, descending: !current.descending } : { key, descending: key !== "name" },
    );
  }

  // ---- render -------------------------------------------------------------

  const title = page === "downloads" ? t(SECTION_TITLES[section]) : t(PAGE_TITLES[page]);
  const subtitle =
    page === "downloads"
      ? visibleDownloads.length === 1
        ? t("table.oneItem")
        : t("table.items", { count: fmt.number(visibleDownloads.length) })
      : undefined;

  const query = searchQuery.trim();
  const emptyState = (
    <div className="download-table__empty">
      <div>
        <span className="brand-squirrel download-table__empty-mark" style={{ width: 120, height: 120 }} aria-hidden="true" />
        <strong>
          {query ? t("table.empty.search") : downloads.length === 0 ? t("table.empty.none") : t("table.empty.section")}
        </strong>
        <span>
          {query
            ? t("table.empty.searchHint")
            : downloads.length === 0
              ? t("table.empty.noneHint")
              : t("table.empty.sectionHint")}
        </span>
        {downloads.length === 0 ? (
          <button type="button" onClick={() => void openAddDownload()}>
            {t("nav.addLink")}
          </button>
        ) : null}
      </div>
    </div>
  );

  return (
    <>
      <AppShell
        title={title}
        subtitle={subtitle}
        page={page}
        section={section}
        counts={counts}
        bytesToday={bytesToday}
        engineState={engineState}
        searchValue={searchQuery}
        onSearchChange={setSearchQuery}
        onSection={goToSection}
        onPage={goToPage}
        onAddDownload={() => void openAddDownload()}
        onSettingsClick={() => goToPage("settings")}
        onQuitClick={() => void invoke("request_close_confirmation").catch((reason) => notify("error", String(reason)))}
        actions={<QuickQueueControls queues={queues} selected={quickQueue} busy={quickQueueBusy} ready={allReady}
          onSelect={setQuickQueueId} onToggle={() => void toggleQuickQueue()}
          onManage={() => setQueueSettingsId(quickQueue?.id ?? null)}
          onSchedule={() => setQueueSettingsId(quickQueue?.id ?? null)} />}
        fill={page === "downloads"}
      >
        <ViewBoundary resetKey={page} onBack={page === "downloads" ? undefined : () => setPage("downloads")}>
        {page === "settings" ? (
          <SettingsPage
            initialGroup={settingsInitialGroup}
            inputMode={inputMode}
            saving={settingsSaving}
            error={settingsError}
            onInputModeChange={(mode) => void changeInputMode(mode)}
            queues={queues}
            downloadSettings={downloadSettings}
            onDownloadSettingsChange={setDownloadSettings}
            onError={reportError}
            onSaved={reportSaved}
            uiPreferences={preferences}
            onUiPreferencesChange={onPreferencesChange}
            onQueueSettings={setQueueSettingsId}
          />
        ) : page === "queues" ? (
          <QueuePage
            queues={queues}
            initialQueueId={quickQueue?.id}
            downloads={downloads}
            onCreateQueue={createQueue}
            onStartQueue={startQueue}
            onStopQueue={stopQueue}
            onSetQueueEnabled={setQueueEnabled}
            onSetQueueLimits={setQueueLimits}
            onReorder={reorderQueue}
            onMove={moveQueuedDownload}
            onRemove={removeFromQueue}
            onConfigure={setQueueSettingsId}
          />
        ) : page === "linkgrabber" ? (
          <LinkGrabberPage
            queues={queues}
            engineReady={allReady}
            submitting={creatingTasks}
            onSubmit={(urls, action) => void createDownloadTasks(action, urls.join("\n"))}
            intake={linkIntake}
          />
        ) : page === "categories" ? (
          <CategoriesPage onError={reportError} />
        ) : page === "stats" ? (
          <StatsPage onError={reportError} />
        ) : (
          <div className="downloads-workspace">
            <section className="downloads-workspace__main">
              <ThroughputBand
                bytesPerSecond={throughput.bytesPerSecond}
                history={history.total}
                activeCount={throughput.active}
                queuedCount={counts.queued}
                etaSeconds={throughput.eta}
                resumableCount={resumableCount}
                speedLimit={downloadSettings?.globalSpeedLimit ?? null}
                onSetSpeedLimit={(limit) => void setSpeedLimit(limit)}
                onPauseAll={() => void pauseAll()}
                onResumeAll={() => void resumeAll()}
                traffic={traffic}
                onOpenTraffic={() => {
                  setSettingsInitialGroup("network");
                  setPage("settings");
                }}
                afterAll={afterAll}
                onSetAfterAll={(action) =>
                  void invoke<string>("set_after_all", { action })
                    .then(setAfterAll)
                    .catch((reason) => notify("error", String(reason)))
                }
              />

              {selectedIds.size > 1 ? (
                <div className="downloads-workspace__bulk">
                  <BulkActionBar
                    count={selectedIds.size}
                    queues={queues}
                    onAction={(action) => void runBulkAction(action)}
                    onQueue={(queueId) => void runBulkQueue(queueId)}
                    onClear={clearSelection}
                  />
                </div>
              ) : section === "completed" && selectedIds.size <= 1 && finishedDownloads.length > 0 ? (
                <div className="downloads-workspace__tools">
                  <button type="button" onClick={() => setRemoveCandidates(finishedDownloads)}>
                    <Trash2 size={14} aria-hidden="true" />
                    {t("downloads.clearCompleted", { count: fmt.number(finishedDownloads.length) })}
                  </button>
                </div>
              ) : null}

              <div className="downloads-workspace__table">
                <DownloadTable
                  items={visibleDownloads}
                  metrics={liveMetrics}
                  history={history.byTask}
                  selectedIds={selectedIds}
                  focusedId={focusedId}
                  queueNames={queueNames}
                  nowSeconds={nowSeconds}
                  sort={sort}
                  empty={emptyState}
                  onSort={toggleSort}
                  onSelect={handleRowSelect}
                  onDetails={handleRowDetails}
                  onAction={handleRowAction}
                  onContextMenu={handleRowContextMenu}
                  onOpenFile={handleOpenFile}
                  onShowInFolder={handleShowInFolder}
                  onRefreshLink={setRefreshCandidate}
                />
              </div>

              <footer className="downloads-workspace__status">
                <span className="num">
                  {selectedIds.size > 0
                    ? t("table.selected", { count: fmt.number(selectedIds.size) })
                    : subtitle}
                </span>
                <span className="downloads-workspace__hint">{t("shortcuts.hint")}</span>
              </footer>
            </section>

            <DownloadDetailsPanel
              item={focusedDownload}
              metrics={focusedDownload ? liveMetrics[focusedDownload.id] : undefined}
              history={focusedDownload ? history.byTask[focusedDownload.id] : undefined}
              activity={focusedDownload ? activity[focusedDownload.id] ?? [] : []}
              queueName={focusedDownload?.queueId ? queueNames.get(focusedDownload.queueId) : undefined}
              onAction={(target, action) => void runTaskAction(target, action)}
              onRefreshSource={setRefreshCandidate}
              onClose={() => setDetailsOpen(false)}
              onError={reportError}
            />
          </div>
        )}
        </ViewBoundary>
      </AppShell>

      <DownloadContextMenu
        onSendToPhone={(item) => setPhoneSource(item.sourceUrl)}
        item={contextMenu?.item ?? null}
        queues={queues}
        x={contextMenu?.x ?? 0}
        y={contextMenu?.y ?? 0}
        onClose={() => setContextMenu(null)}
        onShowDetails={(id) => {
          setFocusedId(id);
          setDetailsId(id);
          setDetailsOpen(true);
        }}
        onAction={(target, action) => void runTaskAction(target, action)}
        onAssignQueue={(item, queueId) => void assignToQueue(item, queueId)}
        onCreateQueue={(item, name) =>
          void createQueue({ name, maxConcurrent: 1, maxConcurrentPerHost: 1, defaultPriority: "normal" })
            .then((queue) => assignToQueue(item, queue.id))
            .catch((reason) => notify("error", String(reason)))
        }
        onSchedule={(item, startAt, stopAt) =>
          void createQueue({
            name: `${displayName(item)}`.slice(0, 60),
            maxConcurrent: 1,
            maxConcurrentPerHost: 1,
            defaultPriority: "normal",
          })
            .then(async (queue) => {
              await assignToQueue(item, queue.id);
              await invoke("set_queue_schedule", {
                queueId: queue.id,
                enabled: true,
                kind: "once",
                startAt,
                stopAt,
                weekdaysMask: 0b0111_1111,
                intervalSeconds: null,
                completionAction: "none",
                preventSleep: true,
                updatedAt: Math.floor(Date.now() / 1000),
                windowStartMinute: null,
                windowEndMinute: null,
              });
              notify("success", t("action.scheduled"));
            })
            .catch((reason) => notify("error", String(reason)))
        }
        onRemoveFromQueue={(item) => void runQueueAction(() => removeFromQueue(item.id))}
        onRemoveFromHistory={(item) => {
          setContextMenu(null);
          setRemoveHistoryError(null);
          setRemoveCandidates([item]);
        }}
        onRefreshSource={(item) => {
          setContextMenu(null);
          setRefreshCandidate(item);
        }}
        onError={reportError}
      />

      {phoneSource !== null ? <MobileHandoffDialog source={phoneSource} onClose={() => setPhoneSource(null)} /> : null}

      <RemoveHistoryDialog
        items={removeCandidates}
        removing={removingHistory}
        error={removeHistoryError}
        onCancel={() => {
          if (removingHistory) return;
          setRemoveHistoryError(null);
          setRemoveCandidates([]);
        }}
        onConfirm={(deleteFile) => void confirmRemove(deleteFile)}
      />

      <RefreshLinkDialog
        item={refreshCandidate}
        onCancel={() => setRefreshCandidate(null)}
        onSubmit={submitRefreshedLink}
      />

      <Toasts toasts={toasts} onDismiss={dismissToast} />
      <UpdatePrompt />
      <CloseDialog onOpenChange={setCloseDialogOpen} />

      {completionAction ? (
        <CompletionBanner
          event={completionAction}
          onCancel={() => {
            void invoke<boolean>("cancel_completion_action").catch((reason) => notify("error", String(reason)));
            setCompletionAction(null);
          }}
        />
      ) : null}

      <CommandPalette open={paletteOpen} commands={paletteCommands} onClose={() => setPaletteOpen(false)} />

      {welcomeOpen ? (
        <Welcome
          preferences={preferences}
          onPreferencesChange={onPreferencesChange}
          onError={reportError}
          onDone={() => setWelcomeOpen(false)}
        />
      ) : null}

      {queueSettingsId !== null && queues.find((queue) => queue.id === queueSettingsId) ? <QueueSettingsDialog
        queue={queues.find((queue) => queue.id === queueSettingsId)!}
        onClose={() => setQueueSettingsId(null)} onLimits={setQueueLimits} onEnabled={setQueueEnabled}
      /> : null}
      <AddDownloadModal
        open={modalOpen}
        url={url}
        submitting={creatingTasks}
        engineReady={allReady}
        error={addError}
        linkCount={extractHttpUrls(url).length}
        duplicateCount={
          modalOpen ? duplicateLinks.length : 0
        }
        duplicateUrls={modalOpen ? duplicateLinks : []}
        completedDuplicateCount={modalOpen ? duplicateRecords.filter((item) => item.status.toLowerCase() === "completed").length : 0}
        queues={queues}
        defaultDirectory={downloadSettings?.defaultDirectory ?? null}
        onUrlChange={setUrl}
        onClose={() => {
          if (creatingTasks) return;
          setAddError(null);
          setUrl("");
          setModalOpen(false);
        }}
        onSubmit={(action, links, folder, duplicateChoice) => void createDownloadTasks(action, links, folder, duplicateChoice)}
      />
    </>
  );
}

export default App;
