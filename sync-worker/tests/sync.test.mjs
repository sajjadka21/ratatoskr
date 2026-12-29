import assert from "node:assert/strict";
import test from "node:test";
import { createHandler, sanitizeSyncItem } from "../src/core.mjs";

/** Minimal in-memory D1-compatible mock covering the exact queries used by core.mjs. */
function createMockDb() {
  const users = new Map();
  const usersByEmail = new Map();
  const sessions = new Map();
  const revisions = new Map();
  const syncItems = new Map();

  const keyFor = (userId, kind, itemId) => `${userId}\0${kind}\0${itemId}`;

  function statement(sql, args = []) {
    const normalized = sql.replace(/\s+/g, " ").trim();
    return {
      bind(...values) {
        return statement(sql, values);
      },
      async first() {
        if (normalized.startsWith("SELECT id FROM users WHERE email = ?")) {
          const id = usersByEmail.get(args[0]);
          return id ? { id } : null;
        }
        if (normalized.startsWith("SELECT id, email, password_hash, password_salt FROM users WHERE email = ?")) {
          const id = usersByEmail.get(args[0]);
          return id ? users.get(id) : null;
        }
        if (normalized.startsWith("SELECT s.token_hash, s.user_id, s.device_name, s.expires_at, u.email FROM sessions")) {
          const session = sessions.get(args[0]);
          if (!session) return null;
          const user = users.get(session.user_id);
          return user ? { ...session, email: user.email } : null;
        }
        if (normalized.startsWith("SELECT latest_revision FROM user_sync_state WHERE user_id = ?")) {
          return { latest_revision: revisions.get(args[0]) ?? 0 };
        }
        throw new Error(`Unhandled first(): ${normalized}`);
      },
      async all() {
        if (normalized.includes("FROM sync_items WHERE user_id = ? AND revision > ?")) {
          const [userId, since, limit] = args;
          const rows = [...syncItems.values()]
            .filter((row) => row.user_id === userId && row.revision > since)
            .sort((a, b) => a.revision - b.revision)
            .slice(0, limit);
          return { results: rows };
        }
        throw new Error(`Unhandled all(): ${normalized}`);
      },
      async run() {
        if (normalized.startsWith("INSERT INTO users")) {
          const [id, email, password_hash, password_salt, created_at] = args;
          users.set(id, { id, email, password_hash, password_salt, created_at });
          usersByEmail.set(email, id);
          return { success: true };
        }
        if (normalized.startsWith("INSERT INTO user_sync_state")) {
          revisions.set(args[0], 0);
          return { success: true };
        }
        if (normalized.startsWith("INSERT INTO sessions")) {
          const [token_hash, user_id, device_name, created_at, expires_at] = args;
          sessions.set(token_hash, { token_hash, user_id, device_name, created_at, expires_at });
          return { success: true };
        }
        if (normalized.startsWith("DELETE FROM sessions WHERE token_hash = ?")) {
          sessions.delete(args[0]);
          return { success: true };
        }
        if (normalized.startsWith("INSERT INTO sync_items")) {
          const [user_id, kind, item_id, payload_json, deleted, updated_at, revision] = args;
          syncItems.set(keyFor(user_id, kind, item_id), {
            user_id,
            kind,
            item_id,
            payload_json,
            deleted,
            updated_at,
            revision,
          });
          return { success: true };
        }
        if (normalized.startsWith("UPDATE user_sync_state SET latest_revision = ? WHERE user_id = ?")) {
          revisions.set(args[1], args[0]);
          return { success: true };
        }
        throw new Error(`Unhandled run(): ${normalized}`);
      },
    };
  }

  return {
    prepare: (sql) => statement(sql),
    async batch(statements) {
      for (const stmt of statements) {
        await stmt.run();
      }
    },
  };
}

