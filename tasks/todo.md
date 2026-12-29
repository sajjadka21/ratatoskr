# Phase 0 and Phase 1 Tasks

## Task 0: Audit checkpoint

**Acceptance criteria:**

- [x] Current Git state and checkpoint are recorded.
- [x] Baseline features and Phase 1 gaps are verified against source.
- [x] The complete repository quality gate passes.

**Verification:** repository commands from the master specification.

**Dependencies:** None.

## Task 1: Canonical state transitions

**Acceptance criteria:**

- [x] Legal Phase 1 transitions are explicit in `dm-common`.
- [x] Illegal transitions return a typed error.
- [x] Unit tests cover allowed and rejected transitions.

**Verification:** focused `dm-common` tests, then workspace tests.

**Dependencies:** Task 0.

## Task 2: Atomic storage lifecycle

**Acceptance criteria:**

- [x] A persisted created task can be atomically claimed for start.
- [x] A second claim is rejected without changing identity or adding a row.
- [x] Storage lifecycle tests cover creation, transitions, completion, and failure.

**Verification:** focused `dm-storage` tests, then workspace tests.

**Dependencies:** Task 1.

## Task 3: Create and start service operations

**Acceptance criteria:**

- [x] Creating a task validates locally and performs no network request.
- [x] Starting accepts an existing task ID and preserves it through completion/failure.
- [x] Integration tests prove one database row per task lifecycle.

**Verification:** focused `dm-core` tests against a local HTTP server.

**Dependencies:** Task 2.

## Task 4: Background IPC lifecycle

**Acceptance criteria:**

- [x] Create-task IPC returns an immediately renderable persisted record.
- [x] Start-by-ID claims before background spawn and returns immediately.
- [x] Progress and terminal task events contain no sensitive request context.

**Verification:** Rust tests plus workspace check and strict Clippy.

**Dependencies:** Task 3.

## Task 5: Start Now and Download Later UI

**Acceptance criteria:**

- [x] Both actions create persisted task rows and close the modal immediately.
- [x] Download Later performs no transfer.
- [x] Start Now starts the same IDs in the background and updates rows from backend events.

**Verification:** TypeScript build and Rust lifecycle tests.

**Dependencies:** Task 4.

## Task 6: Phase 1 gate and commit

**Acceptance criteria:**

- [x] All five required commands pass.
- [x] `IMPLEMENTATION_PROGRESS.md` contains final Phase 1 evidence.
- [x] The Phase 1 diff is committed without unrelated files.

**Verification:** Git status and commit inspection.

**Dependencies:** Tasks 1-5.

## Task 7: Queue domain and migration

**Acceptance criteria:**

- [x] Canonical queue state and priority models are serializable and validated.
- [x] Schema v2 creates the Default Queue and adds queue/priority assignment without resetting v1 data.
- [x] Fresh and migrated databases both reopen at schema version 2.

**Verification:** focused `dm-common` and `dm-storage` migration tests.

**Dependencies:** Task 6.

## Task 8: Persistent queue operations

**Acceptance criteria:**

- [x] Named queues can be created/listed and running/stopped state persists.
- [x] Tasks can be enqueued, moved, removed, prioritized, and reordered transactionally.
- [x] Invalid queue/task operations return typed errors.

**Verification:** focused `dm-storage` queue integration tests.

**Dependencies:** Task 7.

## Task 9: Queue runner

**Acceptance criteria:**

- [x] Queued tasks start only through a running queue.
- [x] Per-queue and per-host concurrency limits are enforced.
- [x] Stable IDs and persisted terminal states are preserved.

**Verification:** local HTTP integration tests in `dm-core`.

**Dependencies:** Task 8.

## Task 10: Queue IPC and UI

**Acceptance criteria:**

- [x] Queue list/create/start/stop/assignment/reorder commands are thin Rust-backed IPC.
- [x] Queues are manageable from the sidebar and queued task rows show queue/priority hints.
- [x] Add Download supports adding a batch to the Default Queue or a selected named queue.

