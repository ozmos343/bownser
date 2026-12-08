// GET /api/bouncer/messages — ui -> kv. session cookie (or bearer session).
//   ?channel=#chan&after=<id_or_ts>&limit=100
// no channel: returns just the channel list + daemon status, which is how the
// ui bootstraps (and how it checks the session without a login round-trip).
// after: a unix-ms timestamp returns messages newer than it; an id returns
// messages after that id in list order. limit defaults to 100, max 200.

const lib = require('./_lib');

module.exports = async (req, res) => {
  if (req.method !== 'GET') {
    res.setHeader('Allow', 'GET');
    return lib.sendError(res, 405, 'method not allowed');
  }
  if (!lib.requireUi(req, res)) return;
  if (!lib.kvConfigured()) return lib.sendError(res, 503, 'kv not configured');

  const q = lib.queryOf(req);
  const limitRaw = parseInt(q.limit, 10);
  const limit = Number.isFinite(limitRaw) ? Math.min(Math.max(limitRaw, 1), 200) : 100;
  const channel = q.channel ? lib.normalizeChannel(q.channel) : null;
  if (q.channel && !channel) return lib.sendError(res, 400, 'invalid channel');

  try {
    const [channels, statusRaw] = await lib.kvPipeline([
      // the ui list, not the daemon's full set: only #tcpdirect plus
      // channels oz explicitly joined in the ui. empty set (first run)
      // falls back to just the default, it doesn't leak the daemon's
      // whole channel list into the ui.
      ['SMEMBERS', lib.UI_CHANNELS_KEY],
      ['GET', 'bouncer:status'],
    ]);
    const status = lib.statusOf(statusRaw);
    const uiChannels = (channels || []).sort();
    const out = { ok: true, channels: uiChannels.length ? uiChannels : [lib.DEFAULT_CHANNEL], status, messages: [] };
    if (!channel) return lib.sendJson(res, 200, out);

    const raw = await lib.kv('LRANGE', lib.channelKey(channel), -limit, -1);
    let messages = (raw || []).map((s) => { try { return JSON.parse(s); } catch { return null; } }).filter(Boolean);
    if (q.after !== undefined && q.after !== '') {
      const after = String(q.after);
      if (/^\d+$/.test(after)) {
        const ts = Number(after);
        messages = messages.filter((m) => m.ts > ts);
      } else {
        const idx = messages.findIndex((m) => m.id === after);
        if (idx >= 0) messages = messages.slice(idx + 1);
      }
    }
    out.channel = channel;
    out.messages = messages;
    return lib.sendJson(res, 200, out);
  } catch (e) {
    return lib.sendError(res, e.status || 502, 'kv unavailable');
  }
};
