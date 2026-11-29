// POST /api/bouncer/ingest — daemon -> kv. bearer BOUNCER_API_TOKEN.
// body: { "events": [ { channel, nick, text, type?, ts?, id?, direction? } ],
//         "status": { "nick": "...", "server": "...", "ts": 123 } }
// events are appended per channel (RPUSH + LTRIM to the history cap),
// channels are added to the bouncer:channels set, and status (when given)
// refreshes bouncer:status, which is what the ui uses for the online pill.
// no persistent socket: the daemon is a plain https client that posts here.

const lib = require('./_lib');

module.exports = async (req, res) => {
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'POST');
    return lib.sendError(res, 405, 'method not allowed');
  }
  if (!lib.requireDaemon(req, res)) return;
  if (!lib.kvConfigured()) return lib.sendError(res, 503, 'kv not configured');

  let body;
  try {
    body = await lib.readJson(req);
  } catch (e) {
    return lib.sendError(res, e.status || 400, 'invalid json');
  }
  if (!Array.isArray(body.events)) return lib.sendError(res, 400, 'events must be an array');
  if (body.events.length > lib.MAX_EVENTS_PER_INGEST) {
    return lib.sendError(res, 400, `at most ${lib.MAX_EVENTS_PER_INGEST} events per request`);
  }

  const byChannel = new Map();
  let rejected = 0;
  for (const ev of body.events) {
    const msg = lib.normalizeEvent(ev);
    if (!msg) { rejected += 1; continue; }
    if (!byChannel.has(msg.channel)) byChannel.set(msg.channel, []);
    byChannel.get(msg.channel).push(msg);
  }

  const commands = [];
  for (const [channel, msgs] of byChannel) {
    commands.push(['SADD', 'bouncer:channels', channel]);
    commands.push(['RPUSH', lib.channelKey(channel), ...msgs.map((m) => JSON.stringify(m))]);
    commands.push(['LTRIM', lib.channelKey(channel), -lib.MAX_HISTORY, -1]);
  }
  if (body.status && typeof body.status === 'object') {
    const status = {
      nick: typeof body.status.nick === 'string' ? body.status.nick.slice(0, 32) : null,
      server: typeof body.status.server === 'string' ? body.status.server.slice(0, 128) : null,
      ts: lib.normalizeTs(body.status.ts),
    };
    commands.push(['SET', 'bouncer:status', JSON.stringify(status)]);
  }
  if (!commands.length) return lib.sendJson(res, 200, { ok: true, accepted: 0, rejected });

  try {
    await lib.kvPipeline(commands);
  } catch (e) {
    return lib.sendError(res, e.status || 502, 'kv unavailable');
  }
  const accepted = [...byChannel.values()].reduce((n, msgs) => n + msgs.length, 0);
  return lib.sendJson(res, 200, { ok: true, accepted, rejected, channels: [...byChannel.keys()] });
};
