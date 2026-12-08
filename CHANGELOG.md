# Changelog

## [Unreleased]

### Added
- Add a lightweight Dockerfile and bot-only Compose deployment for the Telegram bot.
- Cache Telegram bot media in a private group and forward cached messages for duplicate requests.
- Persist Telegram user IDs in the bot's SQLite database for future notifications.

### Fixed
- Make the Telegram bot's persistent `/data` volume writable by its non-root container user.
- Disable shared media caching when credential-backed downloads use `COOKIES_FILE`.

### Security
- Scope Telegram media-cache keys to requesting user, preventing credential-backed media from crossing users.

## 1.3.7

- Desktop: finished rows offer Show in folder and open on double-click; failures caused by the link itself (expired, 401/403, 404) offer Refresh link instead of Retry, with the reason shown first; Quit moved from the top bar to the sidebar and the command palette.
- Desktop: Persian file names read right to left; the built-in queue is named in the interface language; interface polish from a full Persian/English, light/dark and small-window review (chips, top bar icons, speed placeholder, English plurals, details drawer over the top bar, queue and settings wording, Persian digits, Linux tray wording).

## 1.3.6

- Linux: new .deb, .rpm, AppImage and a distribution-independent .tar.gz archive. Browser connector, login handoff over a private socket, start at sign-in, power actions, keep-awake, free-space checks and finish sounds use Linux facilities; Windows-only options are hidden or worded for Linux.
- Desktop: a failed download's reason stays visible on narrow rows; a view that fails to draw offers a way back instead of an empty window.
- Windows portable and the Linux archive announce new versions and open the download page instead of running an installer.

## 1.3.3

- Windows: image downloads from the browser extension now open Ratatoskr's normal download dialog. Choose the original image or a PNG, JPEG, or WebP copy there; the original is kept, and existing filenames receive a number instead of being overwritten.

## 1.3.2

- Desktop and Android: webpages outside the built-in common-site list are now detected from their response and handed to yt-dlp, so extractor coverage is no longer limited to a manually maintained site allowlist. Direct file responses stay on the native downloader.
- Desktop and Android: detect HTML pages even when a server mislabels them as a binary file, preventing saved PHP/login/error pages from masquerading as video downloads.
- Desktop and Android: add Pinterest pin URLs to the common-site routing and quality-selection hints.
- Android version code 11; Windows and Android share version 1.3.2.

## 1.2.0

- Desktop: the close button (X) now differs from minimising. Minimising never stops anything; X can keep going in the tray, quit, or ask when something is downloading or scheduled (Settings → close button). Existing yes/no choice is respected.
- Desktop: the list refreshes itself every few seconds and when the window returns; Ctrl+R / F5 refresh the list instead of reloading the page.
- Desktop: noticing copied links is now off by default (the browser extension's right-click is the deliberate way in); download rows have a faint band and a hairline between them; many parts scroll inside their own box.

- Android: category filter chips on the list, automatic retry (3 times, 10 s / 30 s / 90 s) after a dropped connection or a busy server, a sound when a download finishes, and "Open with Ratatoskr" for file links.

- Desktop: **Part info** in the download window — the file drawn as one block per connection, filling as it arrives, plus a per-part table and "Resume support".
- Desktop and Android: **plugins** — small JSON rule files (rewrite a link, rename a file, per-site Referer/User-Agent on desktop). Data only, never code. See docs/PLUGINS.md.
- Desktop: a new version now asks first ("Update now / Later / Skip this version") before anything is downloaded; still verified against the app's signing key.
- Android: checks for a new version daily (switchable), asks before downloading, verifies the published SHA-256, then hands the APK to Android's installer, which asks you to confirm.
- Android: a connection that finishes early takes half of the slowest remaining part, so the end of a download is not left to one slow connection.

- Android: direct file downloads use up to 8 connections per file with a per-segment journal (resume after a break), falling back to a single stream when the server has no byte ranges or no file validator.
- Android: Spotify track links are saved as audio (matched on YouTube; Spotify itself is DRM-protected).
- Android: speed, size and time-left on every download, pause/resume all, remove from history, one-tap download for a copied link.
- Android: add many links at once (any pasted text, `file[01-20].jpg` patterns expand), files and videos routed automatically; copied links are offered on open (switchable); finished files are sorted into Video, Music, Archives… folders (switchable). See docs/ANDROID_FEATURES.md for the comparison with ADM.
- Android: one APK per CPU instead of a universal APK (about a third of the size); `Ratatoskr-android.apk` is now the arm64 build.

## 1.0.2

- Android: upgrade yt-dlp/FFmpeg integration to 0.18.1 and rebuild nested WebP libraries from official source for 16 KB memory pages.
- Recursively check all 64-bit native executables/libraries, including ZIP payloads, before publishing.
- Version 1.0.1 was cancelled before publication after the incompatible payloads were detected; its immutable tag is preserved.

## [1.0.1] — 2026-10-01

### Fixed
- Release publication no longer fails on nested Windows artifact folders.
- Android releases require a persistent production signing key and verify the expected certificate and package identity.
- The Windows updater signature, URLs and version numbers are verified before assets are published.
- The full CI checks gate release publication; SHA-256 checksums accompany every asset.

### Changed
- First public Windows installer, MSI, portable ZIP and Android APK release.
- Release limitations, installation instructions and Android debug-build migration are documented in [release notes](docs/releases/1.0.1.md).
