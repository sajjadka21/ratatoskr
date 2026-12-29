# Download Manager — Product Feature Lock v1.0 + Codex Execution Contract

**Date:** 2026-09-21  
**Current clean checkpoint:** `1728b6b` — `feat: add smart download input settings and history removal`  
**Platform priority:** Windows 10/11  
**Stack:** Rust + Tauri 2 + React + TypeScript + Vite + SQLite  
**Product direction:** a modern, faster, more reliable, cleaner successor to classic IDM-style download managers — not a visual clone.

## 1. Product Goal

Build a Windows-first download manager that combines the strongest practical ideas from IDM, XDM, FDM, JDownloader, and modern managers, while improving reliability, measurable speed, UX, transparency, appearance, local-first privacy, and extensibility.

Do not make unverifiable “500% faster” style marketing claims. Benchmark the engine honestly against its own single-stream mode.

## 2. Product Principles — LOCKED

- Rust owns authoritative download state.
- React is presentation and user interaction only.
- Every download is a persistent Download Task before it starts.
- Creating a task must never implicitly require a network request.
- Starting a download must not keep an Add Download modal open.
- Download work continues independently in the background.
- All state transitions are persisted.
- No duplicate DB record when a created/queued task starts.
- No data-destructive schema resets. Use migrations.
- No fake progress.
- No silent corruption on resume.
- Fall back safely when a server does not support ranges.
- Retry policies must be bounded.
- Respect 429/503 responses and server instability.
- UI stays responsive regardless of number of tasks.
- No mandatory telemetry.
- No DRM bypass.

## 3. Current Baseline — PRESERVE

The repository already contains Tauri 2, React/TypeScript/Vite, Rust workspace crates (`dm-common`, `dm-core`, `dm-storage`, `dm-ipc`, `src-tauri`), SQLite persistence, single-stream HTTP/HTTPS downloads, progress events, persistent history, main list, search/status filters, details panel, context menu, open/reveal/copy actions, Remove from History, optional Remove + Delete File, Add Download modal, automatic URL extraction, automatic Single vs Batch detection, dedupe, Settings, and persistent Clipboard/Manual input mode.

Clipboard mode extracts only valid HTTP/HTTPS URLs. Manual mode opens Add Download empty. Single/Batch detection remains automatic in both modes.

The previously discussed “create task without starting” change has not yet been applied after checkpoint `1728b6b`; Codex must implement it in Phase 1.

## 4. Canonical State Machine

Use:
`created -> probing -> queued/downloading -> paused/retrying -> finalizing -> completed`
with terminal/alternate states `failed` and `cancelled`.

Rules:
- Download Later => `created`
- Add to Queue => `queued`
- Start Now => `created -> probing -> downloading`
- A task keeps the same ID for its whole lifetime.
- Starting an existing task never creates another record.
- Illegal state transitions return typed errors.

## 5. Smart Add / Intake — LOCKED UX

Settings input preference:
- Clipboard: clicking Add Download reads Clipboard, extracts valid HTTP/HTTPS URLs only, ignores surrounding text, deduplicates.
- Manual: opens empty.

In both modes:
- one unique valid link => Single
- two or more => Batch
- invalid => actions disabled
- no manual Single/Batch switch

Primary control:
`[ Start Download ] [▼]`

Dropdown:
- Start Now
- Download Later
- Add to Queue >
- Create Queue & Add
- Schedule…

For batch, apply actions to all selected/valid URLs.

After successful task creation:
- close modal immediately
- return to main page
- show task rows immediately
- run background download only when Start Now is chosen

## 6. Task Management — REQUIRED

Per task when valid:
Start, Pause, Resume, Cancel, Retry, Restart from zero, Download Later, Move to Queue, Remove from Queue, Change Queue, Change Priority, Open File, Show in Folder, Copy URL, Copy Path, Refresh Source URL, Properties, Remove from History, Remove + Delete File.

Bulk actions:
Start, Pause, Resume, Retry, Cancel, Move to Queue, Change Priority, Remove, Clear Completed.

Support Ctrl/Shift multi-select and a contextual bulk action bar.

## 7. Queue System — REQUIRED

Persistent queue model:
- ID
- name
- enabled
- running/stopped
- sort/order
- max concurrent tasks
- optional per-host concurrency
- default priority
- optional speed profile
- optional schedule
- timestamps

