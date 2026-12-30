# Ratatoskr

A modern local-first download manager for Windows, Linux, and Android, with an installable iPhone/Web PWA — Persian first and bilingual.

Named after Ratatoskr, the squirrel of Norse myth who runs up and down the
world tree carrying messages between its top and its roots: this one brings
files down. The command-line tool is `tosk`.

## Current Status

Release `1.4.0` is published for **Windows**, **Linux**, **Android**, and **browser extensions** via GitHub Releases, plus an installable **iPhone / Web app (PWA)** and optional metadata-only sync service.
Persistent tasks, queues, recovery, segmented/resumable transfers, adaptive
connections, categories/rules, schedules, LinkGrabber inspection, browser
handoff validation, media classification, and safety guards are implemented.

## Android

The Android companion lives in `android/` (Kotlin + Jetpack Compose, Android 8+).
Release `1.4.0` ships `Ratatoskr-android.apk` (ARM64) and `Ratatoskr-android-armeabi-v7a.apk`
with shared-link media downloads, named queues, full Persian/English localization,
`network_security_config.xml` (HTTPS default), and optional cross-device sync from Settings.

## iPhone / Web App (PWA)

There is no App Store binary yet; iOS uses the installable Progressive Web App:

1. Open `https://ratatoskr.hivenest.ir/app.html` in **Safari** on your iPhone.
2. Tap **Share → Add to Home Screen**.
3. Open it from your Home Screen and optionally sign in to sync safe metadata across devices.

## Optional Multi-Device Sync

`sync-worker/` provides an optional Cloudflare Workers + D1 sync backend
(`https://ratatoskr-sync.sajjad-kazemi-edu.workers.dev`). Sign-in is strictly
optional and only syncs safe metadata (`link`, `queue`, `category`, `rule`,
`appearance`) — never downloaded files, cookies, passwords, authorization headers,
or access tokens.

## Linux

Packages are built for any 64-bit distribution with
WebKitGTK 4.1: `.deb` (Debian/Ubuntu/Mint), `.rpm` (Fedora/openSUSE/RHEL),
an AppImage, and a plain `.tar.gz` archive that needs neither a package
manager nor AppImage (`./install.sh` adds a menu entry for the current user).
Building locally needs the WebKitGTK development packages
(`libwebkit2gtk-4.1-dev libgtk-3-dev libayatana-appindicator3-dev` on
Debian/Ubuntu), then `bash scripts/fetch-linux-tools.sh` and
`npx tauri build --config src-tauri/tauri.linux.release.json`.

## Website

The landing site at https://ratatoskr.hivenest.ir lives in `website/`: a
Cloudflare Worker with static assets that keeps download links current from
GitHub Releases. Guides: [Linux download manager](https://ratatoskr.hivenest.ir/linux-download-manager.html)
([فارسی](https://ratatoskr.hivenest.ir/fa/linux-download-manager.html)),
[Ratatoskr vs IDM](https://ratatoskr.hivenest.ir/idm-alternative.html)
([فارسی](https://ratatoskr.hivenest.ir/fa/idm-alternative.html)),
and the Telegram bot [`@ratatoskrdlbot`](https://t.me/ratatoskrdlbot).
`cd website && npm ci && npm run build` builds it,
`npm run preview` serves it locally and `npm run deploy` publishes it.

## Architecture

Rust is the authoritative application layer.

React is responsible only for presentation and user interaction.

Main crates:

- dm-common - shared domain types
- dm-core - application and download logic
- dm-storage - SQLite persistence
- dm-ipc - IPC contracts
- dm-native-host - Chrome/Edge/Firefox Native Messaging stdio host
- dm-system - Windows/Linux power, sleep, autostart, browser connector, locating the app
- dm-cli - `tosk`, the command-line tool
- src-tauri - desktop application host

## Development

npm install
npm run tauri dev

Rust quality checks:

cargo fmt --all
cargo test --workspace
cargo clippy --workspace --all-targets -- -D warnings
cargo check --workspace

Frontend build:

npm run build

## Release build

The release command builds the Windows executable plus NSIS and MSI installers:

```powershell
$env:npm_config_prefix = 'C:\Program Files\nodejs'
npm run tauri -- build
```

Outputs are written under `target/release/bundle/`:

- `Ratatoskr_1.4.0_x64-setup.exe` (NSIS installer)
- `Ratatoskr_1.4.0_x64_en-US.msi` (MSI installer)

The installer carries the browser extension folder; release builds made with
`scripts\release.cmd` also carry `dm-native-host.exe` and `tosk.exe`.

## Browser extension

The extension in `browser-extension/` works in Chrome, Edge, Brave and
Firefox. Ratatoskr connects it by itself: every start registers the
`dm-native-host.exe` next to it for the current Windows user. Settings →
Browser extension shows the connection and opens the folder and each
browser's extensions page for loading it. Takeover is off by default, and
cookies, credentials, authorization headers and access tokens are never
stored. See `browser-extension/README.md`.

## Releases and updates

`scripts\release.cmd` builds a signed installer (with the browser connector
and `tosk.exe`) and the `latest.json` installed copies read to update. See
`RELEASING.md`.

## Command line (`tosk`)

Build with `cargo build --release -p dm-cli` and place `tosk.exe` next to the
application. It uses the application's own database and hands every action to
the running application (starting it when needed), so there is one engine and
one record of every download:

```text
tosk add https://example.com/file.iso          # add and start
tosk add --later https://example.com/big.zip   # add, start later
tosk list [--status downloading] [--json]
tosk status 3f2a9c1e
tosk pause|resume|cancel <id>...               # ids may be shortened
tosk pause-all
tosk queue start "Default Queue"
```

## Principles

- Local-first
- No mandatory backend
- Rust owns critical state
- Reliability before feature count
- Never store credentials or browser secrets in logs
- Recovery and correctness are more important than raw feature count

## Android licence

Android is separately licensed under GPL-3.0-only; desktop retains PolyForm Noncommercial. See LICENSES.md and android/NOTICE.
