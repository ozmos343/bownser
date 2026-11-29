// scripts/outbox-poller.mjs — the daemon side of the outbox, as a runnable sketch.
// it peeks at /api/bouncer/outbox, hands each item to sendToIrc(), and acks
// only the items that were actually sent. by default it runs in dry-run mode:
// it logs what it WOULD send and acks nothing, so you can watch the flow
// without losing messages. pass --live once sendToIrc() is wired to your irc
// client, and only then will it ack.
//
//   BOUNCER_BASE_URL=https://casuconsulto.click BOUNCER_API_TOKEN=... node scripts/outbox-poller.mjs
//   ... --live   (actually send + ack)
//
// no dependencies, node >= 18. the irc part is intentionally yours: plug in
// whatever client your daemon already uses (raw tcp, irc-framework, etc.)
// where sendToIrc() is marked below. everything else — polling, acking,
// backoff on errors — is done.

const BASE = (process.env.BOUNCER_BASE_URL || 'https://casuconsulto.click').replace(/\/$/, '');
const TOKEN = process.env.BOUNCER_API_TOKEN || '';
const LIVE = process.argv.includes('--live');
const INTERVAL_MS = 2000;

if (!TOKEN) {
  console.error('BOUNCER_API_TOKEN is not set.');
  process.exit(1);
}
if (!LIVE) console.log('dry-run: peeking only, acking nothing. pass --live to send + ack.');

async function api(path, opts = {}) {
  const res = await fetch(BASE + path, {
    ...opts,
    headers: { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json', ...(opts.headers || {}) },
  });
  if (!res.ok) throw new Error(`${path} -> http ${res.status}`);
  return res.json();
}

// --- wire this to your irc client. throw on failure so the item is not acked.
async function sendToIrc(item) {
  // example shape: { id, ts, channel: '#chan', text: 'hi', kind: 'message' }
  // kind is message | action (/me) | join | part.
  console.log(`[irc] ${item.kind} ${item.channel}: ${item.text}`);
  throw new Error('sendToIrc() is not wired yet — edit scripts/outbox-poller.mjs');
}

let stopped = false;
process.on('SIGINT', () => { stopped = true; console.log('\nstopping…'); });

while (!stopped) {
  try {
    const { items } = await api(`/api/bouncer/outbox?limit=20`);
    const acked = [];
    for (const item of items || []) {
      if (LIVE) {
        try {
          await sendToIrc(item);
          acked.push(item.id);
        } catch (e) {
          console.error(`send failed for ${item.id}, leaving it queued: ${e.message}`);
        }
      }
    }
    if (acked.length) {
      const r = await api('/api/bouncer/ack', { method: 'POST', body: JSON.stringify({ ids: acked }) });
      console.log(`acked ${r.acked.length}, missing ${r.missing.length}`);
    }
  } catch (e) {
    console.error(`poll error: ${e.message} — retrying in ${INTERVAL_MS}ms`);
  }
  await new Promise((r) => setTimeout(r, INTERVAL_MS));
}