Required:
- Default Queue
- named user queues
- drag/drop ordering
- move up/down/top/bottom
- priorities: low/normal/high/very-high
- start/stop/pause/resume queue
- per-queue concurrency
- per-host concurrency cap
- persistent order
- batch assignment
- create queue from Add Download

Queued tasks may only start through the queue runner.

## 8. Scheduler — REQUIRED

Per queue:
- start date/time
- stop date/time
- one-time
- daily
- selected weekdays
- repeating schedule
- active time window
- manual Start Now override
- queue concurrency
- queue speed profile

Completion actions:
- do nothing
- notify
- exit app
- sleep
- hibernate
- shutdown

Power actions require explicit opt-in. Support prevent-sleep while active.

## 9. Download Engine — REQUIRED

HTTP/HTTPS:
- redirects
- Content-Disposition
- UTF-8 filenames
- sanitization
- collision handling
- cookies
- Referer
- custom User-Agent
- Basic auth
- proxies
- timeouts
- retries
- Content-Length
- MIME
- ETag
- Last-Modified
- Range detection
- capability probing

Do not rely only on HEAD. Use HEAD when useful, then fallback to tiny GET / `Range: bytes=0-0`, and verify `206` + `Content-Range`. If ranges are unsupported, safely use single-stream.

Segmented engine:
- custom Rust implementation; do not replace with aria2
- configurable max connections
- dynamic segments
- rebalance when segments finish unevenly
- connection reuse where possible
- corruption-safe `.part`/segment strategy
- bounded memory
- disk backpressure
- persistent segment map
- real byte-range based progress
- safe finalization

## 10. Explainable Adaptive Connections — SIGNATURE FEATURE

Track:
- max configured connections
- active connections
- throughput history
- short-term throughput
- connect/RTT signal where available
- retries/errors
- HTTP status patterns
- host behavior
- diminishing returns

Behavior:
- start conservatively
- scale up when extra streams materially improve throughput
- scale down when gains disappear
- scale down on instability
- strongly back off on 429
- back off on 503
- honor per-host caps
- persist useful host profile locally when appropriate

UI examples:
- `4 connections · increasing — throughput improved`
- `8 → 4 connections · server returned 429`
- `2 connections · server limit detected`
- `1 connection · Range not supported`
- `6 connections · no gain from additional streams`

## 11. Pause / Resume / Crash Recovery — NON-NEGOTIABLE

Persist:
- byte ranges/segments
- temp path
- total size
- ETag
- Last-Modified
- final URL
- Range support
- attempts
- task/queue state
- timestamps

Resume must validate remote identity. Never append blindly if content changed.

On app startup, interrupted active states must become recoverable states, not phantom “Downloading” rows.

## 12. Retry / Failure Handling

- configurable retry count
- exponential backoff + jitter
- retry countdown
- classify retryable vs permanent failures
- separate network/HTTP/disk/permission/validation/user-cancel errors
- retry after connectivity returns where sensible

Do not blindly retry auth failures, permanent 4xx, invalid URLs, disk full, access denied, or cancellation.

## 13. Speed Control

Global profiles:
- Unlimited
- Balanced
- Limited
- Custom

Support:
- global cap
- task cap
- queue cap
- max simultaneous downloads
- max connections/task
- per-host rules

Balanced mode should reserve bandwidth for normal browsing.

## 14. Categories / Smart File Management

Built-ins:
Applications, Archives, Documents, Video, Audio, Images, Other.

Category properties:
- name
- extensions
- MIME patterns
- default directory
- optional host patterns
- priority
- optional queue

Auto selection precedence:
explicit rule -> MIME -> extension -> host rule -> Other.

## 15. Rules Engine / Host Rules

Match:
- domain
- URL pattern
- extension
- MIME
- size
- category

Actions:
- destination
- category
- queue
- priority
- max connections
- max host concurrency
- speed cap
- browser takeover allow/deny

UI must explain why a rule matched.

## 16. LinkGrabber / Batch Intake

Dedicated LinkGrabber view.

Inputs:
- clipboard/manual mixed text
- pasted HTML/source
- dropped text files
- browser extension
- page resource scan

Features:
- URL extraction
- dedupe
- normalization
- host/type filters
- search
- select all/none
- capability/online probe
- size/filename preview when known
- grouping/packages
- destination/category/queue
- Start Now / Later / Queue
- sequential/wildcard URL generator

