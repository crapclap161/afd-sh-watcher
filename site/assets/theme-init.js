/* Läuft synchron im <head>, vor dem ersten Rendering (kein Flackern). Speichert nur die Theme-Wahl. */
(function () {
  var KEY = 'afd-monitor-theme', mode = 'system';
  try { var v = localStorage.getItem(KEY); if (v === 'light' || v === 'dark' || v === 'system') mode = v; } catch (e) {}
  var dark = mode === 'dark' || (mode === 'system' && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  var r = document.documentElement;
  r.setAttribute('data-theme-mode', mode);
  r.setAttribute('data-theme', dark ? 'dark' : 'light');
})();
