// POST /api/bouncer/send — ui -> outbox. session cookie (or bearer session).
// body: { "channel": "#chan", "text": "...", "kind": "message" }
// kind: message | action | join | part. "/me ..." text is rewritten to an
// action here as well as in the ui, so either path behaves the same.
// the item is pushed to bouncer:outbox for the daemon to pop. it is NOT
// written to the channel history here: the daemon's ingest of its own echo
// is the single source of truth for the log, so a message can never appear
// twice. the ui renders what you sent optimistically until the echo arrives.

const lib = require('./_lib');

const KINDS = new Set(['message', 'action', 'join', 'part']);

module.exports = async (req, res) => {
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'POST');
    return lib.sendError(res, 405, 'method not allowed');
  }
  if (!lib.requireUi(req, res)) return;
  if (!lib.kvConfigured()) return lib.sendError(res, 503, 'kv not configured');

  let body;
  try {
    body = await lib.readJson(req);
  } catch (e) {
    return lib.sendError(res, e.status || 400, 'invalid json');
  }
  const channel = lib.normalizeChannel(body.channel);
  if (!channel) return lib.sendError(res, 400, 'invalid channel');

  let kind = typeof body.kind === 'string' && KINDS.has(body.kind) ? body.kind : 'message';
  let text = typeof body.text === 'string' ? body.text : '';

  if (kind === 'join' || kind === 'part') {
    text = '';
  } else {
    if (text.startsWith('/me ')) { kind = 'action'; text = text.slice(4); }
    const cleaned = lib.cleanText(text);
    if (cleaned === null) return lib.sendError(res, 400, 'text is required and at most 500 chars');
    text = cleaned;
  }

  const item = { id: lib.newId(), ts: Date.now(), channel, text, kind };
  try {
    await lib.kv('RPUSH', 'bouncer:outbox', JSON.stringify(item));
    await lib.kv('SADD', 'bouncer:channels', channel);
    // the ui list only changes on an explicit join / part from the ui.
    // sending a message to a channel does not add it to the list.
    if (kind === 'join') await lib.kv('SADD', lib.UI_CHANNELS_KEY, channel);
    if (kind === 'part') await lib.kv('SREM', lib.UI_CHANNELS_KEY, channel);
  } catch (e) {
    return lib.sendError(res, e.status || 502, 'kv unavailable');
  }
  return lib.sendJson(res, 200, { ok: true, id: item.id });
};
