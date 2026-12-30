import { invoke } from "@tauri-apps/api/core";
import { openUrl } from "@tauri-apps/plugin-opener";
import { Cloud, ExternalLink, LogOut, RefreshCw } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { useI18n } from "../../i18n/I18n";

const DEFAULT_SYNC_SERVER = "https://ratatoskr-sync.sajjad-kazemi-edu.workers.dev";
const ACCOUNT_PAGE_URL = "https://ratatoskr.hivenest.ir/account.html?mode=register";

type SyncStatus = {
  connected: boolean;
  serverUrl: string;
  email: string | null;
  revision: number;
};

type SyncRunResult = {
  pushed: number;
  pulled: number;
  latestRevision: number;
};

/** Optional account login and safe metadata sync (links only; no files, cookies, or passwords). */
export function SyncSection({ onError }: { onError: (message: string) => void }) {
  const { t, fmt } = useI18n();
  const [status, setStatus] = useState<SyncStatus | null>(null);
  const [useCustomServer, setUseCustomServer] = useState(false);
  const [serverUrl, setServerUrl] = useState(DEFAULT_SYNC_SERVER);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void invoke<SyncStatus>("sync_status")
      .then((loaded) => {
        setStatus(loaded);
        if (loaded.serverUrl && loaded.serverUrl !== DEFAULT_SYNC_SERVER) {
          setUseCustomServer(true);
          setServerUrl(loaded.serverUrl);
        }
      })
      .catch((reason) => onError(String(reason)));
  }, [onError]);

  const activeServer = useCustomServer ? serverUrl.trim() : DEFAULT_SYNC_SERVER;

  async function authenticate(command: "sync_login" | "sync_register") {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const next = await invoke<SyncStatus>(command, {
        serverUrl: activeServer,
        email: email.trim(),
        password,
      });
      setPassword("");
      setStatus(next);
      setMessage(t("sync.connectedNotice"));
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    await authenticate("sync_login");
  }

  async function handleSyncNow() {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const result = await invoke<SyncRunResult>("sync_now");
      setStatus((current) =>
        current ? { ...current, revision: result.latestRevision } : current,
      );
      setMessage(
        t("sync.done", {
          pushed: fmt.number(result.pushed),
          pulled: fmt.number(result.pulled),
        }),
      );
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }

  async function handleLogout() {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const next = await invoke<SyncStatus>("sync_logout");
      setStatus(next);
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="settings-page__section">
      <div className="settings-page__section-heading">
        <Cloud size={18} aria-hidden="true" />
        <div>
          <h2>{t("sync.title")}</h2>
          <p>{t("sync.hint")}</p>
        </div>
      </div>

      {status?.connected ? (
        <div className="settings-page__row">
          <div>
            <strong>{status.email}</strong>
            <span dir="ltr">{status.serverUrl}</span>
          </div>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <button type="button" disabled={busy} onClick={() => void handleSyncNow()}>
              <RefreshCw size={14} aria-hidden="true" />
              {t("sync.now")}
            </button>
            <button type="button" disabled={busy} onClick={() => void handleLogout()}>
              <LogOut size={14} aria-hidden="true" />
              {t("sync.logout")}
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={(event) => void handleSubmit(event)} style={{ display: "grid", gap: "10px", marginTop: "10px" }}>
          <div style={{ display: "grid", gap: "6px" }}>
            <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
              <input
                type="radio"
                name="sync-server-mode"
                checked={!useCustomServer}
                disabled={busy}
                onChange={() => setUseCustomServer(false)}
              />
              <span>{t("sync.serverRecommended")}</span>
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
              <input
                type="radio"
                name="sync-server-mode"
                checked={useCustomServer}
                disabled={busy}
                onChange={() => setUseCustomServer(true)}
              />
              <span>{t("sync.serverCustom")}</span>
            </label>
            {useCustomServer ? (
              <label style={{ display: "grid", gap: "4px", marginTop: "4px" }}>
                <span>{t("sync.server")}</span>
                <input
                  type="url"
                  dir="ltr"
                  placeholder="https://sync.example.com"
                  value={serverUrl}
                  onChange={(event) => setServerUrl(event.target.value)}
                  disabled={busy}
                  required
                />
              </label>
            ) : null}
          </div>

          <label style={{ display: "grid", gap: "4px" }}>
            <span>{t("sync.email")}</span>
            <input
              type="email"
              dir="ltr"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              disabled={busy}
              required
            />
          </label>
          <label style={{ display: "grid", gap: "4px" }}>
            <span>{t("sync.password")}</span>
            <input
              type="password"
              dir="ltr"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              disabled={busy}
              required
              minLength={10}
            />
          </label>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <button type="submit" disabled={busy}>
              {t("sync.login")}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void openUrl(ACCOUNT_PAGE_URL).catch((reason) => onError(String(reason)))}
            >
              <ExternalLink size={14} aria-hidden="true" />
              {t("sync.register")}
            </button>
            {useCustomServer ? (
              <button type="button" disabled={busy} onClick={() => void authenticate("sync_register")}>
                {t("sync.registerHere")}
              </button>
            ) : null}
          </div>
        </form>
      )}

      {message ? <p className="settings-page__status" role="status">{message}</p> : null}
      {error ? <p className="settings-page__error" role="alert">{error}</p> : null}
    </div>
  );
}
