# Ratatoskr — Agent Handoff

Last updated: **2026-12-30**
HEAD (`origin/main`): **`f6b734e`** (`fix(android-test): use R.string.brand_theme in AppearanceLifecycleTest`)
Published tag: **`v1.4.2`** (`a2207e9`, Release run **`52754780011`** — **13/13 jobs green**)
Repository: `https://github.com/sajjadka21/ratatoskr.git`
Workspace: `D:\project\download-manager`

This file gives any incoming agent the full operational picture so it can start immediately without re-reading the entire codebase.

---

## 1. Hard Rules & User Preferences

- **NEVER touch `telegram-bot/`** (code, tests, or git staging). The user explicitly forbade modifying it.
- **Follow `AGENTS.md`**:
  - Rust backend is authoritative; React is presentation/interaction only.
  - Never store, persist, or log: cookies, passwords, authorization headers, access tokens, or private browser credentials.
  - Include tests with backend changes.
- **Never fabricate screenshots** for the website (`website/src/assets/*.webp`); only use real captures (e.g. from GitHub Actions `Android UI` artifacts).
- **Never leave secrets/tokens in `localStorage`/`sessionStorage`/cookies** (desktop, Android, and website `/account.html` + `/app.html` keep session tokens **in memory only**).
- **Communicate with the user concisely in Persian**, using **Windows PowerShell 5.1 syntax** (no `&&` chaining in PowerShell; use `;` or separate lines).
- **Untracked local leftovers — leave alone:** `ratatoskr*.bundle` (gitignored), `android/app-build-local/` (gitignored), `publish-ratatoskr.cmd`, `DOWNLOAD_MANAGER_FEATURE_LOCK_AND_CODEX_MASTER.md`, `.test-tmp/`.

---

## 2. Project Map

| Path | Role |
|---|---|
| `crates/dm-common` | Shared domain types |
| `crates/dm-core` | Core download engine, `ytdlp.rs`, `ffmpeg.rs`, `postprocess.rs`, `diagnostics.rs`, `network.rs`, `pac.rs`, `sync.rs` (metadata-only sync client) |
| `crates/dm-storage` | SQLite persistence & atomic `backup.rs` restore |
| `crates/dm-ipc` | IPC contracts between desktop UI, `tosk` CLI, and native host |
| `crates/dm-system` | OS integration, `disk.rs`, `session_channel`, browser connector |
| `crates/dm-cli` | `tosk` command-line client (version tracks app version) |
| `crates/dm-native-host` | Browser Native Messaging stdio host |
| `src-tauri/` | Tauri 2 desktop host (`Cargo.toml` pins `tauri-build = "2.7.1"` — see §5!) |
| `src/` | React 19 + TypeScript + Vite 8 desktop UI (`SyncSection.tsx`, `SettingsPage.tsx`, `StatsPage.tsx`, `MobileHandoffDialog.tsx`, `i18n/insightMessages.ts`) |
| `android/` | Kotlin + Jetpack Compose companion (Android 8+, `minSdk 26`, `targetSdk 35`, `versionCode 14`, `versionName "1.4.2"`) |
| `browser-extension/` | Chrome, Edge, Brave, and Firefox extension |
| `website/` | Cloudflare Workers static site (`https://ratatoskr.hivenest.ir`): bilingual EN (`/`), FA (`/fa/`), iOS PWA (`/app.html`), Account portal (`/account.html`), SEO guides (`/linux-download-manager.html`, `/idm-alternative.html`, and `/fa/*` equivalents) |
| `sync-worker/` | Optional Cloudflare Workers + D1 sync backend (`https://ratatoskr-sync.sajjad-kazemi-edu.workers.dev`) |
| `.github/workflows/` | `ci.yml`, `release.yml`, `android-ui.yml` (emulators API 26/29/35 + screenshots), `security.yml` |
| `docs/releases/` | Release notes (`1.4.0.md`, `1.4.1.md`, `1.4.2.md`). Note: `release.yml` only recognizes `windows`, `desktop`, `windows-extensions` in `<!-- release-platforms: ... -->`; anything else defaults to `scope=all` |

---

## 3. Current Live Production State

