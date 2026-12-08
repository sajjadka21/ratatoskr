# Telegram User List Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persist every Telegram user who contacts the bot in the existing SQLite database for future notifications.

**Architecture:** Add a small `UserStore` beside `MediaCache` in `telegram-bot/cache.py`. It creates a `users` table and upserts user IDs with first/last-seen Unix timestamps. Call one shared registration path from `allowed()` before access filtering, so allowed and rejected users are both recorded.

**Tech Stack:** Python 3, stdlib `sqlite3`/`time`, pytest, python-telegram-bot.

**Spec:** `docs/superpowers/specs/2026-12-08-telegram-user-list-design.md`

## Global Constraints

- Store only Telegram user ID and first/last-seen timestamps; never message content or credentials.
- Reuse existing `CACHE_DB_PATH` and Docker `/data` volume; add no service or database configuration.
- Do not add notification delivery, user-facing commands, or admin UI.
- Record users before `ALLOWED_USER_IDS` filtering.

## Review Focus

- User contacts bot with no media cache configured: registration still creates persistent SQLite state.
- Same user sends multiple updates: one row remains and IDs contain no duplicates.
- Database directory does not exist: store creates it like `MediaCache` does.
- User is rejected by `ALLOWED_USER_IDS`: user is still recorded.
- Existing media-cache database: adding the users table does not affect media rows.

---

### Task 1: Add failing `UserStore` tests

**Files:**
- Modify: `telegram-bot/tests/test_cache.py`
- Reference: `telegram-bot/cache.py`

**Interfaces:**
- Produces the required interface for Task 2: `UserStore(path: str)`, `remember(user_id: int, seen_at: int | None = None) -> None`, and `user_ids() -> list[int]`.

- [ ] **Step 1: Write the failing tests**

Add tests that import `UserStore` and prove:

```python
def test_user_store_persists_unique_ids(tmp_path):
    store = UserStore(str(tmp_path / "cache.sqlite3"))
    store.remember(42, seen_at=100)
    store.remember(42, seen_at=200)
    store.remember(43, seen_at=300)

    reopened = UserStore(str(tmp_path / "cache.sqlite3"))
    assert reopened.user_ids() == [42, 43]
```

Also add a test using a nested path to prove the store creates its parent directory.

- [ ] **Step 2: Run tests and verify the expected failure**

Run: `python -m pytest telegram-bot/tests/test_cache.py -q`

Expected: collection fails because `UserStore` is not defined/importable. Do not implement production code before observing this failure.

---

### Task 2: Implement and wire persistent user registration

**Files:**
- Modify: `telegram-bot/cache.py`
- Modify: `telegram-bot/bot.py`
- Modify: `telegram-bot/README.md`
- Modify: `telegram-bot/tests/test_cache.py` only if a test assertion needs correction

**Interfaces:**
- Consumes: Task 1's `UserStore(path)`, `remember(user_id, seen_at=None)`, and `user_ids()` contract.
- Produces: `USER_STORE`, a process-wide `UserStore(CACHE_DB_PATH)` in `bot.py`; future notification code can call `USER_STORE.user_ids()`.

- [ ] **Step 1: Implement `UserStore` in `telegram-bot/cache.py`**

Use the existing `connection()` helper and parent-directory behavior. Create:

```sql
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    first_seen INTEGER NOT NULL,
    last_seen INTEGER NOT NULL
)
```

`remember()` uses `int(time.time())` when `seen_at` is omitted and an `INSERT ... ON CONFLICT(user_id) DO UPDATE` to update only `last_seen`. `user_ids()` returns ascending IDs so callers receive deterministic notification targets.

- [ ] **Step 2: Run cache tests and verify they pass**

Run: `python -m pytest telegram-bot/tests/test_cache.py -q`

Expected: all cache tests pass.

- [ ] **Step 3: Wire registration before access filtering**

Import `UserStore`, instantiate `USER_STORE = UserStore(CACHE_DB_PATH)` independently of `CACHE_CHAT_ID`, and call `USER_STORE.remember(user.id)` at the start of `allowed()` when `effective_user` exists. Keep existing access-denial behavior unchanged. Update the bot module docstring so it no longer claims that nothing about users is stored.

- [ ] **Step 4: Document persistence**

Update `telegram-bot/README.md` to state that `CACHE_DB_PATH` also stores the Telegram user list and must remain on persistent storage for future notifications. Do not add a new environment variable.

- [ ] **Step 5: Run the complete project verification**

Run:

```text
cargo fmt --all
cargo test --workspace
cargo clippy --workspace --all-targets -- -D warnings
cargo check --workspace
npm run build
python -m pytest telegram-bot/tests -q
```

Expected: every command exits successfully. Report any pre-existing failure instead of hiding it.

- [ ] **Step 6: Append changelog entry**

Under `## [Unreleased]` → `### Added` in `CHANGELOG.md`, append:

`- Persist Telegram user IDs in the bot's SQLite database for future notifications.`

- [ ] **Step 7: Review diff**

Run: `git diff --check` and inspect `git diff -- CHANGELOG.md telegram-bot/cache.py telegram-bot/bot.py telegram-bot/README.md telegram-bot/tests/test_cache.py`.

Confirm no credentials, tokens, cookies, or message content are stored or logged.
