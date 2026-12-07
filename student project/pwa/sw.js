/* Campus service worker: lets phones install the app. Pages and data always come from the server (nothing is cached), so nobody sees stale marks or notices;
   with no connection the app shows a short "you are offline" page instead of the browser's error. */
const OFFLINE = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Campus</title>'
  + '<body style="font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:90vh;margin:0;background:#F7F8FC;color:#1f2937;text-align:center">'
  + '<div><div style="width:64px;height:64px;border-radius:16px;background:#3D5EE1;color:#fff;font:700 34px system-ui;display:grid;place-items:center;margin:auto">C</div>'
  + '<h2>You are offline</h2><p>Campus needs a connection to the college server.<br>Check your Wi-Fi or data, then try again.</p>'
  + '<button onclick="location.reload()" style="padding:10px 22px;border:0;border-radius:8px;background:#3D5EE1;color:#fff;font-size:16px">Try again</button></div>';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  if (e.request.mode !== 'navigate') return;                       // only page loads; API calls and files go straight to the server
  e.respondWith(fetch(e.request).catch(() => new Response(OFFLINE, { headers: { 'Content-Type': 'text/html; charset=utf-8' } })));
});
