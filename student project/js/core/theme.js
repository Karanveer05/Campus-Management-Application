/* Theme switcher: explicit choice is saved; otherwise follow the OS setting. Loaded in <head> to avoid a flash. */
(function () {
  const KEY = 'sslp_theme';
  const read = () => { try { return localStorage.getItem(KEY); } catch (e) { return null; } };
  const systemDark = () => window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches;
  const current = () => read() || (systemDark() ? 'dark' : 'light');

  function apply(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.content = theme === 'dark' ? '#0E1320' : '#F7F8FC';
    document.querySelectorAll('.theme-toggle:not(.bell)').forEach(b => {
      b.textContent = theme === 'dark' ? '☀️' : '🌙';
      b.title = b.ariaLabel = theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme';
    });
  }
  window.toggleTheme = function () {
    const next = current() === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem(KEY, next); } catch (e) {}
    apply(next);
  };
  window.applyCurrentTheme = () => apply(current());
  apply(current());
  document.addEventListener('DOMContentLoaded', () => apply(current()));
  if (window.matchMedia) matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { if (!read()) apply(current()); });
})();
