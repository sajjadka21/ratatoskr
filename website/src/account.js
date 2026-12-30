const DEFAULT_SERVER = "https://ratatoskr-sync.sajjad-kazemi-edu.workers.dev";
const LANG_KEY = "ratatoskr.pwa.lang";
const SERVER_PREF_KEY = "ratatoskr.sync.serverPref.v1";

const STRINGS = {
  fa: {
    dir: "rtl",
    langBtn: "English",
    subtitle: "حساب و همگام‌سازی",
    homeLink: "صفحهٔ اصلی",
    pwaLink: "وب‌اپ آیفون",
    title: "حساب همگام‌سازی راتاتوسک",
    lead: "با سرور پیشنهادی راتاتوسک حساب بساز یا آدرس سرور شخصی خودت را وارد کن.",
    tabRegister: "ساخت حساب جدید",
    tabLogin: "ورود به حساب",
    emailLabel: "ایمیل",
    pwLabel: "رمز عبور",
    pwPlaceholderRegister: "حداقل ۱۰ کاراکتر",
    pwPlaceholderLogin: "رمز عبور خود را وارد کن",
    pwConfirmLabel: "تکرار رمز عبور",
    showPw: "نمایش",
    hidePw: "مخفی",
    serverHeading: "سرور همگام‌سازی",
    serverRecommended: "سرور رسمی راتاتوسک",
    serverRecommendedBadge: "پیشنهادی",
    serverCustom: "سرور شخصی (Self-hosted)",
    serverCustomSub: "آدرس HTTPS سرور Cloudflare Workers + D1 خودت",
    serverCustomLabel: "آدرس سرور شخصی",
    selfHostGuide: "راهنمای راه‌اندازی سرور شخصی در GitHub",
    healthChecking: "در حال بررسی…",
    healthOk: "در دسترس",
    healthErr: "عدم دسترسی",
    submitRegister: "ساخت حساب",
    submitLogin: "ورود به حساب",
    submitting: "لطفاً صبر کن…",
    errBadServer: "آدرس سرور باید https باشد (یا localhost برای تست محلی).",
    errBadEmail: "لطفاً یک ایمیل معتبر وارد کن.",
    errShortPw: "رمز عبور باید حداقل ۱۰ کاراکتر باشد.",
    errMismatch: "رمز عبور و تکرار آن یکسان نیستند.",
    errAuth: "خطا در ارتباط با سرور: ",
    connectedTitle: "وارد حساب شدی",
    connectedNote: "نشست فقط در حافظهٔ همین تب نگه داشته می‌شود (در localStorage یا کوکی ذخیره نمی‌شود). می‌توانی با همین ایمیل و سرور در ویندوز، لینوکس، اندروید و آیفون وارد شوی.",
    syncNow: "بررسی و دریافت لینک‌ها",
    logout: "خروج از حساب",
    openPwa: "باز کردن وب‌اپ آیفون",
    linksHeading: "لینک‌های همگام‌شده",
    linksEmpty: "هنوز لینکی روی این حساب ذخیره نشده است.",
    privacyTitle: "حریم خصوصی:",
    privacyBody: "فقط فراداده‌های امن (لینک‌ها، صف‌ها، دسته‌ها، قانون‌ها و ظاهر) سینک می‌شوند. هیچ فایل دانلودشده، کوکی مرورگر، رمز عبور سایت‌ها یا توکنی ارسال یا ذخیره نمی‌شود.",
    githubLink: "کد منبع sync-worker",
    backHome: "بازگشت به سایت"
  },
  en: {
    dir: "ltr",
    langBtn: "فارسی",
    subtitle: "Account & Sync",
    homeLink: "Home",
    pwaLink: "iPhone Web App",
    title: "Ratatoskr Sync Account",
    lead: "Create an account on the recommended Ratatoskr server, or connect your own self-hosted server.",
    tabRegister: "Create account",
    tabLogin: "Sign in",
    emailLabel: "Email",
    pwLabel: "Password",
    pwPlaceholderRegister: "At least 10 characters",
    pwPlaceholderLogin: "Enter your password",
    pwConfirmLabel: "Confirm password",
    showPw: "Show",
    hidePw: "Hide",
    serverHeading: "Sync server",
    serverRecommended: "Official Ratatoskr server",
    serverRecommendedBadge: "Recommended",
    serverCustom: "Custom server (Self-hosted)",
    serverCustomSub: "Your own HTTPS Cloudflare Workers + D1 server",
    serverCustomLabel: "Custom server URL",
    selfHostGuide: "Self-hosting guide on GitHub",
    healthChecking: "Checking…",
    healthOk: "Online",
    healthErr: "Unreachable",
    submitRegister: "Create account",
    submitLogin: "Sign in",
    submitting: "Please wait…",
    errBadServer: "Server URL must use HTTPS (or localhost for local testing).",
    errBadEmail: "Please enter a valid email address.",
    errShortPw: "Password must be at least 10 characters.",
    errMismatch: "Passwords do not match.",
    errAuth: "Request failed: ",
    connectedTitle: "You are signed in",
    connectedNote: "Your session token stays in this tab's memory only (never stored in localStorage or cookies). Use the same email and server on Windows, Linux, Android, and iPhone.",
    syncNow: "Refresh synced links",
    logout: "Sign out",
    openPwa: "Open iPhone Web App",
    linksHeading: "Synced links",
    linksEmpty: "No links are synced on this account yet.",
    privacyTitle: "Privacy:",
    privacyBody: "Only safe metadata (links, queues, categories, rules, and appearance) is synced. Downloaded files, browser cookies, site passwords, and access tokens are never sent or stored.",
    githubLink: "sync-worker source",
    backHome: "Back to website"
  }
};

