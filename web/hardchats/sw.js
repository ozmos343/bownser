// hardchats service worker — web push receiver. scope: /hardchats/
// (registered from app.js as /hardchats/sw.js).
// push: shows the notification, and records the receipt in indexeddb so
// the in-page push status line can say when the last push actually
// arrived on this device. notificationclick: focuses the open hardchats
// tab, or opens one.
'use strict';

const DB_NAME = 'hardchats';
const STORE = 'pushlog';

function openDb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains(STORE)) {
        req.result.createObjectStore(STORE, { keyPath: 'ts' });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function recordReceipt(entry) {
  try {
    const db = await openDb();
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readwrite');
      tx.objectStore(STORE).put(entry);
      tx.oncomplete = resolve;
      tx.onerror = () => reject(tx.error);
    });
    // keep only the last 20 receipts.
    const all = await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readonly');
      const req = tx.objectStore(STORE).getAllKeys();
      req.onsuccess = () => resolve(req.result || []);
      req.onerror = () => reject(req.error);
    });
    if (all.length > 20) {
      const db2 = await openDb();
      await new Promise((resolve, reject) => {
        const tx = db2.transaction(STORE, 'readwrite');
        const store = tx.objectStore(STORE);
        for (const key of all.slice(0, all.length - 20)) store.delete(key);
        tx.oncomplete = resolve;
        tx.onerror = () => reject(tx.error);
      });
    }
  } catch { /* receipt logging is best-effort; the notification matters */ }
}

self.addEventListener('push', (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { body: event.data ? event.data.text() : '' };
  }
  const title = data.title || 'hardchats';
  const body = data.body || 'new message';
  const url = data.url || '/hardchats/';
  event.waitUntil(Promise.all([
    recordReceipt({ ts: Date.now(), title, body }),
    self.registration.showNotification(title, {
      body,
      // one tag per message id, so notifications stack instead of
      // collapsing onto each other.
      tag: data.id || undefined,
      icon: '/hardchats/icon-192.png',
      badge: '/hardchats/icon-192.png',
      data: { url },
    }),
  ]));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || '/hardchats/';
  event.waitUntil((async () => {
    const all = await clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const c of all) {
      try {
        if (new URL(c.url).pathname.startsWith('/hardchats')) {
          await c.focus();
          return;
        }
      } catch { /* ignore a client with an unparseable url */ }
    }
    await clients.openWindow(url);
  })());
});
