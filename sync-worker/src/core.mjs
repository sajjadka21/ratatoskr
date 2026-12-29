const ALLOWED_KINDS = new Set(["link", "queue", "category", "rule", "appearance"]);
const FORBIDDEN_KEY_PATTERN = /^(cookie|cookies|password|passwd|authorization|auth|token|access_token|refresh_token|secret|headers|credentials?)$/i;

const MAX_ITEMS_PER_PUSH = 100;
const MAX_PAYLOAD_BYTES = 16 * 1024;
const MAX_BODY_BYTES = 256 * 1024;
const SESSION_TTL_MS = 30 * 24 * 60 * 60 * 1000;
const PBKDF2_ITERATIONS = 100_000;

function toHex(bytes) {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

function fromHex(hex) {
  if (typeof hex !== "string" || hex.length % 2 !== 0 || !/^[0-9a-f]+$/i.test(hex)) {
    return null;
  }
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i += 1) {
    out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  }
  return out;
}

function timingSafeEqualHex(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

async function sha256Hex(value) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return toHex(new Uint8Array(digest));
}

async function hashPassword(password, saltBytes = crypto.getRandomValues(new Uint8Array(16))) {
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(password),
    "PBKDF2",
    false,
    ["deriveBits"],
  );
  const bits = await crypto.subtle.deriveBits(
    { name: "PBKDF2", salt: saltBytes, iterations: PBKDF2_ITERATIONS, hash: "SHA-256" },
    key,
    256,
  );
  return {
    saltHex: toHex(saltBytes),
    hashHex: toHex(new Uint8Array(bits)),
  };
}

async function verifyPassword(password, saltHex, expectedHashHex) {
  const saltBytes = fromHex(saltHex);
  if (!saltBytes) return false;
  const { hashHex } = await hashPassword(password, saltBytes);
  return timingSafeEqualHex(hashHex, expectedHashHex);
}

function generateToken() {
  return toHex(crypto.getRandomValues(new Uint8Array(32)));
}

function normalizeEmail(raw) {
  if (typeof raw !== "string") return null;
  const email = raw.trim().toLowerCase();
  if (email.length < 5 || email.length > 254) return null;
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return null;
  return email;
}

function validPassword(raw) {
  return typeof raw === "string" && raw.length >= 10 && raw.length <= 256;
}

function containsForbiddenKey(value, depth = 0) {
  if (depth > 8) return true;
  if (!value || typeof value !== "object") return false;
  if (Array.isArray(value)) {
    return value.some((item) => containsForbiddenKey(item, depth + 1));
  }
  for (const [key, nested] of Object.entries(value)) {
    if (FORBIDDEN_KEY_PATTERN.test(key)) return true;
    if (containsForbiddenKey(nested, depth + 1)) return true;
  }
  return false;
}

export function sanitizeSyncItem(raw, nowMs) {
  if (!raw || typeof raw !== "object") {
    return { error: "item must be an object" };
  }
  const kind = raw.kind;
  if (!ALLOWED_KINDS.has(kind)) {
    return { error: "unsupported sync item kind" };
  }
  const itemId = typeof raw.itemId === "string" ? raw.itemId.trim() : "";
  if (!itemId || itemId.length > 128 || /[\u0000-\u001f]/.test(itemId)) {
    return { error: "invalid itemId" };
  }
  const deleted = Boolean(raw.deleted);
  const payload = deleted ? {} : raw.payload;
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    return { error: "payload must be a JSON object" };
  }
  if (!deleted && containsForbiddenKey(payload)) {
    return { error: "payload contains forbidden secret field" };
  }
  if (!deleted && kind === "link") {
    try {
      const parsed = new URL(payload.url);
      if (parsed.protocol !== "https:" && parsed.protocol !== "http:") {
        return { error: "link url must use http or https" };
      }
      if (parsed.username || parsed.password) {
        return { error: "link url must not contain credentials" };
      }
    } catch {
      return { error: "link payload must contain a valid url" };
    }
  }
  const payloadJson = JSON.stringify(payload);
  if (new TextEncoder().encode(payloadJson).byteLength > MAX_PAYLOAD_BYTES) {
    return { error: "payload exceeds 16 KB limit" };
  }
  const updatedAt =
    typeof raw.updatedAt === "number" && Number.isFinite(raw.updatedAt) && raw.updatedAt > 0
      ? Math.min(Math.floor(raw.updatedAt), nowMs + 60_000)
      : nowMs;
  return {
    item: {
      kind,
      itemId,
      payloadJson,
      deleted: deleted ? 1 : 0,
      updatedAt,
    },
  };
}

