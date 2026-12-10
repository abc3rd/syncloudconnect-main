# Twilio Bridge

A tiny send-service that sits in front of Twilio so a caller only needs
**one** key to send an SMS. Twilio itself needs two secrets (Account SID +
Auth Token) on every request; this bridge holds those two on the server and
answers to a single `BRIDGE_KEY` instead. No browser, no console sign-ins.

- `POST /send` — JSON body `{"to": "+1...", "body": "..."}`, header
  `Authorization: Bearer <BRIDGE_KEY>`. Sends via Twilio and returns
  `{"sid": "...", "status": "...", "to": "...", "from": "..."}`.
- `GET /health` — returns `{"ok": true}`, no auth.
- Wrong/missing key → `401`. Missing `to`/`body` → `400`. Twilio errors are
  returned as clean JSON (`twilio_code`, `twilio_message`), never a crash.
- Secrets live only in environment variables. The service never logs keys,
  tokens, or message bodies.

## Deploy on Railway

1. Push this folder (`twilio-bridge/`) to a GitHub repo, or use Railway's
   CLI/GitHub flow to create a new service from this folder.
2. In Railway: **New Project → Deploy from GitHub repo** (or drag in the
   folder with the Railway CLI) and select this service. Railway detects
   Node automatically; the start command is `npm start` (`node server.js`).
   No dependencies to install — it runs on plain Node ≥ 18.
3. In the service's **Variables** tab, set the four environment variables:
   - `TWILIO_ACCOUNT_SID`
   - `TWILIO_AUTH_TOKEN`
   - `BRIDGE_KEY`
   - `TWILIO_FROM_NUMBER` (optional — defaults to `+12397851232`)
4. In **Settings → Networking**, generate a public domain. That public URL
   is the bridge address, e.g. `https://twilio-bridge-production-xxxx.up.railway.app`.
5. Sanity check: open `https://<your-bridge-url>/health` — it should
   return `{"ok":true}`.

## The one thing Brad must do

In the Railway dashboard for this service, paste exactly three values —
once, and never into chat or any file:

1. `TWILIO_ACCOUNT_SID` — from the Twilio Console home page.
2. `TWILIO_AUTH_TOKEN` — from the same Twilio Console page.
3. `BRIDGE_KEY` — invent one long random value (e.g. from a password
   generator). This is the only secret anyone outside Railway ever uses.

(`TWILIO_FROM_NUMBER` can stay unset; the default is the SCR tracked
number, +1 (239) 785-1232.)

## Calling the bridge

```bash
curl -X POST https://<your-bridge-url>/send \
  -H "Authorization: Bearer <BRIDGE_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"to":"+12395550100","body":"Hello from the bridge"}'
```

Response: `{"sid":"SM...","status":"queued","to":"+12395550100","from":"+12397851232"}`

## Local run

```bash
TWILIO_ACCOUNT_SID=... TWILIO_AUTH_TOKEN=... BRIDGE_KEY=... npm start
# listens on $PORT or 3000
```
