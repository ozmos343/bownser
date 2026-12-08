// GET /api/bouncer/users — ui -> kv. session cookie (or bearer session).
//   ?channel=#chan
// the user list lives here, separate from the message log, on purpose:
// the log is history, this is current state. the daemon posts its whole
// membership snapshot to /ingest whenever it changes, and this endpoint
// reads back exactly what was last stored — the ui replaces its whole
// list from each response, never patches it incrementally, so what it
// shows is the state as it stands, or an empty list when nothing has
// been reported yet. updatedAt is the snapshot's timestamp, so the ui
// can say how fresh the list is (and dim it when the daemon is offline).

const lib = require('./_lib');

module.exports = async (req, res) => {
  if (req.method !== 'GET') {
    res.setHeader('Allow', 'GET');
    return lib.sendError(res, 405, 'method not allowed');
  }
  if (!lib.requireUi(req, res)) return;
  if (!lib.kvConfigured()) return lib.sendError(res, 503, 'kv not configured');

  const q = lib.queryOf(req);
  const channel = q.channel ? lib.normalizeChannel(q.channel) : null;
  if (!channel) return lib.sendError(res, 400, 'channel is required');

  try {
    const raw = await lib.kv('GET', lib.usersKey(channel));
    let stored = null;
    try { stored = raw ? JSON.parse(raw) : null; } catch { stored = null; }
    const users = stored && Array.isArray(stored.users) ? stored.users : [];
    const updatedAt = stored && Number.isFinite(Number(stored.ts)) ? Number(stored.ts) : null;
    return lib.sendJson(res, 200, {
      ok: true,
      channel,
      users,
      count: users.length,
      updatedAt,
      ageMs: updatedAt ? Date.now() - updatedAt : null,
    });
  } catch (e) {
    return lib.sendError(res, e.status || 502, 'kv unavailable');
  }
};
