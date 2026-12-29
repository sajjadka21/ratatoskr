# Implementation Plan: Download Manager Phases 0-5

## Overview

Preserve the checkpoint architecture while separating persistent task creation from background transfer execution. Rust remains authoritative, task IDs stay stable, and React only projects backend records and events.

## Architecture Decisions

- Reuse schema version 1 because it already represents created and active tasks; do not manufacture an empty migration.
- Put legal lifecycle rules in `dm-common`, atomic persistence transitions in `dm-storage`, orchestration in `dm-core`, serialized contracts in `dm-ipc`, and background spawning in the thin Tauri host.
- Create every task before any network operation. Starting accepts only a persisted task ID.
- Use a task event channel for background progress and terminal refresh signals; React does not infer authoritative lifecycle transitions.

## Task List

### Phase 0: Audit

- [x] Inspect repository, schema, APIs, UI flow, and Git state.
- [x] Verify the implementation against the Current Baseline.
- [x] Run the unmodified checkpoint through the full quality gate.
- [x] Record gaps and the Phase 1 plan.

### Phase 1: Persistent Task Architecture

- [x] Define and test canonical legal transitions.
- [x] Implement and test atomic storage transitions.
- [x] Split create/start service operations and test stable identity/no duplicates.
- [x] Add create/start IPC and background task events.
- [x] Implement Start Now and Download Later UI flow with immediate modal close and row insertion.
- [x] Run the full quality gate and document the result.

## Risks and Mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Duplicate start commands race | Duplicate writes or transfers | Atomically claim `created -> probing` before spawning work. |
| Background task failure is lost | Stale UI or persisted state | Persist failure in `dm-core` and emit a terminal task event. |
| Frontend invents lifecycle state | Rust/React divergence | Return authoritative records and refresh from storage on task events. |
| Source URLs expose signed secrets in logs | Privacy/security issue | Log task IDs and destinations only. |
| Existing user databases break | Data loss | Keep schema version 1 unchanged for Phase 1 and exercise reopen tests. |

## Checkpoint

- [x] All Phase 1 acceptance scenarios pass.
- [x] Formatting, tests, check, strict Clippy, and frontend build pass.
- [x] Phase 1 is committed as one focused, reviewable change.

### Phase 2: Queue Foundation

- [ ] Add queue/priority domain models and schema v2 migration.
- [ ] Add persistent queue assignment, ordering, priority, and state operations.
- [ ] Add the queue runner with queue and host concurrency enforcement.
- [ ] Add queue IPC and background event delivery.
- [ ] Add queue management and Add Download queue UI.
- [ ] Run the Phase 2 gate, review, document, and commit.

## Phase 2 Risks and Mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Two runners start the same task | Duplicate transfer/corruption | Atomically claim `queued -> probing` and keep an in-process queue-runner registry. |
| Queue stop cancels active work without Phase 3 controls | Partial files or invalid state | Stop only new scheduling in Phase 2; let already-active tasks finish. |
| Host limits are bypassed | Server overload | Select candidates by parsed host and active-host counters before claim. |
| Migration damages existing history | Data loss | Use additive schema v2 changes and test v1-to-v2 reopen migration. |
| React becomes authoritative | State divergence | Return and emit Rust-persisted queue/download records for every action. |

## Phase 2 Checkpoint

- [ ] Default and named queues survive reopen.
- [ ] Queued tasks start only through a running queue and retain stable IDs.
- [ ] Queue order, priority, queue concurrency, and host concurrency are tested.
- [ ] Full repository quality gate passes.

### Phase 3: Pause / Resume / Recovery

- [x] Extend canonical lifecycle rules and add task control handles.
- [x] Persist attempts/retry time and recover orphaned tasks at startup.
- [x] Probe validators, preserve partial files, and classify bounded retries.
- [x] Add pause/resume/cancel/retry IPC and UI behavior.
- [x] Run the Phase 3 quality gate and document the boundary.

### Phase 4: Segmented Engine

- [x] Add a schema v4 persistent segment map without changing existing task identity.
- [x] Add deterministic, gap-free segment planning with conservative connection limits.
- [x] Add ranged segment transfer with strict `206` and `Content-Range` validation.
- [x] Persist segment progress and resume completed/partial segments safely after restart.
- [x] Assemble verified segments in order, atomically finalize, and remove segment files.
- [x] Fall back to the existing single-stream engine when range capability is absent or invalid.
- [x] Run focused local HTTP tests, the full quality gate, review, document, and commit.