// Session token stays strictly in memory (never written to localStorage, sessionStorage, or cookies).
let session = null;
let mode = "register";
let lang = localStorage.getItem(LANG_KEY) === "en" ? "en" : "fa";
let healthTimer = null;

function loadServerPref() {
  try {
    const raw = JSON.parse(localStorage.getItem(SERVER_PREF_KEY) || "null");
    if (raw?.kind === "custom" && typeof raw.customUrl === "string") return raw;
  } catch { /* ignore */ }
  return { kind: "official", customUrl: "" };
}

function saveServerPref(pref) {
  try { localStorage.setItem(SERVER_PREF_KEY, JSON.stringify(pref)); } catch { /* ignore */ }
}

function validServerUrl(raw) {
  try {
    const u = new URL(raw.trim());
    const isLocal = u.hostname === "localhost" || u.hostname === "127.0.0.1";
    if (u.protocol === "https:" || (u.protocol === "http:" && isLocal)) {
      return u.origin;
    }
    return null;
  } catch {
    return null;
  }
}

function isSafeHttpUrl(raw) {
  try {
    const u = new URL(raw);
    return u.protocol === "https:" || u.protocol === "http:";
  } catch {
    return false;
  }
}

function activeServerInput() {
  const isCustom = document.getElementById("srv-custom").checked;
  if (!isCustom) return DEFAULT_SERVER;
  return validServerUrl(document.getElementById("custom-server-url").value);
}

function setAlert(el, kind, message) {
  if (!message) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  el.className = `alert ${kind}`;
  el.textContent = message;
  el.hidden = false;
}