**Verification:** workspace Rust tests and `npm run build`.

**Dependencies:** Task 9.

## Task 11: Phase 2 gate and commits

**Acceptance criteria:**

- [x] All five required commands pass.
- [x] Code review has no unresolved required findings.
- [x] Progress documentation and focused Phase 2 commits are complete.

**Verification:** Git status/log inspection.

**Dependencies:** Tasks 7-10.

# Phase 2.5 Tasks: Defect Closure

## Task 12: Restart recovery for orphaned tasks

**Acceptance criteria:**

- [x] Statuses only an executor can own are canonical in `dm-common`.
- [x] Startup returns orphaned rows to an actionable state and explains why.
- [x] Storage tests cover queued and non-queued recovery and the no-op case.

**Verification:** `dm-common` and `dm-storage` tests.

**Dependencies:** Phase 2.

## Task 13: Application-level engine events

**Acceptance criteria:**

- [x] Runner and transfer events are published to the window, not to a per-invoke channel.
- [x] A queue resumed at startup reports progress to the UI.
- [x] Starting an already running queue reuses its runner instead of failing silently.

**Verification:** frontend IPC contract test plus manual runtime check.

**Dependencies:** Task 12.

## Task 14: Queue slot refill and enablement

**Acceptance criteria:**

- [x] A running queue starts newly added work while other transfers are active.
- [x] A disabled queue neither starts nor schedules.
- [x] Local HTTP tests cover both, and fail without the fix.

**Verification:** `dm-core` queue tests.

**Dependencies:** Task 13.

## Task 15: Removable tasks

**Acceptance criteria:**

- [x] Created and queued tasks can be removed.
- [x] The delete is guarded in SQL against a concurrent claim.
- [x] The dialog explains what happens when no file exists yet.

**Verification:** `dm-storage` removal tests.

**Dependencies:** Task 12.

## Task 16: Measured speed and ETA

**Acceptance criteria:**

- [x] Rate and remaining time are measured in the engine, never in React.
- [x] Rows, the details panel and the top bar show real measurements only.
- [x] Meter unit tests cover the first window, smoothing, stalls and unknown totals.

**Verification:** `dm-core` throughput tests and the frontend format tests.

**Dependencies:** Task 13.

## Task 17: Frontend test runner

**Acceptance criteria:**

- [x] `npm test` runs a real suite.
- [x] Helpers and link extraction are covered.
- [x] Command names and argument names are checked against the Rust surface.

**Verification:** `npm test`.

**Dependencies:** None.

# Phase 4 Tasks: Segmented Engine

## Task 18: Segment domain and migration

**Acceptance criteria:**

- [x] Segment status/range models are canonical and validated.
- [x] Schema v4 persists task segment maps and migrates v3 data without reset.
- [x] Segment storage tests cover creation, updates, completion, and reopen.

**Verification:** focused `dm-common` and `dm-storage` tests.

**Dependencies:** Phase 3.

## Task 19: Range segment transfer

**Acceptance criteria:**

- [x] Every segment request requires a matching `206` and `Content-Range`.
- [x] Segment files are bounded, independently resumable, and control-aware.
- [x] Invalid range responses are typed and never appended to existing bytes.

**Verification:** local HTTP tests for valid ranges, ignored ranges, short bodies, and pause/cancel.

**Dependencies:** Task 18.

## Task 20: Segmented service orchestration

**Acceptance criteria:**

- [x] Planner creates gap-free ranges with bounded worker concurrency.
- [x] Segment progress persists and aggregate task progress remains authoritative.
- [x] Ordered assembly is synced and atomically finalized; fallback uses single stream.

**Verification:** end-to-end service tests for completion, interruption/reopen, source change, and fallback.

**Dependencies:** Task 19.

## Task 21: Phase 4 gate and commit

**Acceptance criteria:**

- [x] All five required commands pass.
- [x] Code review has no unresolved required findings.
- [x] Progress documentation and focused Phase 4 commits are complete.

**Verification:** Git status/log inspection and full quality gate.

**Dependencies:** Tasks 18-20.

