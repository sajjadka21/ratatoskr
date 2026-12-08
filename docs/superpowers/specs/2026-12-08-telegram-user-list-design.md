# Telegram User List

## Intent
Persist every Telegram user who contacts the bot so later notification features can address them by Telegram ID.

## Design
Add a `users` table to the existing SQLite database used by `MediaCache`. Upsert the effective user's Telegram ID on every update through the existing `allowed()` gate, before `ALLOWED_USER_IDS` filtering. Store only `user_id`, `first_seen`, and `last_seen`; no message content or credentials. Existing `CACHE_DB_PATH` and Docker volume provide persistence.

## Approaches
- In-memory set: rejected because restarts lose users.
- Existing SQLite database: selected because it adds no service, volume, or configuration.
- Separate database: rejected because it adds deployment surface without benefit.

## Scope
Add tested store methods and wire registration into the shared update gate. Do not add notification delivery, user-facing commands, or an admin UI yet.