function renderStrings() {
  const s = STRINGS[lang];
  document.documentElement.lang = lang;
  document.documentElement.dir = s.dir;
  const set = (id, text) => { document.getElementById(id).textContent = text; };

  set("lang-btn", s.langBtn);
  set("subtitle", s.subtitle);
  set("home-link", s.homeLink);
  set("pwa-link", s.pwaLink);
  set("page-title", s.title);
  set("page-lead", s.lead);
  set("tab-register", s.tabRegister);
  set("tab-login", s.tabLogin);
  set("email-label", s.emailLabel);
  set("pw-label", s.pwLabel);
  set("pw-confirm-label", s.pwConfirmLabel);
  set("server-heading", s.serverHeading);
  set("srv-official-title", s.serverRecommended);
  set("srv-official-badge", s.serverRecommendedBadge);
  set("srv-custom-title", s.serverCustom);
  set("srv-custom-sub", s.serverCustomSub);
  set("custom-url-label", s.serverCustomLabel);
  set("self-host-guide", s.selfHostGuide);
  set("connected-title", s.connectedTitle);
  set("connected-note", s.connectedNote);
  set("sync-now-btn", s.syncNow);
  set("logout-btn", s.logout);
  set("open-pwa-btn", s.openPwa);
  set("links-heading", s.linksHeading);
  set("links-empty", s.linksEmpty);
  set("privacy-title", s.privacyTitle);
  set("privacy-body", s.privacyBody);
  set("footer-home", s.backHome);
  set("footer-source", s.githubLink);

  const isReg = mode === "register";
  document.getElementById("tab-register").setAttribute("aria-selected", String(isReg));
  document.getElementById("tab-login").setAttribute("aria-selected", String(!isReg));
  document.getElementById("confirm-field").hidden = !isReg;
  document.getElementById("pw-input").setAttribute("autocomplete", isReg ? "new-password" : "current-password");
  document.getElementById("pw-input").placeholder = isReg ? s.pwPlaceholderRegister : s.pwPlaceholderLogin;
  document.getElementById("submit-btn").textContent = isReg ? s.submitRegister : s.submitLogin;
  document.getElementById("pw-toggle").textContent = document.getElementById("pw-input").type === "password" ? s.showPw : s.hidePw;

  const isCustom = document.getElementById("srv-custom").checked;
  document.getElementById("custom-server-wrap").hidden = !isCustom;

  const signedIn = Boolean(session?.token);
  document.getElementById("auth-view").hidden = signedIn;
  document.getElementById("connected-view").hidden = !signedIn;
  if (signedIn) {
    set("connected-email", session.email);
    set("connected-server", session.server);
  }
}