# Phase 5 Tasks: Adaptive Connections + Speed

## Task 22: Adaptive controller

**Acceptance criteria:**

- [x] Throughput samples produce bounded, deterministic connection targets.
- [x] The controller explains scale-up, stable/diminishing returns, and
  server backoff decisions.
- [x] Unit tests cover conservative start, useful gains, no-gain plateaus,
  and target reduction.

**Verification:** focused `dm-core` adaptive tests.

**Dependencies:** Phase 4.

## Task 23: Host profile persistence

**Acceptance criteria:**

- [x] Additive schema migration stores normalized host-only observations.
- [x] 429/503 counts, preferred cap, and last-seen time survive reopen.
- [x] Credentials, headers, paths, queries, and fragments never enter the
  profile key or persisted value.

**Verification:** `dm-storage` migration/reopen and redaction tests.

**Dependencies:** Task 22.

## Task 24: Adaptive segmented execution

**Acceptance criteria:**

- [x] Segmented workers start conservatively and scale only after measured
  gains, within global/task/queue/per-host bounds.
- [x] 429/503 responses reduce the target and schedule bounded backoff.
- [x] Aggregate progress and final bytes remain authoritative and unchanged.

**Verification:** local HTTP service tests for scale-up, diminishing returns,
  429/503 backoff, and byte-identical completion.

**Dependencies:** Tasks 22-23.

## Task 25: Explainability contract and Phase 5 gate

**Acceptance criteria:**

- [x] IPC progress exposes active/max connections and the adaptive reason.
- [x] Existing UI renders the measured explanation without inventing state.
- [x] All five required commands pass and Phase 5 is committed.

**Verification:** IPC/frontend tests plus the full repository quality gate.

**Dependencies:** Task 24.

# Phase 6 Tasks: Main UX Completion

## Task 26: Restart and task properties

**Acceptance criteria:**

- [x] Restart from zero keeps the task ID and clears partial/segment state.
- [x] Rust validates the operation against the canonical lifecycle.
- [x] Details/context actions expose restart, refresh source, and properties.

**Dependencies:** Phase 5.

## Task 27: Bulk selection and actions

**Acceptance criteria:**

- [x] Ctrl/Shift selection and select-all are keyboard accessible.
- [x] Bulk start/pause/resume/retry/cancel/remove use Rust commands and refresh.
- [x] Queue and priority bulk actions preserve existing queue constraints.

**Dependencies:** Task 26.

## Task 28: Phase 6 gate

**Acceptance criteria:**

- [x] Details/list rows expose measured speed, ETA, status, and valid actions.
- [x] Keyboard shortcuts and notification feedback are covered by tests.
- [x] All five required commands pass and Phase 6 is committed.

**Dependencies:** Task 27.

# Phase 7 Tasks: Categories / Rules / Scheduler

## Task 29: Category and rule persistence

**Acceptance criteria:**

- [x] Schema v6 adds built-ins without resetting existing history.
- [x] Custom categories and ordered rules persist with typed validation.
- [x] Rule actions never store secrets or unvalidated paths.

**Dependencies:** Phase 6.

## Task 30: Rule evaluation and intake application

**Acceptance criteria:**

- [x] Explicit rule -> MIME -> extension -> host -> Other precedence is tested.
- [x] Matching explanations remain available to details/diagnostics.
- [x] Queue, priority, destination, and connection actions are backend-owned.

**Dependencies:** Task 29.

## Task 31: Queue scheduler

**Acceptance criteria:**

- [x] One-time/daily/weekday/repeating windows persist and survive reopen.
- [x] Scheduler starts only eligible queues and manual Start Now overrides safely.
- [x] Completion actions default to no-op and power actions require opt-in.

**Dependencies:** Task 30.

## Task 32: Phase 7 gate

**Acceptance criteria:**

- [x] Categories, rules, scheduler UI, and tests are production-ready.
- [x] All five required commands pass and Phase 7 is committed.

**Dependencies:** Tasks 29-31.