## Phase 4 Risks and Mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| A server advertises ranges but returns `200` | Corrupt or duplicated bytes | Require `206` and matching `Content-Range` for every segment; discard the segment set and use single stream. |
| Crash leaves inconsistent segment rows/files | Unsafe resume | Persist each segment's offset, compare file length, truncate to the persisted offset, and revalidate source identity before reuse. |
| Segment completion order differs from byte order | Corrupt final file | Assemble only by ordered segment index into one synced temporary file, then rename atomically. |
| Too many connections hurt reliability | Server overload or throttling | Use a bounded segment worker pool and leave adaptive scaling to Phase 5. |
| Legacy databases fail to open | Data loss | Additive v4 migration and reopen tests from v3 with existing task history. |

## Phase 4 Checkpoint

- [x] Existing single-stream and resume behavior remains green.
- [x] Segmented transfers produce byte-identical files under a range-capable server.
- [x] Interrupted segment maps resume without duplicate or overlapping bytes.
- [x] No-range and invalid-range responses safely use single-stream fallback.
- [x] Full repository quality gate passes and the phase is committed.

### Phase 5: Adaptive Connections + Speed

- [x] Add a deterministic adaptive controller for measured throughput,
  diminishing returns, and bounded connection targets.
- [x] Add additive host-profile persistence with safe host-only keys and
  429/503 observations.
- [x] Integrate adaptive targets with the segmented worker pool while
  preserving global, task, queue, and per-host concurrency bounds.
- [x] Add typed server backoff and expose active/max connections and the
  adaptive explanation through IPC and the existing UI events.
- [x] Run focused policy/storage/service/UI tests, the full quality gate,
  review, document, and commit.

## Phase 5 Risks and Mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Extra streams reduce throughput | Server overload or slower downloads | Start at one connection, require measured gains, and cap targets. |
| 429/503 feedback oscillates | Repeated throttling or retries | Exponential bounded backoff and immediate target reduction. |
| Host data leaks sensitive URLs | Privacy/security issue | Persist only normalized hostname and numeric observations; never paths, queries, or headers. |
| Adaptive state bypasses queue limits | Global overload | Derive target from global/task/queue/per-host caps before spawning workers. |

## Phase 5 Checkpoint

- [x] Policy unit tests cover scale-up, stable/diminishing returns, and backoff.
- [x] Host profiles survive migration/reopen without credentials or URL paths.
- [x] Segmented downloads adapt within bounded limits and remain byte-identical.
- [x] IPC/UI show measured active/max connections and a reason string.
- [x] Full repository quality gate passes and the phase is committed.

### Phase 6: Main UX Completion

- [x] Add backend-authoritative restart-from-zero and refresh/properties actions.
- [x] Add Ctrl/Shift multi-select and a contextual bulk action bar.
- [x] Complete task actions, details, speed/ETA, shortcuts, and notifications.
- [x] Run focused UI/backend tests, the full quality gate, review, document,
  and commit.

## Phase 6 Risks and Mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Bulk actions race with running transfers | Invalid transitions or stale rows | Reuse existing typed per-task commands and refresh authoritative records. |
| Restart discards useful bytes unexpectedly | User data loss or confusion | Make restart explicit, clear partial files atomically, and preserve task ID. |
| React selection diverges from backend state | Incorrect action availability | Selection is presentation-only; every mutation goes through Rust commands. |

## Phase 6 Checkpoint

- [x] Restart preserves identity and starts from zero safely.
- [x] Ctrl/Shift multi-select and bulk actions are keyboard accessible.
- [x] Details/context actions expose the complete valid task surface.
- [x] Full repository quality gate passes and the phase is committed.

### Phase 7: Categories / Rules / Scheduler

- [x] Add schema v6 category/rule persistence and built-in categories.
- [x] Evaluate ordered rules during task intake and explain matches.
- [x] Add persistent queue schedules and manual Start Now override.
- [x] Add Categories/Rules/Scheduler UI and completion-action safeguards.
- [x] Run focused tests, the full gate, review, document, and commit.

## Phase 7 Risks and Mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| A rule changes task identity or lifecycle | Corrupt or duplicated rows | Apply only validated metadata before claim; keep Rust as authority. |
| Scheduler starts work outside its window | Unexpected network activity | Persist UTC timestamps, evaluate windows centrally, and honor manual override explicitly. |
| User paths or patterns become unsafe | Wrong destination or privacy leak | Validate Windows paths and keep rule matching data out of logs. |

## Phase 7 Checkpoint

