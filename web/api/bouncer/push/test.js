// POST /api/bouncer/push/test — ui -> push services. session cookie (or
// bearer session). sends one test notification to every stored
// subscription and reports what each push service answered, by host only
// (full endpoints stay out of the response). a 201 from web.push.apple.com
// or fcm.googleapis.com means the push was accepted for delivery — that is
// the end-to-end proof the VAPID + encryption path works, short of watching
// the phone itself. gone (410/404) subscriptions are pruned, same as in
// the ingest fan-out.
const lib = require('../_lib');
const push = require('../_push');

module.exports = async (req, res) => {
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'POST');
    return lib.sendError(res, 405, 'method not allowed');
  }
  if (!lib.requireUi(req, res)) return;
  if (!lib.kvConfigured()) return lib.sendError(res, 503, 'kv not configured');
  if (!push.vapidConfigured()) return lib.sendError(res, 503, 'push not configured');

  let subs;
  try {
    subs = await push.listSubscriptions();
  } catch (e) {
    return lib.sendError(res, e.status || 502, 'kv unavailable');
  }
  if (!subs.length) return lib.sendJson(res, 200, { ok: true, sent: 0, results: [] });

  const payload = {
    title: 'hardchats — test',
    body: 'push is working. this is a test, not a chat message.',
    channel: null,
    id: `test-${Date.now()}`,
    ts: Date.now(),
    url: '/hardchats/',
  };

  const results = [];
  await Promise.allSettled(subs.map(async ({ raw, sub }) => {
    let host = null;
    try { host = new URL(sub.endpoint).host; } catch { host = 'unknown'; }
    try {
      const r = await push.sendPush(sub, payload);
      if (r.status === 410 || r.status === 404) {
        try { await push.removeSubscription(raw); } catch { /* best-effort */ }
      }
      results.push({ host, status: r.status, ok: r.ok });
    } catch {
      results.push({ host, status: 0, ok: false });
    }
  }));
  const sent = results.filter((r) => r.ok).length;
  return lib.sendJson(res, 200, { ok: true, sent, subscriptions: subs.length, results });
};