async function checkServerHealth() {
  const pill = document.getElementById("health-pill");
  const s = STRINGS[lang];
  const target = activeServerInput();
  if (!target) {
    pill.className = "health-pill err";
    pill.textContent = s.healthErr;
    return;
  }
  pill.className = "health-pill";
  pill.textContent = s.healthChecking;
  try {
    const res = await fetch(`${target}/health`, { method: "GET" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    pill.className = "health-pill ok";
    pill.textContent = s.healthOk;
  } catch {
    pill.className = "health-pill err";
    pill.textContent = s.healthErr;
  }
}

function scheduleHealthCheck() {
  clearTimeout(healthTimer);
  healthTimer = setTimeout(() => { void checkServerHealth(); }, 350);
}

async function fetchSyncedLinks() {
  const alertEl = document.getElementById("connected-alert");
  const listEl = document.getElementById("links-list");
  const emptyEl = document.getElementById("links-empty");
  if (!session?.token) return;
  setAlert(alertEl, "ok", "");
  try {
    const res = await fetch(`${session.server}/sync/pull?since=0`, {
      headers: { Authorization: `Bearer ${session.token}` },
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    const links = (data.items || []).filter((item) => !item.deleted && item.kind === "link" && isSafeHttpUrl(item.payload?.url));
    listEl.replaceChildren();
    emptyEl.hidden = links.length > 0;
    for (const item of links.slice(0, 30)) {
      const li = document.createElement("li");
      const a = document.createElement("a");
      a.href = new URL(item.payload.url).href;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = a.href;
      li.append(a);
      listEl.append(li);
    }
  } catch (err) {
    setAlert(alertEl, "error", `${STRINGS[lang].errAuth}${err.message || err}`);
  }
}

document.getElementById("lang-btn").addEventListener("click", () => {
  lang = lang === "fa" ? "en" : "fa";
  localStorage.setItem(LANG_KEY, lang);
  renderStrings();
  void checkServerHealth();
});

document.getElementById("theme-btn").addEventListener("click", () => {
  const next = document.documentElement.dataset.appearance === "dark" ? "light" : "dark";
  document.documentElement.dataset.appearance = next;
  try { localStorage.setItem("ratatoskr-appearance", next); } catch { /* ignore */ }
});

document.getElementById("tab-register").addEventListener("click", () => {
  mode = "register";
  setAlert(document.getElementById("form-alert"), "error", "");
  renderStrings();
});

document.getElementById("tab-login").addEventListener("click", () => {
  mode = "login";
  setAlert(document.getElementById("form-alert"), "error", "");
  renderStrings();
});

document.getElementById("pw-toggle").addEventListener("click", () => {
  const input = document.getElementById("pw-input");
  input.type = input.type === "password" ? "text" : "password";
  renderStrings();
});

document.getElementById("srv-official").addEventListener("change", () => {
  saveServerPref({ kind: "official", customUrl: document.getElementById("custom-server-url").value.trim() });
  renderStrings();
  void checkServerHealth();
});

document.getElementById("srv-custom").addEventListener("change", () => {
  saveServerPref({ kind: "custom", customUrl: document.getElementById("custom-server-url").value.trim() });
  renderStrings();
  scheduleHealthCheck();
});

document.getElementById("custom-server-url").addEventListener("input", () => {
  saveServerPref({ kind: "custom", customUrl: document.getElementById("custom-server-url").value.trim() });
  scheduleHealthCheck();
});

document.getElementById("auth-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const s = STRINGS[lang];
  const alertEl = document.getElementById("form-alert");
  setAlert(alertEl, "error", "");

  const server = activeServerInput();
  if (!server) { setAlert(alertEl, "error", s.errBadServer); return; }

  const email = document.getElementById("email-input").value.trim().toLowerCase();
  if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    setAlert(alertEl, "error", s.errBadEmail);
    return;
  }

  const password = document.getElementById("pw-input").value;
  if (password.length < 10) { setAlert(alertEl, "error", s.errShortPw); return; }

  if (mode === "register") {
    const confirm = document.getElementById("pw-confirm").value;
    if (password !== confirm) { setAlert(alertEl, "error", s.errMismatch); return; }
  }

  const submitBtn = document.getElementById("submit-btn");
  submitBtn.disabled = true;
  submitBtn.textContent = s.submitting;

  try {
    const res = await fetch(`${server}${mode === "register" ? "/auth/register" : "/auth/login"}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, deviceName: "Ratatoskr Web Account" }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    if (typeof data.token !== "string" || !data.token) throw new Error("Missing session token");

    document.getElementById("pw-input").value = "";
    document.getElementById("pw-confirm").value = "";
    session = { server, token: data.token, email: data.user?.email || email };
    renderStrings();
    await fetchSyncedLinks();
  } catch (err) {
    setAlert(alertEl, "error", `${s.errAuth}${err.message || err}`);
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = mode === "register" ? s.submitRegister : s.submitLogin;
  }
});

document.getElementById("sync-now-btn").addEventListener("click", () => {
  void fetchSyncedLinks();
});

document.getElementById("logout-btn").addEventListener("click", async () => {
  if (session?.token && session?.server) {
    await fetch(`${session.server}/auth/logout`, {
      method: "POST",
      headers: { Authorization: `Bearer ${session.token}` },
    }).catch(() => {});
  }
  session = null;
  document.getElementById("links-list").replaceChildren();
  setAlert(document.getElementById("connected-alert"), "ok", "");
  renderStrings();
});

// Initialize server preference & mode from query string (?mode=login|register)
const pref = loadServerPref();
if (pref.kind === "custom") {
  document.getElementById("srv-custom").checked = true;
  document.getElementById("custom-server-url").value = pref.customUrl || "";
} else {
  document.getElementById("srv-official").checked = true;
}
if (new URLSearchParams(window.location.search).get("mode") === "login") {
  mode = "login";
}

renderStrings();
void checkServerHealth();
