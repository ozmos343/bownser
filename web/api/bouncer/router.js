// /api/bouncer/router — the single bouncer serverless function.
// every bouncer url rewrites here (see vercel.json) with ?route=<name>:
// the hub is on vercel's hobby plan, capped at 12 functions, and the
// bouncer alone used to be 11 files (7 routes + 4 push routes). the
// handlers live in this same dir as underscore-prefixed modules —
// vercel does not make functions out of _-prefixed files, the same
// convention _lib.js and _push.js already rely on — and this file
// dispatches to them by the route param. the public urls never change:
// /api/bouncer/ingest, /messages, /users, /send, /outbox, /ack, /auth,
// /status, /push/config, /push/subscribe, /push/unsubscribe all still
// answer at their own urls, so the daemon and the ui need no changes.
// /api/bouncer/push/test is gone entirely (removed dec 9, 2026 —
// oz: not necessary): it 404s now, and the ui no longer offers it.
const lib = require('./_lib');

const ROUTES = {
  ack: './_ack',
  auth: './_auth',
  ingest: './_ingest',
  messages: './_messages',
  outbox: './_outbox',
  send: './_send',
  status: './_status',
  'push-config': './_push-config',
  'push-subscribe': './_push-subscribe',
  'push-unsubscribe': './_push-unsubscribe',
};

module.exports = async (req, res) => {
  const q = lib.queryOf(req);
  const route = typeof q.route === 'string' ? q.route : '';
  const handlerPath = ROUTES[route];
  if (!handlerPath) return lib.sendError(res, 404, 'unknown bouncer route');
  return require(handlerPath)(req, res);
};
