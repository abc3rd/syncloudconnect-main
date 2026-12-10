'use strict';

// Twilio send-service bridge.
// One job: accept an authenticated POST /send and relay it to Twilio's
// Messages API, so callers only ever need the single BRIDGE_KEY instead
// of the Twilio Account SID + Auth Token pair.
//
// All secrets come from environment variables. Nothing is logged except
// method, path and response status — never keys, tokens, or message bodies.

const http = require('node:http');
const crypto = require('node:crypto');

const PORT = process.env.PORT || 3000;
const ACCOUNT_SID = process.env.TWILIO_ACCOUNT_SID || '';
const AUTH_TOKEN = process.env.TWILIO_AUTH_TOKEN || '';
const BRIDGE_KEY = process.env.BRIDGE_KEY || '';
const FROM_NUMBER = process.env.TWILIO_FROM_NUMBER || '+12397851232';

const MAX_BODY_BYTES = 64 * 1024;

function sendJson(res, status, obj) {
  const payload = JSON.stringify(obj);
  res.writeHead(status, {
    'Content-Type': 'application/json',
    'Content-Length': Buffer.byteLength(payload),
  });
  res.end(payload);
}

function keyMatches(provided) {
  if (!BRIDGE_KEY || !provided) return false;
  const a = Buffer.from(provided);
  const b = Buffer.from(BRIDGE_KEY);
  if (a.length !== b.length) return false;
  return crypto.timingSafeEqual(a, b);
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on('data', (chunk) => {
      size += chunk.length;
      if (size > MAX_BODY_BYTES) {
        reject(new Error('body_too_large'));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')));
    req.on('error', reject);
  });
}

async function handleSend(req, res) {
  const auth = req.headers.authorization || '';
  const provided = auth.startsWith('Bearer ') ? auth.slice('Bearer '.length) : '';
  if (!keyMatches(provided)) {
    sendJson(res, 401, { error: 'unauthorized' });
    return;
  }

  let parsed;
  try {
    const raw = await readBody(req);
    parsed = JSON.parse(raw || '{}');
  } catch {
    sendJson(res, 400, { error: 'invalid_json' });
    return;
  }

  const to = typeof parsed.to === 'string' ? parsed.to.trim() : '';
  const body = typeof parsed.body === 'string' ? parsed.body : '';
  if (!to || !body) {
    sendJson(res, 400, { error: 'missing_to_or_body' });
    return;
  }

  if (!ACCOUNT_SID || !AUTH_TOKEN) {
    sendJson(res, 500, { error: 'server_not_configured' });
    return;
  }

  const url = `https://api.twilio.com/2010-04-01/Accounts/${encodeURIComponent(ACCOUNT_SID)}/Messages.json`;
  const form = new URLSearchParams({ From: FROM_NUMBER, To: to, Body: body });
  const basic = Buffer.from(`${ACCOUNT_SID}:${AUTH_TOKEN}`).toString('base64');

  let twilioRes;
  let twilioData;
  try {
    twilioRes = await fetch(url, {
      method: 'POST',
      headers: {
        Authorization: `Basic ${basic}`,
        'Content-Type': 'application/x-www-form-urlencoded',
      },
      body: form.toString(),
    });
    twilioData = await twilioRes.json().catch(() => ({}));
  } catch {
    sendJson(res, 502, { error: 'twilio_unreachable' });
    return;
  }

  if (twilioRes.ok) {
    sendJson(res, 200, {
      sid: twilioData.sid || null,
      status: twilioData.status || null,
      to: twilioData.to || to,
      from: twilioData.from || FROM_NUMBER,
    });
    return;
  }

  // Surface Twilio's error as clean JSON — code and message only, no echo
  // of credentials or request contents.
  sendJson(res, twilioRes.status >= 400 && twilioRes.status < 600 ? twilioRes.status : 502, {
    error: 'twilio_error',
    twilio_code: twilioData.code || null,
    twilio_message: twilioData.message || 'Twilio request failed',
  });
}

const server = http.createServer((req, res) => {
  const path = (req.url || '').split('?')[0];
  let handled;
  if (req.method === 'GET' && path === '/health') {
    sendJson(res, 200, { ok: true });
    handled = 200;
  } else if (req.method === 'POST' && path === '/send') {
    handleSend(req, res)
      .then(() => { handled = res.statusCode; console.log(`${req.method} ${path} -> ${handled}`); })
      .catch(() => {
        if (!res.headersSent) sendJson(res, 500, { error: 'internal_error' });
        console.log(`${req.method} ${path} -> 500`);
      });
    return;
  } else {
    sendJson(res, 404, { error: 'not_found' });
    handled = 404;
  }
  console.log(`${req.method} ${path} -> ${handled}`);
});

server.listen(PORT, () => {
  console.log(`twilio-bridge listening on port ${PORT}`);
});
