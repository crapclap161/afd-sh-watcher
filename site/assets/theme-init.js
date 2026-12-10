/* Läuft synchron im <head>, vor dem ersten Rendering (kein Flackern). Standard = Systemeinstellung. */
(function () {
  var KEY = 'afd-monitor-theme', mode = null;
  try { var v = localStorage.getItem(KEY); if (v === 'light' || v === 'dark') mode = v; } catch (e) {}
  var dark = mode ? mode === 'dark' : !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
})();