- [x] Categories and rules survive migration/reopen with deterministic order.
- [x] Matching precedence and explanation are tested against real task intake.
- [x] Queues schedule and resume safely across restart.
- [x] Full repository quality gate passes and the phase is committed.

### Phase 8: LinkGrabber / Batch

- [x] Add backend link extraction, normalization, de-duplication, and typed
  inspection IPC.
- [ ] Add dedicated LinkGrabber view, filters, grouping, capability probes,
  and wildcard generation.
- [ ] Run focused tests, the full gate, review, document, and commit.

### Phase 9: Browser Integration

- [x] Add validated browser handoff contract with credential rejection.
- [x] Add Chrome/Edge MV3 extension, Native Messaging host, takeover settings,
  exclusions, threshold, context menu, and popup.

### Phase 10: Resource / Media

- [x] Add safe direct/HLS/DASH/protected-source classification.
- [x] Add safe HLS master manifest parsing; optional FFmpeg finalize remains.

### Phase 11: Post-processing / System / CLI

- [x] Add archive-member traversal guard.
- [ ] Add archive extraction, power actions, tray/startup, CLI, and export.

### Phase 12: Hardening / Benchmark / Release

- [x] Add security boundary tests for intake and archive paths.
- [x] Produce x64 portable, NSIS, MSI, and extension release artifacts.
- [ ] Run large-history/crash benchmarks and final installer security review.

---

# Implementation Plan: Ratatoskr Telegram Bot

## Overview

Turn the existing `telegram-bot/` prototype into a server-hosted Ratatoskr download bot with a durable user flow, mandatory membership in the owner's channel, a private creator/admin panel, dynamic ad management, and an ad-free paid plan. The bot delivers files in Telegram; it does not save them into a user's device Downloads folder. Work proceeds in independently testable milestones. Local implementation and deployment preparation can proceed without server credentials; deployment itself waits until secure server access is available.

## Current Baseline

- `telegram-bot/` already contains a Python Telegram bot using python-telegram-bot and yt-dlp, Docker files, and pure-helper tests.
- Link inspection and quality selection exist, but pending choices, concurrency, and jobs are only in memory.
- There is no persistent user/entitlement store, forced-channel-membership gate, creator panel, ad inventory, or payment integration.
- The current source is separate from the Rust desktop backend. Keep that boundary: the bot is a Telegram delivery service and must not depend on the desktop app database or local UI state.
- Existing repository worktree has unrelated local edits and untracked files. Preserve them and keep this change scoped to `telegram-bot/` and its task documentation.

## Architecture Decisions

- Keep the initial bot implementation in `telegram-bot/`; use its Python/Telegram/yt-dlp stack rather than creating a second application checkout or coupling it to desktop code.
- Add durable SQLite storage on a Docker volume for users, jobs, ad entries, plan configuration, payment records, and entitlements. Keep repository/service boundaries so a later database replacement does not change bot handlers.
- Implement the creator panel inside private Telegram chats, restricted by configured creator Telegram IDs. This avoids exposing a new public web-admin surface.
- Enforce required-channel membership for all users, including paid users. Check at `/start` and again before protected bot actions; if the channel cannot be checked, fail closed and explain how to retry.
- Keep ads empty by default. Creator can add, edit, enable/disable, order, and remove an arbitrary number of ad cards/messages without a code change or redeploy.
- Offer the ad-free plan through manual card-to-card transfer. Create a unique payment request for each Telegram user, require a receipt upload, and leave it pending until a creator verifies the matching deposit in the bank account. A receipt image alone never grants an entitlement. Prevent duplicate transaction references and retain only the minimum receipt data for a limited review period.
- Bound download duration, file size, active jobs, temporary storage, and runtime. Isolate each job's files and clean them after Telegram delivery or failure.
- Keep secrets in server environment/secrets, never in source, SQLite records, or logs. Do not deploy, publish, or request credentials through chat.
- Never persist raw download URLs because query strings may contain access tokens or signed credentials. Persist only safe job metadata; an interrupted in-memory transfer is marked interrupted and the user can resubmit its link.
- Keep recipient card details in private server configuration rather than source control or plaintext database settings; the creator panel may edit non-sensitive plan display values.

## Task List

### Milestone 0: Foundation and operating contract

- [x] Define creator-ID and required-channel configuration, persistent storage path, and Docker deployment shape without collecting secret values. Set actual server values before launch.
- [x] Add SQLite schema and additive version tracking for users, jobs, ads, plan settings, payments, and entitlements.
- [x] Add a fail-closed mandatory channel gate and localized join/recheck UI to every current protected flow.
- [x] Add focused tests for migration, membership statuses/failures, creator-ID checks, and persistence across restart.

