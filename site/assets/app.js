import { load, loadYears } from './api.js';
import { el, badge, extLink, fmtDate, fmtTime, sourceList, paginate, STATUS, STAGE, LEVEL, KIND } from './render.js';

const KEY = 'afd-monitor-theme';
const mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
function applyTheme(mode) {
  const dark = mode === 'dark' || (mode === 'system' && mq && mq.matches);
  document.documentElement.setAttribute('data-theme-mode', mode);
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
  document.querySelectorAll('.theme button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === mode)));
}
function currentMode() { try { const v = localStorage.getItem(KEY); if (v === 'light' || v === 'dark' || v === 'system') return v; } catch (e) {} return 'system'; }
function setupTheme() {
  const box = document.querySelector('.theme');
  for (const [m, t] of [['light', 'Hell'], ['dark', 'Dunkel'], ['system', 'System']]) {
    const b = el('button', { type: 'button', 'data-mode': m, 'aria-pressed': 'false' }, t);
    b.onclick = () => { try { localStorage.setItem(KEY, m); } catch (e) {} applyTheme(m); };
    box.append(b);
  }
  applyTheme(currentMode());
  if (mq) mq.addEventListener('change', () => { if (currentMode() === 'system') applyTheme('system'); });
  window.addEventListener('storage', e => { if (e.key === KEY) applyTheme(currentMode()); });
}

function status(live, msg) { live.textContent = msg; }
function errorBox(main, e) { main.prepend(el('p', { class: 'notice', role: 'alert' }, 'Daten konnten nicht geladen werden: ' + e.message)); }

function filterBar(fields, onChange) {
  const bar = el('form', { class: 'filters', role: 'search', 'aria-label': 'Filter' });
  const inputs = {};
  for (const f of fields) {
    const input = f.options ? el('select', {}, el('option', { value: '' }, 'alle'), f.options.map(([v, t]) => el('option', { value: v }, t))) : el('input', { type: f.type || 'search' });
    input.addEventListener('input', onChange); inputs[f.key] = input;
    bar.append(el('label', {}, f.label, input));
  }
  const reset = el('button', { class: 'btn', type: 'button' }, 'Zurücksetzen');
  reset.onclick = () => { Object.values(inputs).forEach(i => i.value = ''); onChange(); };
  bar.append(el('label', {}, ' ', reset)); bar.addEventListener('submit', e => e.preventDefault());
  return { bar, val: k => inputs[k].value.trim() };
}

async function banner(main) {
  const h = await load('health.json');
  const last = h.last_success_at ? new Date(h.last_success_at) : null;
  const stale = !last || (Date.now() - last.getTime()) > h.stale_after_hours * 3600 * 1000;
  const bad = Object.entries(h.per_source_status).filter(([, s]) => s.status === 'failed').map(([k]) => k);
  const p = el('p', { class: 'muted' }, 'Letzte erfolgreiche Aktualisierung: ' + fmtTime(h.last_success_at) + '. Nächster geplanter Lauf: ' + fmtTime(h.next_planned_at) + ' (keine Garantie).');
  main.append(p);
  if (stale) main.append(el('p', { class: 'notice' }, last ? 'Hinweis: Die letzte erfolgreiche Aktualisierung ist älter als ' + h.stale_after_hours + ' Stunden.' : 'Hinweis: Es gab noch keinen erfolgreichen Lauf. Die Seite zeigt noch keine Daten.'));
  if (bad.length) main.append(el('p', { class: 'notice' }, 'Quelle(n) mit Abruffehler: ' + bad.join(', ') + '. Vorhandene Daten bleiben erhalten.'));
}

async function pageNews(main, live) {
  const man = await load('manifest.json');
  const stats = el('ul', { class: 'stats' }, [['Meldungen', man.counts.news], ['Vorhaben', man.counts.policies], ...Object.entries(STATUS).map(([k, v]) => [v[0], man.counts.by_status[k] || 0])].map(([t, n]) => el('li', {}, el('strong', {}, String(n)), t)));
  main.append(stats);
  const [news, docs] = await Promise.all([loadYears('news', man.news_years), load('documents.json')]);
  const dm = docs.items;
  const list = el('div', { id: 'list' });
  let page = 1;
  const { bar, val } = filterBar([
    { key: 'q', label: 'Textsuche' }, { key: 'from', label: 'Von', type: 'date' }, { key: 'to', label: 'Bis', type: 'date' },
    { key: 'level', label: 'Ebene', options: Object.entries(LEVEL) },
    { key: 'cat', label: 'Thema', options: [...new Set(news.map(n => n.category).filter(Boolean))].sort().map(c => [c, c]) },
    { key: 'src', label: 'Quelle', options: [...new Set(Object.values(dm).map(d => d.source_id))].sort().map(c => [c, c]) },
  ], () => { page = 1; draw(); });
  function draw() {
    const q = val('q').toLowerCase(), f = val('from'), t = val('to'), lv = val('level'), cat = val('cat'), src = val('src');
    const items = news.filter(n => (!q || (n.title + ' ' + n.summary_de).toLowerCase().includes(q)) && (!f || (n.published_date || '') >= f) && (!t || (n.published_date || '9999') <= t)
      && (!lv || n.government_level === lv) && (!cat || n.category === cat) && (!src || n.evidence.some(r => dm[r.document_id] && dm[r.document_id].source_id === src)));
    status(live, items.length + ' Meldung(en) gefunden. Suche über ' + news.length + ' geladene Meldungen.');
    if (!items.length) { list.replaceChildren(el('p', { class: 'notice' }, news.length ? 'Keine Meldung passt zu den Filtern.' : 'Noch keine veröffentlichten Meldungen. Meldungen erscheinen erst, wenn sie mit Originalbelegen geprüft wurden.')); return; }
    paginate(items, page, 25, list, n => el('article', { class: 'card', id: n.id },
      el('div', { class: 'meta' }, el('span', {}, fmtDate(n.published_date)), el('span', {}, LEVEL[n.government_level]), n.category ? el('span', {}, n.category) : null),
      el('h3', {}, n.title), el('p', {}, n.summary_de), sourceList(n.evidence, dm)), p => { page = p; draw(); });
  }
  main.append(bar, list); draw();
}

async function pagePolicies(main, live) {
  const [pols, docs, man] = await Promise.all([load('policies.json'), load('documents.json'), load('manifest.json')]);
  const dm = docs.items, id = new URLSearchParams(location.search).get('id');
  if (id) {
    const p = pols.items.find(x => x.id === id);
    if (!p) { main.append(el('p', { class: 'notice' }, 'Vorhaben nicht gefunden.'), el('a', { href: 'policies.html' }, 'Zur Liste')); return; }
    const events = (await loadYears('events', man.event_years)).filter(e => e.policy_id === id);
    let asc = true;
    const tl = el('ol', { class: 'timeline' });
    const sortBtn = el('button', { class: 'btn', type: 'button' }, 'Reihenfolge umkehren');
    const draw = () => {
      tl.replaceChildren(...[...events].sort((a, b) => (a.event_date || '9999').localeCompare(b.event_date || '9999') * (asc ? 1 : -1)).map(e =>
        el('li', {}, el('div', { class: 'meta' }, el('strong', {}, fmtDate(e.event_date)), badge(e.resulting_status, e.stage), el('span', {}, e.event_type)),
          el('p', {}, e.description), sourceList(e.evidence, dm))));
    };
    sortBtn.onclick = () => { asc = !asc; draw(); };
    main.append(el('p', {}, el('a', { href: 'policies.html' }, '← Alle Vorhaben')), el('h2', {}, p.title), badge(p.current_status, p.current_stage),
      p.current_stage === 'repealed' ? el('p', { class: 'notice' }, 'Hinweis: Dieses Vorhaben wurde später aufgehoben; der Status „Umgesetzt“ bleibt als Historie sichtbar.') : null,
      el('p', {}, p.short_description), el('p', { class: 'meta' }, el('span', {}, LEVEL[p.government_level]), p.geography ? el('span', {}, p.geography) : null, el('span', {}, 'Instrument: ' + p.instrument)),
      p.actors.length ? el('ul', {}, p.actors.map(a => el('li', {}, a.name + ' – ' + a.role))) : null, el('h3', {}, 'Ereignisse'), sortBtn, tl);
    draw(); status(live, 'Vorhaben geladen.'); return;
  }
  const list = el('div'); let page = 1;
  const { bar, val } = filterBar([{ key: 'q', label: 'Textsuche' }, { key: 'status', label: 'Status', options: Object.entries(STATUS).map(([k, v]) => [k, v[0]]) }, { key: 'level', label: 'Ebene', options: Object.entries(LEVEL) }], () => { page = 1; draw(); });
  function draw() {
    const q = val('q').toLowerCase(), s = val('status'), lv = val('level');
    const items = pols.items.filter(p => (!q || (p.title + ' ' + p.short_description).toLowerCase().includes(q)) && (!s || p.current_status === s) && (!lv || p.government_level === lv));
    status(live, items.length + ' Vorhaben gefunden.');
    if (!items.length) { list.replaceChildren(el('p', { class: 'notice' }, pols.items.length ? 'Kein Vorhaben passt zu den Filtern.' : 'Noch keine Vorhaben erfasst. Vorhaben erscheinen erst nach belegter Prüfung.')); return; }
    paginate(items, page, 25, list, p => el('article', { class: 'card' }, el('div', { class: 'meta' }, badge(p.current_status, p.current_stage), el('span', {}, 'Letztes Ereignis: ' + fmtDate(p.last_event_date)), el('span', {}, LEVEL[p.government_level])),
      el('h3', {}, el('a', { href: 'policies.html?id=' + encodeURIComponent(p.id) }, p.title)), el('p', {}, p.short_description), sourceList(p.latest_evidence, dm)), n => { page = n; draw(); });
  }
  main.append(bar, list); draw();
}

async function pageArchive(main, live) {
  const man = await load('manifest.json');
  main.append(el('p', { class: 'notice' }, 'Das Archiv beginnt frühestens ' + fmtDate(man.backfill_from) + '. Abdeckung und Lücken stehen unter „Quellen“; ein vollständiger Bestand wird nicht versprochen.'));
  const years = man.news_years;
  if (!years.length) { main.append(el('p', { class: 'notice' }, 'Noch keine archivierten Meldungen.')); return; }
  const sel = el('select', {}, years.map(y => el('option', { value: y }, y)));
  const list = el('div'); main.append(el('label', {}, 'Jahr', sel), list);
  const docs = (await load('documents.json')).items;
  async function draw() {
    const items = await loadYears('news', [sel.value]);
    status(live, items.length + ' Meldungen im Jahr ' + sel.value);
    list.replaceChildren(...items.map(n => el('article', { class: 'card' }, el('div', { class: 'meta' }, fmtDate(n.published_date)), el('h3', {}, n.title), el('p', {}, n.summary_de), sourceList(n.evidence, docs))));
  }
  sel.onchange = draw; draw();
}

async function pageSources(main) {
  const [src, h] = await Promise.all([load('sources.json'), load('health.json')]);
  const NAMES = { ok: 'ok', partial: 'teilweise', failed: 'fehlgeschlagen', disabled: 'deaktiviert', never: 'noch nie abgerufen' };
  const t = el('table', {}, el('thead', {}, el('tr', {}, ['Quelle', 'Art', 'Status', 'Letzter Erfolg', 'Letzter Versuch', 'Hinweis'].map(x => el('th', { scope: 'col' }, x)))),
    el('tbody', {}, src.items.map(s => el('tr', {}, el('td', {}, extLink(s.discovery_url, s.name)), el('td', {}, KIND[s.kind] || s.kind), el('td', {}, NAMES[s.status] || s.status),
      el('td', {}, s.last_success_at ? fmtTime(s.last_success_at) : '–'), el('td', {}, s.last_attempt_at ? fmtTime(s.last_attempt_at) : '–'), el('td', {}, [s.note, s.terms_note, s.error ? 'Fehler: ' + s.error : null].filter(Boolean).join(' ') || '–')))));
  main.append(el('div', { style: 'overflow-x:auto' }, t), el('h3', {}, 'Abdeckung'),
    el('ul', {}, Object.entries(h.coverage || {}).map(([k, c]) => el('li', {}, k + ': gewünscht ab ' + fmtDate(c.desired_from) + ', geprüft ' + (c.checked_from ? fmtDate(c.checked_from) + ' bis ' + fmtDate(c.checked_to) : 'noch nichts') + ' (' + c.documents + ' Dokumente). ' + c.gaps))),
    el('h3', {}, 'Betrieb'), el('p', {}, 'Geplante Läufe täglich ' + h.scheduled_times.join(', ') + ' Uhr (' + h.timezone + '). Review-Warteschlange: ' + h.pending_review_count + ', ausstehende Kandidaten: ' + h.queued_count + '. KI-Status: ' + (h.ai_blocked ? 'inaktiv (' + h.ai_blocked + ')' : (h.budget_state && h.budget_state.provider !== 'none' ? 'aktiv' : 'inaktiv')) + '.'));
}

async function init() {
  setupTheme();
  const main = document.querySelector('main'), live = document.getElementById('live');
  const page = document.body.dataset.page;
  try {
    if (page !== 'static') await banner(main);
    if (page === 'news') await pageNews(main, live);
    else if (page === 'policies') await pagePolicies(main, live);
    else if (page === 'archive') await pageArchive(main, live);
    else if (page === 'sources') await pageSources(main);
  } catch (e) { errorBox(main, e); }
  try { const man = await load('manifest.json'); const f = document.getElementById('changed'); if (f) f.textContent = 'Datenstand: ' + fmtTime(man.generated_at); } catch (e) { /* Footer-Hinweis optional */ }
}
init();
