const DEFAULT_SERVER = "https://ratatoskr-sync.sajjad-kazemi-edu.workers.dev";
const KEY = "ratatoskr.pwa.links.v1";
const LANG_KEY = "ratatoskr.pwa.lang";
const SERVER_PREF_KEY = "ratatoskr.sync.serverPref.v1";

const STRINGS = {
  fa: {
    dir: "rtl", langBtn: "English", subtitle: "همراه آیفون و وب (PWA)",
    installTitle: "نصب روی صفحهٔ اصلی آیفون",
    installBody: "در Safari دکمهٔ Share را بزن و گزینهٔ «Add to Home Screen» را انتخاب کن.",
    addTitle: "ذخیرهٔ لینک (صندوق محلی)",
    addNote: "لینک‌ها روی این دستگاه ذخیره می‌شوند و در صورت ورود به حساب می‌توانی با دسکتاپ و اندروید همگام‌سازی کنی.",
    addBtn: "افزودن لینک", copyAll: "کپی همه", copied: "کپی شد",
    listTitle: "لینک‌های ذخیره‌شده", empty: "هنوز لینکی ذخیره نشده است.",
    copy: "کپی", remove: "حذف",
    badUrl: "لطفاً یک لینک معتبر http یا https وارد کن.",
    syncTitle: "همگام‌سازی چنددستگاهی (اختیاری)",
    syncNote: "فقط لینک‌های امن (http/https) سینک می‌شوند؛ توکن نشست فقط در حافظهٔ همین تب می‌ماند.",
    syncOffline: "آفلاین", syncConnected: "متصل",
    serverSummary: "سرور پیشنهادی راتاتوسک (تغییر به سرور شخصی)",
    serverCustomHint: "برای استفاده از سرور شخصی آدرس HTTPS آن را وارد کن؛ در غیر این صورت سرور پیشنهادی استفاده می‌شود.",
    login: "ورود", createOnSite: "ساخت حساب در سایت", logout: "خروج", syncNow: "همگام‌سازی الان",
    syncBadServer: "آدرس سرور سینک باید https باشد (یا localhost برای تست).",
    syncMissingAuth: "ایمیل و رمز عبور (حداقل ۱۰ کاراکتر) را وارد کن.",
    syncDone: "همگام‌سازی انجام شد.",
    syncFailed: "خطا در همگام‌سازی: ",
    pwPlaceholder: "رمز عبور (حداقل ۱۰ کاراکتر)"
  },
  en: {
    dir: "ltr", langBtn: "فارسی", subtitle: "iPhone & Web Companion (PWA)",
    installTitle: "Install on iPhone Home Screen",
    installBody: "In Safari, tap Share and choose “Add to Home Screen”.",
    addTitle: "Save a link (local inbox)",
    addNote: "Links stay on this device. Sign in below to optionally sync them with Windows, Linux, and Android.",
    addBtn: "Add link", copyAll: "Copy all", copied: "Copied",
    listTitle: "Saved links", empty: "No links saved yet.",
    copy: "Copy", remove: "Remove",
    badUrl: "Please enter a valid http or https link.",
    syncTitle: "Multi-device sync (optional)",
    syncNote: "Only safe http/https links are synced. Your session token stays in this tab's memory only.",
    syncOffline: "Offline", syncConnected: "Connected",
    serverSummary: "Official recommended server (use custom)",
    serverCustomHint: "Leave blank to use the recommended server, or enter your own HTTPS sync server.",
    login: "Sign in", createOnSite: "Create account on site", logout: "Sign out", syncNow: "Sync now",
    syncBadServer: "Sync server URL must use https (or localhost for testing).",
    syncMissingAuth: "Enter your email and a password (at least 10 characters).",
    syncDone: "Synced successfully.",
    syncFailed: "Sync failed: ",
    pwPlaceholder: "Password (at least 10 characters)"
  }
};

// Session token is kept strictly in memory (never persisted to localStorage, sessionStorage, or cookies).
let session = null;
let lang = localStorage.getItem(LANG_KEY) === "en" ? "en" : "fa";