# Phase 8 Tasks: LinkGrabber / Batch

## Task 33: Backend link inspection

**Acceptance criteria:**

- [x] Plain text and pasted HTML links are normalized and de-duplicated.
- [x] Non-HTTP schemes are rejected before intake.
- [x] Host and extension metadata are returned through typed IPC.

## Task 34: LinkGrabber view

**Acceptance criteria:**

- [ ] Dedicated view supports filters, grouping, probes, and wildcard input.
- [ ] Batch Start Now / Later / Queue actions reuse the canonical task API.

**Dependencies:** Task 33.

# Phase 9 Tasks: Browser Integration

## Task 35: Safe browser handoff

**Acceptance criteria:**

- [x] HTTP(S)-only handoff validates and rejects URL credentials.
- [x] Referrer, UA, and filename hints are bounded and not persisted.
- [x] Native Messaging host and Chrome/Edge MV3 browser extensions are packaged.

# Phase 10 Tasks: Resource / Media

## Task 36: Media source classification

**Acceptance criteria:**

- [x] Direct, HLS, DASH, and protected sources are classified in Rust.
- [x] Protected media is reported unsupported without DRM bypass.
- [ ] Manifest parsing, variants, and FFmpeg finalization are implemented.

# Phase 11 Tasks: Post-processing / System / CLI

## Task 37: Safe post-processing boundaries

**Acceptance criteria:**

- [x] Archive member paths reject traversal and absolute destinations.
- [ ] Extraction, power actions, tray/startup, CLI, and import/export ship.

# Phase 12 Tasks: Hardening / Benchmark / Release

## Task 38: Release hardening

**Acceptance criteria:**

- [x] Security boundary tests cover browser, media, link, and archive inputs.
- [x] Installer metadata and x64 release artifacts are produced.
- [ ] Large-history/crash benchmarks and final installer security review are
  complete.

---

# Telegram Bot Tasks

## Milestone 0: Foundation and membership gate

### Task T0.1: Persistent bot records

**Acceptance criteria:**

- [x] SQLite schema and additive migrations persist users, jobs, ads, plan settings, payments, and entitlements.
- [x] Repository tests prove records survive close/reopen and the initial migration is stable.
- [x] Database location is configurable and mounted persistently in Docker.

**Verification:** focused storage tests and a clean bot import/startup using a temporary database.

**Dependencies:** None.

### Task T0.2: Creator authorization and required channel

**Acceptance criteria:**

- [x] Creator IDs are parsed strictly and checked by a dedicated helper for the upcoming private panel.
- [x] Non-members receive a join button and a recheck action before current protected bot features.
- [x] Membership API errors do not grant access; channel verification runs before every current protected flow.

**Verification:** handler tests for member, non-member, restricted, left, missing channel, and Telegram API failure cases.

**Dependencies:** Task T0.1.

### Task T0.3: Foundation checkpoint

**Acceptance criteria:**

- [x] Existing link and quality helpers still pass their tests.
- [x] Migration, creator-ID, and channel-gate policy suites pass without a live token.

**Dependencies:** Tasks T0.1-T0.2.

## Milestone 1: Durable download flow

### Task T1.1: Persisted intake and download jobs

**Acceptance criteria:**

- [ ] Link inspection and quality choices map to durable, expiring jobs with stable identifiers.
- [ ] Repeated callbacks cannot create duplicate downloads.
- [ ] Job state is safe to recover and inspect after bot restart.

**Verification:** unit/integration tests for intake, expiration, callback replay, and reopen recovery.

**Dependencies:** Milestone 0.

### Task T1.2: Bounded downloader workers

**Acceptance criteria:**

- [ ] Downloads run outside Telegram update handlers with per-user and global concurrency limits.
- [ ] Time, duration, output-size, and temporary-storage limits are enforced.
- [ ] Each job has isolated temporary files which are cleaned after success, failure, timeout, or cancellation.

**Verification:** controlled local fixtures and tests for limits, cancellation, cleanup, and worker failure.

**Dependencies:** Task T1.1.