function corsHeaders(request, allowedOrigins) {
  const origin = request.headers.get("Origin");
  if (!origin) return {};
  const allow =
    allowedOrigins.includes("*") || allowedOrigins.includes(origin) ? origin : null;
  if (!allow) return {};
  return {
    "Access-Control-Allow-Origin": allow,
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
    "Access-Control-Max-Age": "86400",
    Vary: "Origin",
  };
}

function jsonResponse(body, status, headers = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
      ...headers,
    },
  });
}

async function readJsonBody(request) {
  const text = await request.text();
  if (new TextEncoder().encode(text).byteLength > MAX_BODY_BYTES) {
    return { error: "request body too large", status: 413 };
  }
  try {
    return { data: JSON.parse(text) };
  } catch {
    return { error: "invalid JSON body", status: 400 };
  }
}

async function authenticate(request, db, nowMs) {
  const header = request.headers.get("Authorization") || "";
  const match = /^Bearer\s+([0-9a-f]{64})$/i.exec(header.trim());
  if (!match) return null;
  const tokenHash = await sha256Hex(match[1].toLowerCase());
  const row = await db
    .prepare(
      "SELECT s.token_hash, s.user_id, s.device_name, s.expires_at, u.email FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?",
    )
    .bind(tokenHash)
    .first();
  if (!row || row.expires_at <= nowMs) return null;
  return {
    tokenHash: row.token_hash,
    userId: row.user_id,
    email: row.email,
    deviceName: row.device_name,
  };
}