const loadServerPref = () => {
  try {
    const raw = JSON.parse(localStorage.getItem(SERVER_PREF_KEY) || "null");
    if (raw?.kind === "custom" && typeof raw.customUrl === "string") return raw.customUrl;
  } catch { /* ignore */ }
  return "";
};
const saveServerPref = (customUrl) => {
  try {
    const trimmed = customUrl.trim();
    localStorage.setItem(SERVER_PREF_KEY, JSON.stringify({ kind: trimmed ? "custom" : "official", customUrl: trimmed }));
  } catch { /* ignore */ }
};
const validServerUrl = (raw) => {
  try {
    const u = new URL(raw.trim());
    const local = u.hostname === "localhost" || u.hostname === "127.0.0.1";
    return u.protocol === "https:" || (u.protocol === "http:" && local) ? u.origin : null;
  } catch { return null; }
};
const resolveServer = () => {
  const custom = document.getElementById("sync-server").value.trim();
  return validServerUrl(custom || DEFAULT_SERVER);
};
const loadLinks = () => {
  try {
    const parsed = JSON.parse(localStorage.getItem(KEY) || "[]");
    return Array.isArray(parsed) ? parsed.filter((x) => typeof x?.url === "string") : [];
  } catch { return []; }
};
const saveLinks = (items) => localStorage.setItem(KEY, JSON.stringify(items));
const isSafeHttp = (raw) => {
  try { const u = new URL(raw); return u.protocol === "https:" || u.protocol === "http:"; }
  catch { return false; }
};

const standalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
document.getElementById("install-card").hidden = standalone;
document.getElementById("sync-server").value = loadServerPref();

function render() {
  const s = STRINGS[lang];
  document.documentElement.lang = lang;
  document.documentElement.dir = s.dir;
  document.getElementById("lang-btn").textContent = s.langBtn;
  document.getElementById("subtitle").textContent = s.subtitle;
  document.getElementById("install-title").textContent = s.installTitle;
  document.getElementById("install-body").textContent = s.installBody;
  document.getElementById("add-title").textContent = s.addTitle;
  document.getElementById("add-note").textContent = s.addNote;
  document.getElementById("add-btn").textContent = s.addBtn;
  document.getElementById("copy-all-btn").textContent = s.copyAll;
  document.getElementById("list-title").textContent = s.listTitle;
  document.getElementById("empty").textContent = s.empty;
  document.getElementById("sync-title").textContent = s.syncTitle;
  document.getElementById("sync-note").textContent = s.syncNote;
  document.getElementById("server-summary").textContent = s.serverSummary;
  document.getElementById("server-custom-hint").textContent = s.serverCustomHint;
  document.getElementById("login-btn").textContent = s.login;
  document.getElementById("register-link").textContent = s.createOnSite;
  document.getElementById("sync-now-btn").textContent = s.syncNow;
  document.getElementById("logout-btn").textContent = s.logout;
  document.getElementById("sync-password").placeholder = s.pwPlaceholder;

  const badge = document.getElementById("sync-badge");
  const connected = Boolean(session?.token);
  badge.textContent = connected ? s.syncConnected : s.syncOffline;
  badge.className = connected ? "sync-badge ok" : "sync-badge";
  document.getElementById("sync-auth-form").hidden = connected;
  document.getElementById("sync-connected").hidden = !connected;
  if (connected) {
    document.getElementById("sync-account").textContent = `${session.email} · ${session.server}`;
  }

  const items = loadLinks();
  const list = document.getElementById("list");
  list.replaceChildren();
  document.getElementById("empty").hidden = items.length > 0;
  document.getElementById("count").textContent = new Intl.NumberFormat(lang === "fa" ? "fa-IR" : "en-US").format(items.length);

  for (const item of items) {
    const li = document.createElement("li");
    li.className = "item";
    const a = document.createElement("a");
    a.className = "item-url";
    a.href = item.url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.textContent = item.url;

    const meta = document.createElement("div");
    meta.className = "item-meta";
    const host = document.createElement("span");
    host.textContent = new URL(item.url).hostname;
    const actions = document.createElement("div");
    actions.className = "item-actions";

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.textContent = s.copy;
    copyBtn.onclick = async () => {
      await navigator.clipboard?.writeText(item.url).catch(() => {});
      copyBtn.textContent = s.copied;
      setTimeout(() => { copyBtn.textContent = s.copy; }, 1200);
    };

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.textContent = s.remove;
    delBtn.onclick = () => {
      saveLinks(loadLinks().filter((entry) => entry.id !== item.id));
      render();
    };

    actions.append(copyBtn, delBtn);
    meta.append(host, actions);
    li.append(a, meta);
    list.append(li);
  }
}

document.getElementById("lang-btn").onclick = () => {
  lang = lang === "fa" ? "en" : "fa";
  localStorage.setItem(LANG_KEY, lang);
  render();
};