Never launch hundreds of URLs as uncontrolled parallel downloads.

## 17. Browser Integration — REQUIRED

Priority:
1. Chrome
2. Edge
3. Firefox

Use extension + Native Messaging.

Features:
- intercept eligible downloads
- right-click Download with app
- selected-link batch handoff
- configurable takeover
- minimum size threshold
- excluded sites/types
- force/bypass modifiers
- extension popup status
- active downloads
- quick pause/resume/open app
- safe reconnect

Preserve safe request context when permitted: URL, referrer, filename hint, UA, selected headers. Treat cookies/credentials as sensitive and do not persist indiscriminately.

## 18. Resource / Media Detection

Unprotected media only.

Resource sniffer:
- video
- audio
- images
- direct resources
- filters by MIME/type/size/resolution/host

Streaming:
- HLS
- DASH
- quality selection
- audio/video pairing
- optional FFmpeg mux/finalize

Flow:
Detect -> variants -> choose -> create normal task(s) -> download -> mux/finalize.

Explicitly detect unsupported/protected media. No DRM bypass.

## 19. Refresh Link / Expired Session Recovery

Allow replacement source URL for signed/expired links.

Before reusing partial bytes, verify size/validators/content compatibility. Otherwise require restart from zero.

## 20. Post-processing

Optional:
- notification
- integrity check
- open file/folder
- archive extraction
- antivirus scan
- custom command

Archive:
- built-in ZIP where practical
- optional external 7-Zip integration for RAR/7z

Optional Windows Defender scan.

Never auto-delete archives or auto-execute binaries by default.

## 21. Integrity / Safety

Validate:
- expected byte count
- segment coverage
- no overlapping/corrupt final ranges
- disk writes
- free disk space when size known

Optional SHA-256 when hash provided.

Filename conflict:
- Auto rename `(1)` default
- Ask
- Overwrite
- Skip

Support safe Windows long paths and prevent path traversal.

## 22. Main UI — LOCKED DIRECTION

Dark charcoal/navy modern Windows utility.
Compact, restrained blue accent, subtle depth, no excessive glass, no giant mobile-style cards.

Sidebar:
- All Downloads
- Active
- Queued
- Completed
- Failed
- Categories
- Queues
- LinkGrabber
- Settings

Top:
- page title
- search
- aggregate speed
- Add Download
- optional Pause All / Resume All

Row:
- icon
- filename
- host
- progress
- downloaded/total
- speed
- ETA
- status
- queue/priority hint
- compact action menu

Status colors:
blue active, green completed, red failed, amber paused/warning, gray queued.

## 23. Details Panel

Show:
filename, source/resolved URL, destination, MIME, total/downloaded, progress, speed, smoothed ETA, status, queue, priority, current/max connections, Range support, ETag, Last-Modified, attempts, timestamps, errors, adaptive explanation.

Actions:
Start/Pause/Resume, Cancel, Retry, Restart, Open, Reveal, Copy URL/Path, Refresh Link, Move Queue, Properties, Remove.

Optional segment map.

## 24. Dashboard / Statistics

Downloads remains default screen.

Dashboard can show:
- aggregate speed
- active/queued/completed/failed counts
- bytes today
- throughput chart
- recent completions

Stats must come from real engine data.

## 25. Windows Integration

- system tray
- minimize to tray
- close behavior setting
- start with Windows
- native notifications
- taskbar progress where practical
- prevent sleep
- optional sleep/hibernate/shutdown actions
- keyboard shortcuts

Suggested:
Ctrl+N Add, Ctrl+F Search, Space Pause/Resume, Delete Remove, Ctrl+A Select all, Esc close overlay, Ctrl+, Settings.

## 26. CLI

Same engine/state:
- add URL
- add --later URL
- list
- pause/resume/cancel/retry ID
- queue add/move/start/stop
- status

Do not create another download DB.

## 27. Settings Sections

General:
startup, tray, close behavior, notifications, theme, language.

Add Download:
Clipboard/Manual, conflict policy, default destination, default action.

Downloads:
simultaneous tasks, max connections, adaptive on/off, retry, timeouts, temp dir.

Speed:
profiles and custom cap.

Browser:
browsers, takeover, threshold, file types, exclusions, shortcuts.