### Checkpoint: Foundation

- [x] Existing link/quality helpers still pass focused tests.
- [x] New data survives storage reopen and a non-member/API error is denied by the shared access policy.

### Milestone 1: Reliable download workflow

- [x] Persist safe job metadata and atomic status transitions. Raw links and pending quality choices stay in memory; a restart marks unfinished work interrupted so users can resubmit safely.
- [x] Run downloads outside update handlers with progress updates, cancellation hooks, time limits, and per-user/global concurrency controls.
- [x] Validate public link targets, isolate job directories, enforce the configured upload limit, and clean temporary files after outcomes or restart.
- [x] Send selected media back to the originating Telegram chat and record a safe terminal job state. With the Local Bot API, pass the shared absolute file path instead of uploading a second multipart copy.
- [x] Test the core user flow with mocked Telegram and temporary files; no live bot token is needed.

### Checkpoint: Download flow

- [x] A user can inspect a link, select quality, receive the file, and see a useful failure state.
- [x] Restart, cancellation, oversized files, and concurrent requests are handled without leaving the user stuck busy; live Telegram upload testing remains part of rollout.

### Milestone 2: Creator panel and dynamic ads

- [x] Add a private creator panel with user/job/ad summaries and guarded navigation.
- [x] Add dynamic ad CRUD, ordering, enable/disable, and a safe placement policy; zero ads remains valid.
- [x] Show ads to eligible free-plan users and suppress them for active ad-free entitlements, while retaining the required channel gate.
- [x] Track ad impressions and validate user-managed text and HTTPS URLs. Click tracking is deferred until a public redirect endpoint is added; outgoing ad links currently go directly to their destination.
- [x] Test arbitrary ad counts, edit/delete/order operations, enabled-ad rotation, and creator ID parsing. Full Telegram callback-forgery tests remain a rollout hardening item.

### Milestone 3: Ad-free plan and card-transfer review

- [x] Add creator-editable plan duration, displayed price, and currency; keep the channel join requirement unchanged.
- [x] Create a unique pending payment request tied to the user's stable Telegram ID; require receipt upload and show a clear pending status.
- [x] Let the creator review receipts and approve/reject requests only after checking the actual bank transaction; record reviewer, time, amount, and a unique transaction reference.
- [x] Reject reused transaction references, expire stale requests, and support entitlement expiry and renewal. Admin entitlement revocation/correction is not included yet.
- [x] Test missing receipts, same-price orders from distinct users, duplicate transaction references, approval, rejection, stale receipt cleanup, and entitlement expiry. A screenshot never auto-activates the plan.

### Milestone 4: Deployment, monitoring, and handoff

- [x] Harden Docker runtime and persistent-volume setup; add health/restart checks and safe log redaction. Backup/restore instructions and a container restore test remain pending.
- [x] Document BotFather setup, required channel permissions, creator IDs, channel configuration, and updates. Rollback and database backup/restore instructions remain pending.
- [ ] Verify clean build and tests locally, then deploy only after secure server access is available and validate a real user flow.
- [ ] Provide the user the bot address, admin instructions, operational limits, and backup/update steps.

## Risks and Mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Bot cannot verify channel membership | Users are blocked or bypass the gate | Check membership at each protected boundary; show retry state and test API errors explicitly. |
| Fake or reused transfer receipt | Unpaid user gets an ad-free plan | Receipt is mandatory evidence for review only; activate only after creator checks the real bank account and records a unique transaction reference. |
| Malicious links target server resources | SSRF, resource exhaustion, or unsafe downloads | Preserve public-address checks, revalidate redirects/hosts where possible, bound resource use, and isolate each downloader process/job. |
| Downloads or ads stall the bot | Poor responsiveness | Persist jobs and run work outside update handlers with bounded concurrency and timeouts. |
| Server unavailable or disk fills | Lost jobs or failed deliveries | Persistent volume, quotas, cleanup, health checks, and documented backups. |
| Price/currency/card details not configured | Users cannot complete payment | Keep these creator-configured; do not hard-code financial details or put secrets in chat/source control. |

## Open Questions

- Which channel username or numeric ID should be required, and is the bot already an administrator there?
- What amount, currency unit (toman or rial), duration, and recipient card details should be shown for the ad-free plan? Configure these privately in the creator panel; never send full card credentials in this chat.
- What are the server OS/runtime and secure deployment access method? Do not send secrets in chat; use a scoped key or managed secret channel.