### Task T1.3: Delivery and progress checkpoint

**Acceptance criteria:**

- [ ] User receives status/progress and the selected output in the originating chat.
- [ ] Oversized files and extractor errors produce understandable localized messages.
- [ ] Terminal state is persisted and no user remains stuck as busy.

**Verification:** mocked Telegram delivery tests plus focused downloader tests.

**Dependencies:** Task T1.2.

## Milestone 2: Creator panel and ads

### Task T2.1: Private creator panel

**Acceptance criteria:**

- [ ] Creator can open a private panel and view safe user, job, and ad summaries.
- [ ] Non-creators cannot open or invoke panel actions, including forged callbacks.
- [ ] Panel actions are localized and recover cleanly from stale or invalid callback state.

**Verification:** handler authorization and callback tests.

**Dependencies:** Milestone 1.

### Task T2.2: Dynamic ad inventory

**Acceptance criteria:**

- [ ] Creator can add, edit, preview, reorder, enable/disable, and delete any number of ads without code changes.
- [ ] Empty ad inventory is supported; only eligible free-plan users see enabled ads.
- [ ] Text, buttons, and URLs are safely validated/escaped and delivery/click counts are recorded.

**Verification:** CRUD tests at zero, one, and many entries; selection and premium-suppression tests.

**Dependencies:** Task T2.1.

### Task T2.3: Ads checkpoint

**Acceptance criteria:**

- [ ] Admin changes take effect immediately and survive restart.
- [ ] Paid entitlement suppresses ads but never suppresses the required-channel gate.

**Dependencies:** Task T2.2.

## Milestone 3: Ad-free plan and card-transfer review

### Task T3.1: Plan configuration and entitlements

**Acceptance criteria:**

- [ ] Creator can configure display price, currency, and plan duration.
- [ ] Entitlements have explicit pending/active/expired/revoked states and are restored from persistent records.
- [ ] Free-plan ads and channel requirements follow the saved entitlement state.

**Verification:** time-bound entitlement and plan-configuration tests.

**Dependencies:** Milestone 2.

### Task T3.2: Receipt submission and manual verification

**Acceptance criteria:**

- [ ] Each request has a unique reference tied to the stable Telegram user ID; a receipt upload is required and the request remains pending.
- [ ] Creator can review receipt, amount, payer's optional masked-card details, and actual bank statement before approving or rejecting.
- [ ] A screenshot or uploaded receipt alone never activates the plan; transaction references cannot be reused.
- [ ] Stale requests expire and receipt data is retained only for a bounded review period.

**Verification:** tests for two users with the same plan price, fake/reused receipts, missing receipts, pending state, admin approval/rejection, expiry, and entitlement revocation.

**Dependencies:** Task T3.1 and privately configured transfer details.

### Task T3.3: Card-transfer checkpoint

**Acceptance criteria:**

- [ ] Only an authorized creator can activate an ad-free entitlement after verification.
- [ ] Active users see no ads but remain subject to mandatory channel membership.
- [ ] Plan amount, currency unit, and duration are creator-configured; recipient card details come from private server configuration, not source-code constants or plaintext database settings.

**Dependencies:** Task T3.2.

## Milestone 4: Server operations

### Task T4.1: Safe deployment and recovery

**Acceptance criteria:**

- [ ] Docker uses persistent database storage, bounded writable temp storage, restart policy, and health checks.
- [ ] Setup, update, rollback, backup, and restore steps are documented without embedding secrets.
- [ ] Logs exclude bot tokens, cookies, signed source URLs, and payment secrets.

**Verification:** container build and configuration checks; restore a database backup in a clean test volume.

**Dependencies:** Milestones 0-3.

### Task T4.2: Live rollout

**Acceptance criteria:**

- [ ] Deployment occurs only after secure server access and the real required-channel identifier are configured.
- [ ] A real non-member/member flow and one small authorized download are verified.
- [ ] The user receives admin instructions and operational limits.

**Verification:** supervised smoke test on the configured server.

**Dependencies:** Task T4.1 and secure server access.