export function createHandler({
  now = () => Date.now(),
  defaultAllowedOrigins = ["https://ratatoskr.hivenest.ir"],
} = {}) {
  return async function handle(request, env) {
    const allowedOrigins = env.ALLOWED_ORIGINS
      ? String(env.ALLOWED_ORIGINS)
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean)
      : defaultAllowedOrigins;
    const cors = corsHeaders(request, allowedOrigins);
    const url = new URL(request.url);
    const path = url.pathname;

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: cors });
    }

    if (request.method === "GET" && (path === "/" || path === "/health")) {
      return jsonResponse({ ok: true, service: "ratatoskr-sync" }, 200, cors);
    }

    const db = env.DB;
    if (!db) {
      return jsonResponse({ error: "sync database is not configured" }, 500, cors);
    }

    const nowMs = now();

    if (request.method === "POST" && path === "/auth/register") {
      const parsed = await readJsonBody(request);
      if (parsed.error) return jsonResponse({ error: parsed.error }, parsed.status, cors);
      const email = normalizeEmail(parsed.data?.email);
      if (!email) return jsonResponse({ error: "invalid email address" }, 400, cors);
      if (!validPassword(parsed.data?.password)) {
        return jsonResponse({ error: "password must be at least 10 characters" }, 400, cors);
      }
      const existing = await db.prepare("SELECT id FROM users WHERE email = ?").bind(email).first();
      if (existing) {
        return jsonResponse({ error: "an account with this email already exists" }, 409, cors);
      }
      const userId = crypto.randomUUID();
      const { saltHex, hashHex } = await hashPassword(parsed.data.password);
      const deviceName = String(parsed.data?.deviceName ?? "").trim().slice(0, 64);
      const token = generateToken();
      const tokenHash = await sha256Hex(token);
      const expiresAt = nowMs + SESSION_TTL_MS;

      await db.batch([
        db
          .prepare(
            "INSERT INTO users (id, email, password_hash, password_salt, created_at) VALUES (?, ?, ?, ?, ?)",
          )
          .bind(userId, email, hashHex, saltHex, nowMs),
        db
          .prepare("INSERT INTO user_sync_state (user_id, latest_revision) VALUES (?, 0)")
          .bind(userId),
        db
          .prepare(
            "INSERT INTO sessions (token_hash, user_id, device_name, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
          )
          .bind(tokenHash, userId, deviceName, nowMs, expiresAt),
      ]);

      return jsonResponse(
        { token, expiresAt, user: { id: userId, email, deviceName } },
        201,
        cors,
      );
    }

    if (request.method === "POST" && path === "/auth/login") {
      const parsed = await readJsonBody(request);
      if (parsed.error) return jsonResponse({ error: parsed.error }, parsed.status, cors);
      const email = normalizeEmail(parsed.data?.email);
      const password = parsed.data?.password;
      if (!email || typeof password !== "string") {
        return jsonResponse({ error: "invalid email or password" }, 401, cors);
      }
      const user = await db
        .prepare("SELECT id, email, password_hash, password_salt FROM users WHERE email = ?")
        .bind(email)
        .first();
      if (!user || !(await verifyPassword(password, user.password_salt, user.password_hash))) {
        return jsonResponse({ error: "invalid email or password" }, 401, cors);
      }
      const deviceName = String(parsed.data?.deviceName ?? "").trim().slice(0, 64);
      const token = generateToken();
      const tokenHash = await sha256Hex(token);
      const expiresAt = nowMs + SESSION_TTL_MS;

      await db
        .prepare(
          "INSERT INTO sessions (token_hash, user_id, device_name, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
        )
        .bind(tokenHash, user.id, deviceName, nowMs, expiresAt)
        .run();

      return jsonResponse(
        { token, expiresAt, user: { id: user.id, email: user.email, deviceName } },
        200,
        cors,
      );
    }

    if (request.method === "POST" && path === "/auth/logout") {
      const session = await authenticate(request, db, nowMs);
      if (!session) return jsonResponse({ error: "unauthorized" }, 401, cors);
      await db.prepare("DELETE FROM sessions WHERE token_hash = ?").bind(session.tokenHash).run();
      return jsonResponse({ ok: true }, 200, cors);
    }

    if (request.method === "GET" && path === "/auth/me") {
      const session = await authenticate(request, db, nowMs);
      if (!session) return jsonResponse({ error: "unauthorized" }, 401, cors);
      return jsonResponse(
        { id: session.userId, email: session.email, deviceName: session.deviceName },
        200,
        cors,
      );
    }

    if (request.method === "POST" && path === "/sync/push") {
      const session = await authenticate(request, db, nowMs);
      if (!session) return jsonResponse({ error: "unauthorized" }, 401, cors);
      const parsed = await readJsonBody(request);
      if (parsed.error) return jsonResponse({ error: parsed.error }, parsed.status, cors);
      const items = parsed.data?.items;
      if (!Array.isArray(items) || items.length === 0) {
        return jsonResponse({ error: "items must be a non-empty array" }, 400, cors);
      }
      if (items.length > MAX_ITEMS_PER_PUSH) {
        return jsonResponse({ error: `maximum ${MAX_ITEMS_PER_PUSH} items per push` }, 400, cors);
      }
      const sanitized = [];
      for (const raw of items) {
        const result = sanitizeSyncItem(raw, nowMs);
        if (result.error) return jsonResponse({ error: result.error }, 400, cors);
        sanitized.push(result.item);
      }

      const state = await db
        .prepare("SELECT latest_revision FROM user_sync_state WHERE user_id = ?")
        .bind(session.userId)
        .first();
      let revision = Number(state?.latest_revision ?? 0);
      const statements = [];
      for (const item of sanitized) {
        revision += 1;
        statements.push(
          db
            .prepare(
              `INSERT INTO sync_items (user_id, kind, item_id, payload_json, deleted, updated_at, revision)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(user_id, kind, item_id) DO UPDATE SET
                 payload_json = excluded.payload_json,
                 deleted = excluded.deleted,
                 updated_at = excluded.updated_at,
                 revision = excluded.revision`,
            )
            .bind(
              session.userId,
              item.kind,
              item.itemId,
              item.payloadJson,
              item.deleted,
              item.updatedAt,
              revision,
            ),
        );
      }
      statements.push(
        db
          .prepare("UPDATE user_sync_state SET latest_revision = ? WHERE user_id = ?")
          .bind(revision, session.userId),
      );
      await db.batch(statements);

      return jsonResponse({ ok: true, accepted: sanitized.length, latestRevision: revision }, 200, cors);
    }

    if (request.method === "GET" && path === "/sync/pull") {
      const session = await authenticate(request, db, nowMs);
      if (!session) return jsonResponse({ error: "unauthorized" }, 401, cors);
      const since = Math.max(0, Number.parseInt(url.searchParams.get("since") || "0", 10) || 0);
      const limit = Math.min(
        500,
        Math.max(1, Number.parseInt(url.searchParams.get("limit") || "200", 10) || 200),
      );
      const result = await db
        .prepare(
          `SELECT kind, item_id, payload_json, deleted, updated_at, revision
           FROM sync_items
           WHERE user_id = ? AND revision > ?
           ORDER BY revision ASC
           LIMIT ?`,
        )
        .bind(session.userId, since, limit)
        .all();
      const rows = result?.results ?? [];
      const items = rows.map((row) => ({
        kind: row.kind,
        itemId: row.item_id,
        payload: JSON.parse(row.payload_json),
        deleted: Boolean(row.deleted),
        updatedAt: row.updated_at,
        revision: row.revision,
      }));
      const latestRevision = items.length ? items[items.length - 1].revision : since;
      return jsonResponse(
        { items, latestRevision, hasMore: rows.length === limit },
        200,
        cors,
      );
    }

    return jsonResponse({ error: "not found" }, 404, cors);
  };
}