Categories.
Queues & Scheduler.
Network: system proxy, HTTP proxy, SOCKS5, auth where applicable.
Media: resource detection, FFmpeg.
Post-processing.
Advanced: diagnostics, logs, import/export/reset.

## 28. Notifications

Notify for completed, batch completed, failed, queue completed, scheduler issue, disk-space issue. Group batch notifications and make notification level configurable.

## 29. Search / Sort / Filters

Search filename, host, URL, destination.

Sort name, time, size, status, speed, progress, queue, priority.

Filter active, queued, paused, completed, failed, category, host, queue.

## 30. Performance Requirements

Engine:
- do not write DB on every chunk
- coalesce progress persistence
- bounded events/channels
- avoid holding DB locks during network work
- efficient IO and bounded buffers
- connection reuse
- no full-file memory allocation

UI:
- smooth with hundreds/thousands of history rows
- virtualize when needed
- debounce search
- avoid rerendering all rows for every chunk

Measure idle CPU/memory, active CPU, DB write rate, UI update rate, throughput, resume correctness.

## 31. Storage Direction

Use migrations.

Likely entities:
- downloads: add queue_id, priority, retries, retry_at, connection settings, category_id, planned destination, source metadata
- download_segments
- queues
- queue ordering/items
- schedules
- categories
- rules
- existing settings

Do not store sensitive credentials plaintext in SQLite. Prefer Windows-protected credential storage / DPAPI-backed handling.

## 32. Protocol Scope

First-class:
- HTTP
- HTTPS

After HTTP engine stabilizes:
- FTP / FTPS as protocol adapters.

Not in core v1:
- BitTorrent
- Magnet
- mandatory cloud account
- public remote control
- DRM circumvention

Keep protocol interfaces extensible.

## 33. Security / Privacy

- local-first
- no mandatory telemetry
- redact secrets from logs
- safe path validation
- no automatic execution of downloads
- explicit opt-in custom commands
- authorized Native Messaging only
- no unauthenticated local HTTP control port
- safe file deletion only
- destructive bulk actions confirmed

## 34. Diagnostics

- app log
- per-download events/errors
- copy diagnostics
- engine/version info
- DB health
- browser integration status
- FFmpeg status

Redact passwords, auth headers, cookies, and secret tokens.

## 35. Testing

Every phase runs:

```powershell
cargo fmt --all
cargo test --workspace
cargo check --workspace
cargo clippy --workspace --all-targets -- -D warnings
npm run build
```

Rust unit tests:
state transitions, queues, settings, retry, adaptive algorithm, segments, migrations.

Local HTTP integration tests:
200, 206, no Range, redirects, Content-Disposition, UTF-8 filename, interruption, pause/resume, restart recovery, ETag same/changed, Last-Modified, 404, 401, 429, 500, 503, slow server, bad length, segmented transfer, retry, cancel.

Storage:
migrations, task/queue/segment persistence, reopen recovery.

Frontend:
build, helpers, IPC names/arguments, critical UI behavior.

## 36. Acceptance Scenarios

A. Start Now -> modal closes -> row appears -> background completes -> Open works.  
B. Download Later -> Created, no transfer -> later Start uses same ID.  
C. Queue -> order/concurrency honored.  
D. Batch -> mixed text + duplicates -> unique tasks only.  
E. Pause/Resume -> restart app -> continue safely.  
F. Crash Recovery -> kill/reopen -> recoverable, no phantom active state.  
G. No Range -> safe single-stream fallback.  
H. Changed ETag -> unsafe resume refused.  
I. Adaptive -> increase when useful, decrease on 429/503/diminishing gain, explain why.  
J. Browser -> handoff works with exclusions/thresholds.  
K. Media -> unprotected HLS/DASH works; protected media explicitly unsupported.

## 37. Differentiators

- no modal babysitting
- Smart Inbox
- stable task identity across Later/Queue/Start
- explainable adaptive connections
- host-aware behavior
- coherent queue/scheduler UX
- failure recovery that explains itself
- compact modern UI
- background-first architecture
- local-first privacy

## 38. Explicit Non-goals

- DRM cracking/bypass
- BitTorrent/Magnet in core v1
- mandatory sign-in/cloud
- telemetry by default
- captcha bypass
- password cracking
- automatic execution of downloaded binaries

