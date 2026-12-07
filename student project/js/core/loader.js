/* ====== VIEW LOADER: pulls each panel's HTML from views/ into #views ======
   Keeps index.html a thin shell. Each panel (auth, teacher, student, overlays) lives in its own file. */

const Views = (() => {
  const FILES = [
    'views/auth/otp-login.html',
    'views/auth/profile-setup.html',
    'views/auth/portal-login.html',
    'views/teacher/teacher.html',
    'views/owner/owner.html',
    'views/student/app.html',
    'views/common/overlays.html',
  ];
  const ready = Promise.all(FILES.map(f => fetch(f).then(r => {
    if (!r.ok) throw new Error(`${f} (${r.status})`);
    return r.text();
  }))).then(parts => {
    document.getElementById('views').innerHTML = parts.join('\n');
    if (window.applyCurrentTheme) window.applyCurrentTheme();
  }).catch(e => {
    const splash = document.getElementById('splash-screen');
    if (splash) splash.innerHTML = '<p style="padding:40px;font-family:sans-serif">Could not load the app screens (' + e.message +
      ').<br>Open the app through the server: <b>http://localhost:8000</b></p>';
    throw e;
  });
  return { ready };
})();
