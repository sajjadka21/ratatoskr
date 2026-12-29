import { invoke } from "@tauri-apps/api/core";
import { Cloud, LogOut, RefreshCw } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { useI18n } from "../../i18n/I18n";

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
  const [serverUrl, setServerUrl] = useState("https://ratatoskr-sync.sajjad-kazemi-edu.workers.dev");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void invoke<SyncStatus>("sync_status")
      .then((loaded) => {
        setStatus(loaded);
        if (loaded.serverUrl) setServerUrl(loaded.serverUrl);
      })
      .catch((reason) => onError(String(reason)));
  }, [onError]);

  async function authenticate(command: "sync_login" | "sync_register") {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const next = await invoke<SyncStatus>(command, {
        serverUrl: serverUrl.trim(),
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
          <label style={{ display: "grid", gap: "4px" }}>
            <span>{t("sync.server")}</span>
            <input
              type="url"
              dir="ltr"
              value={serverUrl}
              onChange={(event) => setServerUrl(event.target.value)}
              disabled={busy}
              required
            />
          </label>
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
            <button type="button" disabled={busy} onClick={() => void authenticate("sync_register")}>
              {t("sync.register")}
            </button>
          </div>
        </form>
      )}

      {message ? <p className="settings-page__status" role="status">{message}</p> : null}
      {error ? <p className="settings-page__error" role="alert">{error}</p> : null}
    </div>
  );
}
