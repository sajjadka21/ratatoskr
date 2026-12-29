# Ratatoskr Safe Metadata Sync Worker

Cloudflare Workers + D1 backend for optional multi-device login and **safe metadata sync**.

## What it syncs
Only validated, non-secret metadata:
- `link` (`http:` / `https:` URLs without embedded credentials)
- `queue`
- `category`
- `rule`
- `appearance`

## What it rejects and never stores
- Downloaded files
- Cookies, passwords, authorization headers, access/refresh tokens, credentials (recursively rejected on `/sync/push`)
- Plaintext session tokens (only SHA-256 hashes are stored in D1)

## API
- `GET /health`
- `POST /auth/register` — `{ email, password, deviceName? }`
- `POST /auth/login` — `{ email, password, deviceName? }`
- `POST /auth/logout` — `Authorization: Bearer <token>`
- `GET /auth/me` — `Authorization: Bearer <token>`
- `POST /sync/push` — `{ items: [{ kind, itemId, payload, deleted?, updatedAt? }] }`
- `GET /sync/pull?since=<revision>&limit=<1..500>`

## Local test
```sh
node --test tests/sync.test.mjs
```

## Deploy to Cloudflare
1. Create a D1 database: `npx wrangler d1 create ratatoskr-sync`
2. Put the returned `database_id` into `wrangler.jsonc`
3. Apply schema: `npm run db:migrate`
4. Deploy: `npm run deploy`