# CODEX EXECUTION CONTRACT

Continue the existing repository at checkpoint `1728b6b`.

Do not reinitialize or replace the project. Do not discard working functionality. Do not replace the core downloader with aria2. Rust remains authoritative.

Work phase-by-phase. At each phase:
1. inspect existing files/types;
2. write a short plan to `IMPLEMENTATION_PROGRESS.md`;
3. implement the smallest coherent architecture;
4. format/test/check/clippy/build;
5. fix all failures;
6. update progress;
7. make a focused git commit.

Do not proceed while tests/build fail. Do not leave final locked features as placeholder buttons.

## Phase 0 — Audit
Inspect current repo/schema/API and preserve compatibility.

## Phase 1 — Persistent Task Architecture
Implement create task without start, start existing task by ID, stable ID, Start Now, Download Later, background execution, immediate modal close, immediate list row, no duplicate DB records, lifecycle tests.

## Phase 2 — Queue Foundation
Queues migration, queue IDs/order/priority/default+named queues, runner, global/per-host concurrency, reorder, start/stop, batch->queue, UI.

## Phase 3 — Pause / Resume / Recovery
Control handles, pause/resume, partial persistence, crash recovery, validators, retry state, integration tests.

## Phase 4 — Segmented Engine
Range probe, 206 validation, segment planner, dynamic segments, persistent segment map, safe writes, reuse, finalization, fallback.

## Phase 5 — Adaptive Connections + Speed
Throughput samples, adaptive algorithm, host rules, 429/503 backoff, diminishing returns, global/task/queue limits, explainability UI.

## Phase 6 — Main UX Completion
Split Add action, bulk selection/actions, queue UI, priorities, pause/resume/retry/restart, properties, refresh link, speed/ETA, details, list performance, shortcuts, notifications.

## Phase 7 — Categories / Rules / Scheduler
Categories, smart folders, rules, scheduler, completion actions, sleep prevention, UI/tests.

## Phase 8 — LinkGrabber / Batch
Dedicated view, mixed text/HTML extraction, dedupe, filters, grouping, capability probe, wildcard generator, queue/start/later.

## Phase 9 — Browser Integration
Native Messaging, Chrome MV3, Edge, Firefox, takeover, context menu, selected links, exclusions, thresholds, popup.

## Phase 10 — Resource / Media
Sniffer, HLS, DASH, quality, unprotected streams only, FFmpeg, DRM unsupported handling, normal task integration.

## Phase 11 — Post-processing / System / CLI
Archive extraction, optional Defender, tray/startup/notifications/power actions, CLI, import/export, diagnostics.

## Phase 12 — Hardening / Benchmark / Release
Large-history/large-file/crash tests, profiling, DB/event optimization, security/log review, installer/app metadata, release build, final regression.

# Quality Rules

- No production `unwrap/expect` except documented fatal startup paths.
- Typed errors.
- Storage logic in `dm-storage`.
- canonical models in `dm-common`.
- engine/application logic in `dm-core`.
- serialized contracts in `dm-ipc`.
- Tauri commands thin.
- business logic not in React.
- IPC JS argument casing must match Tauri serialization.
- migrations only; never reset user DB.
- bounded concurrency.
- no DB write per byte/chunk.
- no long SQLite locks across network work.
- cancellation-safe async design.
- secret redaction.
- safe Windows paths.
- preserve current UI language.

# Definition of Done

Feature complete means:
- all locked actions are real, not mock;
- Start/Later/Queue/Pause/Resume/Retry/Cancel work;
- IDs remain stable;
- queue/scheduler survive restart;
- large ranged downloads resume after restart;
- changed server content cannot silently corrupt files;
- segmented/adaptive engine works and is tested;
- browser handoff works;
- LinkGrabber works;
- unprotected HLS/DASH works;
- settings/categories/rules/system integrations work;
- no core flow requires modal waiting;
- all tests/build/clippy pass;
- final working tree is clean;
- `IMPLEMENTATION_PROGRESS.md` documents phases;
- release build is produced.

## Product Positioning

**The reliability and control expected from IDM/JDownloader-class tools, with a modern Windows UI, cleaner batch/queue workflow, local-first architecture, and an adaptive Rust download engine that explains what it is doing.**

Do not clone another product’s UI. Reliability first, then measurable speed, then polish.