function makeRequest(path, { method = "GET", body, token, origin } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  if (origin) headers.Origin = origin;
  return new Request(`https://sync.example.com${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

test("register, me, login, and logout lifecycle", async () => {
  const env = { DB: createMockDb(), ALLOWED_ORIGINS: "https://ratatoskr.hivenest.ir" };
  const handle = createHandler({ now: () => 1_700_000_000_000 });

  const reg = await handle(
    makeRequest("/auth/register", {
      method: "POST",
      body: { email: "User@Example.com", password: "very-strong-password", deviceName: "Windows" },
      origin: "https://ratatoskr.hivenest.ir",
    }),
    env,
  );
  assert.equal(reg.status, 201);
  assert.equal(reg.headers.get("Access-Control-Allow-Origin"), "https://ratatoskr.hivenest.ir");
  const regJson = await reg.json();
  assert.equal(regJson.user.email, "user@example.com");
  assert.match(regJson.token, /^[0-9a-f]{64}$/);

  const dup = await handle(
    makeRequest("/auth/register", {
      method: "POST",
      body: { email: "user@example.com", password: "another-strong-password" },
    }),
    env,
  );
  assert.equal(dup.status, 409);

  const me = await handle(makeRequest("/auth/me", { token: regJson.token }), env);
  assert.equal(me.status, 200);
  const meJson = await me.json();
  assert.equal(meJson.email, "user@example.com");

  const badLogin = await handle(
    makeRequest("/auth/login", {
      method: "POST",
      body: { email: "user@example.com", password: "wrong-password" },
    }),
    env,
  );
  assert.equal(badLogin.status, 401);

  const login = await handle(
    makeRequest("/auth/login", {
      method: "POST",
      body: { email: "user@example.com", password: "very-strong-password", deviceName: "iPhone" },
    }),
    env,
  );
  assert.equal(login.status, 200);
  const loginJson = await login.json();

  const logout = await handle(
    makeRequest("/auth/logout", { method: "POST", token: loginJson.token }),
    env,
  );
  assert.equal(logout.status, 200);

  const afterLogout = await handle(makeRequest("/auth/me", { token: loginJson.token }), env);
  assert.equal(afterLogout.status, 401);
});

test("rejects forbidden secret keys and unsafe link URLs", () => {
  const now = 1_700_000_000_000;
  assert.ok(sanitizeSyncItem({ kind: "link", itemId: "1", payload: { url: "https://example.com/file.zip", cookie: "a=b" } }, now).error);
  assert.ok(sanitizeSyncItem({ kind: "rule", itemId: "2", payload: { nested: { authorization: "Bearer x" } } }, now).error);
  assert.ok(sanitizeSyncItem({ kind: "link", itemId: "3", payload: { url: "ftp://example.com/file.zip" } }, now).error);
  assert.ok(sanitizeSyncItem({ kind: "link", itemId: "4", payload: { url: "https://user:pass@example.com/file.zip" } }, now).error);
  assert.ok(sanitizeSyncItem({ kind: "unknown", itemId: "5", payload: {} }, now).error);
  assert.equal(sanitizeSyncItem({ kind: "link", itemId: "6", payload: { url: "https://example.com/file.zip", title: "Archive" } }, now).error, undefined);
});

test("delta sync and multi-tenant isolation", async () => {
  const env = { DB: createMockDb() };
  const handle = createHandler({ now: () => 1_700_000_000_000 });

  const alice = await (
    await handle(
      makeRequest("/auth/register", {
        method: "POST",
        body: { email: "alice@example.com", password: "alice-password-123" },
      }),
      env,
    )
  ).json();

  const bob = await (
    await handle(
      makeRequest("/auth/register", {
        method: "POST",
        body: { email: "bob@example.com", password: "bob-password-1234" },
      }),
      env,
    )
  ).json();

  const unauth = await handle(makeRequest("/sync/pull?since=0"), env);
  assert.equal(unauth.status, 401);

  const push1 = await handle(
    makeRequest("/sync/push", {
      method: "POST",
      token: alice.token,
      body: {
        items: [
          { kind: "link", itemId: "l1", payload: { url: "https://example.com/a.zip", title: "A" } },
          { kind: "queue", itemId: "q1", payload: { name: "Night", maxConcurrent: 2 } },
        ],
      },
    }),
    env,
  );
  assert.equal(push1.status, 200);
  const push1Json = await push1.json();
  assert.equal(push1Json.accepted, 2);
  assert.equal(push1Json.latestRevision, 2);

  // Bob must see zero of Alice's items.
  const bobPull = await (await handle(makeRequest("/sync/pull?since=0", { token: bob.token }), env)).json();
  assert.equal(bobPull.items.length, 0);

  // Alice updates l1 as deleted tombstone and pulls delta since rev 2.
  await handle(
    makeRequest("/sync/push", {
      method: "POST",
      token: alice.token,
      body: { items: [{ kind: "link", itemId: "l1", deleted: true }] },
    }),
    env,
  );
  const aliceDelta = await (
    await handle(makeRequest("/sync/pull?since=2", { token: alice.token }), env)
  ).json();
  assert.equal(aliceDelta.items.length, 1);
  assert.equal(aliceDelta.items[0].itemId, "l1");
  assert.equal(aliceDelta.items[0].deleted, true);
  assert.equal(aliceDelta.latestRevision, 3);
});