| Component | Live URL / Version | Status |
|---|---|---|
| **Latest published GitHub Release** | **`v1.4.2`** (tag `a2207e9`, commit `f6b734e`, run `52754780011`) | ✅ Published (**13/13 jobs green**: Windows, Linux, Android, Browser Extensions, all checks) |
| **Website** | `https://ratatoskr.hivenest.ir` (Worker `ratatoskr-site`, last deployed `49685ece-a9dd-43c0-909b-ea7248e9097b`) | ⏳ Local `site.config.json` & `android-home-1.4.1.webp` updated to **`1.4.2`** — run `cd website; npm run deploy` to push live (Worker also refreshes links live from GitHub Releases API) |
| **Sync Worker** | `https://ratatoskr-sync.sajjad-kazemi-edu.workers.dev` (D1 `ratatoskr-sync`, ID `1aee1922-01fa-49d6-b04f-cf6bc94ef20d`, binding `DB`, `ALLOWED_ORIGINS="https://ratatoskr.hivenest.ir"`, Version ID `97d613fc-c614-408e-860e-6b685a49fda4`) | ✅ Live (`GET /` and `GET /health` return `{"ok":true,"service":"ratatoskr-sync"}`) |
| **Google Search Console** | HTML tag `l3wIUGH4iZydM-CIxb_RLOVZA_2qkaVyMDiuvq00uzw` verified; `/sitemap.xml` submitted | ✅ `Success` — 8 discovered pages |
| **Telegram bot promo** | `https://t.me/ratatoskrdlbot` | ✅ Linked on website card, footer, guides, and README |
| **Cloudflare Account** | `sajjad.kazemi.edu@gmail.com` (`29dab81db949743646b76d7b213a054b`) | Logged in via user's terminal (`wrangler`) |

Note: `website/src/assets/android-home-1.4.1.webp` was updated in `618268b` with the fixed RTL ETA (`۲ دقیقه باقی مانده`) capture from green run `52719163711`, and `website/site.config.json` is synced to `v1.4.2`; run `cd website; npm run deploy` to publish both immediately.

---

## 4. Open Maintenance Items (Resolved vs Remaining)

### Resolved — `Release v1.4.2` (`52754780011`)
- Fixed all 5 stale `R.string.app_name` references in `android/app/src/test/java/app/ratatoskr/android/AppearanceLifecycleTest.kt` (lines `104, 112, 132, 135, 181`) → `R.string.brand_theme` in commit `f6b734e`.
- Force-moved tag `v1.4.2` (`a2207e9`); **Release run `52754780011` passed 13/13 jobs and published `v1.4.2`**.
- `Android UI` emulators (API 26, 29, 35) passed on `52719163711` and `52720939667`.

### Open — `Security` workflow (`52720939633`)
- `cargo audit` failed with advisories on locked transitive crates:
  - `cookie` → `RUSTSEC-2026-0594` (upgrade to `>=0.18.3`)
  - `libsqlite3-sys` → `RUSTSEC-2026-0459` (upgrade to `>=0.39.0`)
  - `quinn-proto` → `RUSTSEC-2026-0523`, `RUSTSEC-2026-0524` (upgrade to `>=0.11.19`)
  - `quinn-udp` → `RUSTSEC-2026-0538` (upgrade to `>=0.5.16, <0.6.0` or `>=0.6.3`)
  - `rustls` → `RUSTSEC-2026-0348`, `RUSTSEC-2026-0349` (upgrade to `>=0.23.46`)
  - Yanked warnings: `serde_derive 1.0.229`, `yoke-derive 0.8.3`
- **Caution:** Do NOT blindly run bare `cargo update` without verifying `tauri-build` stays `>=2.7.1` (and does NOT jump to `2.8.1` unless upgrading the full Tauri/GTK stack — see §5!). Update only the targeted crates minimally and verify `cargo check --workspace --locked` + `cargo clippy`.

---

## 5. Critical Local & CI Gotchas

