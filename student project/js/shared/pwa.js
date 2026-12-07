/* ====== PHONE APP: register the service worker (what makes the app installable). There is no floating "Install app" button any more (it sat over
   the page): the browser offers installing by itself, with the install icon in the address bar or "Add to Home screen" in the phone browser's menu. ====== */
(function () {
  if ('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('/sw.js').catch(() => {});
})();