document.getElementById("link-form").onsubmit = (event) => {
  event.preventDefault();
  const input = document.getElementById("link-input");
  const error = document.getElementById("error");
  const raw = input.value.trim();
  if (!isSafeHttp(raw)) {
    error.textContent = STRINGS[lang].badUrl;
    return;
  }
  error.textContent = "";
  const next = [{ id: String(Date.now()), url: new URL(raw).href, at: Date.now() }, ...loadLinks().filter((x) => x.url !== raw)].slice(0, 200);
  saveLinks(next);
  input.value = "";
  render();
};

document.getElementById("copy-all-btn").onclick = async () => {
  const urls = loadLinks().map((x) => x.url).join("\n");
  if (!urls) return;
  await navigator.clipboard?.writeText(urls).catch(() => {});
  const btn = document.getElementById("copy-all-btn");
  btn.textContent = STRINGS[lang].copied;
  setTimeout(() => { btn.textContent = STRINGS[lang].copyAll; }, 1200);
};

async function syncNow() {
  const errEl = document.getElementById("sync-error");
  const statusEl = document.getElementById("sync-status");
  const s = STRINGS[lang];
  if (!session?.token || !session?.server) return;
  errEl.textContent = "";
  try {
    const local = loadLinks();
    if (local.length > 0) {
      const pushRes = await fetch(`${session.server}/sync/push`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${session.token}` },
        body: JSON.stringify({
          items: local.slice(0, 100).map((item) => ({
            kind: "link",
            itemId: item.id,
            payload: { url: item.url },
            updatedAt: item.at || Date.now(),
          })),
        }),
      });
      if (!pushRes.ok) throw new Error(`HTTP ${pushRes.status}`);
    }
    const pullRes = await fetch(`${session.server}/sync/pull?since=${Number(session.revision || 0)}`, {
      headers: { Authorization: `Bearer ${session.token}` },
    });
    if (!pullRes.ok) throw new Error(`HTTP ${pullRes.status}`);
    const pulled = await pullRes.json();
    const byId = new Map(local.map((item) => [item.id, item]));
    for (const item of pulled.items || []) {
      if (item.kind !== "link") continue;
      if (item.deleted) byId.delete(item.itemId);
      else if (isSafeHttp(item.payload?.url)) {
        byId.set(item.itemId, { id: item.itemId, url: new URL(item.payload.url).href, at: item.updatedAt || Date.now() });
      }
    }
    saveLinks([...byId.values()].sort((a, b) => (b.at || 0) - (a.at || 0)).slice(0, 200));
    session = { ...session, revision: Number(pulled.latestRevision ?? session.revision ?? 0) };
    statusEl.textContent = s.syncDone;
    render();
  } catch (err) {
    errEl.textContent = `${s.syncFailed}${err.message || err}`;
  }
}

document.getElementById("sync-server").addEventListener("input", (e) => saveServerPref(e.target.value));

document.getElementById("sync-auth-form").onsubmit = async (event) => {
  event.preventDefault();
  const errEl = document.getElementById("sync-error");
  const statusEl = document.getElementById("sync-status");
  const s = STRINGS[lang];
  errEl.textContent = "";
  statusEl.textContent = "";
  const server = resolveServer();
  if (!server) { errEl.textContent = s.syncBadServer; return; }
  const email = document.getElementById("sync-email").value.trim().toLowerCase();
  const password = document.getElementById("sync-password").value;
  if (!email || password.length < 10) { errEl.textContent = s.syncMissingAuth; return; }
  try {
    const res = await fetch(`${server}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, deviceName: "iPhone / Web PWA" }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    document.getElementById("sync-password").value = "";
    session = { server, token: data.token, email: data.user?.email || email, revision: 0 };
    render();
    await syncNow();
  } catch (err) {
    errEl.textContent = `${s.syncFailed}${err.message || err}`;
  }
};

document.getElementById("sync-now-btn").onclick = () => { void syncNow(); };
document.getElementById("logout-btn").onclick = async () => {
  if (session?.token && session?.server) {
    await fetch(`${session.server}/auth/logout`, {
      method: "POST",
      headers: { Authorization: `Bearer ${session.token}` },
    }).catch(() => {});
  }
  session = null;
  document.getElementById("sync-status").textContent = "";
  document.getElementById("sync-error").textContent = "";
  render();
};

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
render();