1. **Why `src-tauri/Cargo.toml` pins `tauri-build = "2.7.1"`:**
   - Newer Rust/Cargo on Linux puts `OUT_DIR` at `target/release/build/tauri-app/<hash>/out` (extra nesting level).
   - `tauri-build 2.6.3` hardcoded 3 `.parent()` calls and crashed Linux bundling with `Is a directory (os error 21)` on `dm-native-host`.
   - `tauri-build 2.7.1` (`tauri-utils 2.10.4`) includes `target_dir_from_out_dir()` (dynamic walk up to `build/`).
   - `tauri-build 2.8.1` is **incompatible** with `tauri 2.11.6` (`default_window_icon_from_app_icon_resource` missing), and updating to `tauri 2.13.1` drags in 115 packages (`gtk-sys 0.19`, `webkit2gtk`, `zip 4→9`, `windows 0.62`). Keep `tauri-build 2.7.1` + `tauri 2.11.6` unless intentionally doing a full Tauri minor upgrade.
2. **MSVC linker on Windows (local shell):**
   - `link.exe` is not on default PATH; invoke Cargo via:
     ```powershell
     $vcvars = "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
     cmd.exe /c "call `"$vcvars`" >nul && cargo check --workspace"
     ```
3. **No local Android SDK / Gradle:**
   - Do not try to run `gradle` locally; Java 8 is the only Java on PATH.
   - `gh` CLI **is installed and authenticated** (`gh run list`, `gh run view`, `gh run download`).
   - Android emulator screenshots are captured automatically by `.github/workflows/android-ui.yml` into artifact `android-ui-reports-api-35` (`build/ui-screenshots/ratatoskr-ui-review/*.png`).
   - Python `Pillow 12.3.0` is available locally to convert PNG → WebP.
4. **Local Rust test sandbox quirk:**
   - `dm_system::session_channel::tests::windows_pipe::*` (3 tests) fail in this Windows sandbox with `Access is denied` (code 5). They pass on GitHub Actions.
5. **Website CSP architecture:**
   - `/` and `/fa/` (plus guides) keep strict CSP: `script-src 'self'; style-src 'self'; connect-src 'self'`.
   - `/account*` and `/app*` use route-scoped CSP in `website/worker.mjs` and `website/src/_headers` allowing `connect-src 'self' https: http://localhost:* http://127.0.0.1:*`.
   - **Never add inline `<script>`, `<style>`, or `style="..."` attributes** to any website HTML page.
   - Note: `website/scripts/release-content.mjs` rewrites `#release-downloads` on build; keep standalone cards (`.ios-pwa-card`, `.telegram-bot-card`) **outside** that div.
   - `website/worker.mjs` skips `updateReleaseLinks()` on `/account*` and `/app*`.
6. **Self-hosted sync CORS:**
   - Any user running their own `sync-worker/` on another domain must add `https://ratatoskr.hivenest.ir` to `ALLOWED_ORIGINS`.

---

## 6. Key Architecture & Product Decisions Already Made

- **iOS support:** Clarified that TWA is Android-only. Built an installable bilingual **iOS/Web PWA** at `website/src/app.html` (`app-pwa.css`, `app-pwa.js`, `manifest.webmanifest`, `sw.js` cache `ratatoskr-pwa-v2`).
- **Multi-device sync:** Strictly **optional** and **metadata-only** (`link`, `queue`, `category`, `rule`, `appearance` — recursive forbidden-key rejection blocks `cookie`, `password`, `authorization`, `token`, `secret`, `headers`, etc.).
- **Account signup flow:** Dedicated page at `/account.html` (`account.css`, `account.js`) with **Official Ratatoskr server (Recommended)** default + collapsible **Self-hosted server** option and live `/health` check. Desktop (`SyncSection.tsx`) and Android (`SyncDialog.kt`) share this exact Recommended/Custom UX and link directly to `/account.html?mode=register`.
- **Android security/localization:** `network_security_config.xml` (HTTPS default, localhost/127.0.0.1 allowed), `commons-io:2.18.0`, `android:exported="false"` on `NetworkJobService`, **338/338** exact string key parity between `values/strings.xml` and `values-en/strings.xml`.
- **Frontend build:** `vite.config.ts` splits `vendor-react`, `vendor-icons`, and `vendor-qr` via `rolldownOptions.output.codeSplitting` (main bundle `~407 kB`, zero >500 kB warnings). `vitest.config.ts` excludes `sync-worker/**`.
- **Version consistency script:** `node scripts/verify-release-version.mjs vX.Y.Z` checks `package.json`, `package-lock.json`, `src-tauri/tauri.conf.json`, `src-tauri/Cargo.toml`, `crates/dm-cli/Cargo.toml`, `android/app/build.gradle.kts`, and `docs/releases/X.Y.Z.md`.

---

## 7. Quick Verification Commands (PowerShell 5.1)

```powershell
# Frontend (desktop)
npm test
npm run build

# Website (build + Worker unit tests)
cd website
npm run build
node --test scripts/worker.node.mjs
cd ..

# Sync Worker tests
node --test sync-worker/tests/sync.test.mjs

# Rust checks (needs VS 2022 vcvars64.bat)
$vcvars = "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
cmd.exe /c "call `"$vcvars`" >nul && cargo fmt --all -- --check && cargo check --workspace --locked && cargo clippy -p tauri-app -p dm-system -p dm-cli --all-targets -- -D warnings"

# Release version parity
node scripts/verify-release-version.mjs v1.4.2

# Deploy website (user runs with proxy env if needed)
cd website
npm run sync-release
npm run deploy
```

---

## 8. Remaining Optional Backlog (After `v1.4.2` Ships)

1. Resolve `cargo audit` advisories in `Security` workflow (`52720939633`) — keeping `tauri-build` pinned at `2.7.1` (or upgrading the full Tauri stack intentionally).
2. Real-device acceptance testing:
   - Windows in-app updater (`1.3.7` / `1.4.1` → `1.4.2`).
   - iPhone Safari → `/app.html` → **Add to Home Screen** → login via `/account.html` & sync test.
   - Physical Android install/upgrade check (note: signer matches `1.0.2`/`1.1.1`; `1.2.2` preview cannot upgrade directly).
3. Optional future improvements:
   - Evaluate Android R8 (`isMinifyEnabled = true`) with CI emulator verification.
   - Pin GitHub Actions (`@v4`) to commit SHAs and upgrade deprecated Node 20 / CodeQL v3 actions.
   - Replace `website/src/assets/hero-1.3.7-*.webp` when fresh desktop `1.4.x` captures are taken.
   - Google Search Console: request indexing for `/`, `/fa/`, `/fa/linux-download-manager.html`, `/fa/idm-alternative.html`.
   - Note: `crates/dm-core/src/pac.rs` `PacResolver::answer_for` is sync inside `reqwest::Proxy::custom` and `tool_proxy_for` (already TTL-cached); leave unchanged unless refactoring callers.

---

## 9. Recent Commits (Reverse Chronological)

- `f6b734e` — `fix(android-test): use R.string.brand_theme in AppearanceLifecycleTest` (tag `v1.4.2` / `a2207e9`)
- `618268b` — `release: prepare Ratatoskr 1.4.2 with verified Android UI polish`
- `92cf49b` — `chore(website): sync v1.4.1 release links`
- `7fd5fd8` — `fix(android): polish RTL ETA/theme label, FAB list padding, and stale UI test assertions`
- `58bb13b` — `chore(website): replace Android screenshots with real v1.4.1 API 35 captures`
- `cbe8ca9` — `fix(android-test): update AbEnterUrl onDownload lambda arity in FaithfulDesignTest`
- `284c017` — `release: prepare Ratatoskr 1.4.1`
- `d293ae7` — `chore: polish Android sync server picker, i18n MobileHandoffDialog, and split Vite chunks`
- `40c6714` — `seo(website): add Google Search Console tag and bilingual Linux/IDM guide pages`
- `4d8ef8e` — `seo(website): optimize Persian/English titles, descriptions, hero copy, and Schema.org graph`
- `01b494f` — `feat(website): promote @ratatoskrdlbot Telegram bot`
- `04ad160` — `feat(sync): move account signup to dedicated website page with recommended/custom server picker and fix CSP`
- `9299bb9` — `docs: add iPhone PWA install guide to website and update README for v1.4.0`
- `6ff2647` — `chore(website): sync v1.4.0 release links`
- `9a53f4c` — `fix(linux): lock tauri-build to 2.7.1 and stabilize disk free-space test`
