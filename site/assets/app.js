import { load, loadYears } from './api.js';
import { el, badge, extLink, sectionLabel, fmtDate, fmtTime, sourceList, paginate, STATUS, STAGE, LEVEL, KIND } from './render.js';

const KEY = 'afd-monitor-theme';
const mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
// Standard: Systemeinstellung. Nur wer den Schalter benutzt, speichert eine feste Wahl (hell/dunkel).
function stored() { try { const v = localStorage.getItem(KEY); if (v === 'light' || v === 'dark') return v; } catch (e) {} return null; }
function isDark() { const s = stored(); return s ? s === 'dark' : !!(mq && mq.matches); }
function applyTheme() {
  const dark = isDark();
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
  document.querySelectorAll('.theme button').forEach(b => {
    b.textContent = dark ? '\u2600\uFE0F' : '\uD83C\uDF19';
    b.setAttribute('aria-label', dark ? 'Zum hellen Design wechseln' : 'Zum dunklen Design wechseln');
    b.title = dark ? 'Helles Design' : 'Dunkles Design';
  });
}
function setupTheme() {
  const box = document.querySelector('.theme');
  const b = el('button', { type: 'button' });
  b.onclick = () => { try { localStorage.setItem(KEY, isDark() ? 'light' : 'dark'); } catch (e) {} applyTheme(); };
  box.append(b);
  applyTheme();
  if (mq) mq.addEventListener('change', () => { if (!stored()) applyTheme(); });
  window.addEventListener('storage', e => { if (e.key === KEY) applyTheme(); });
}

function status(live, msg) { live.textContent = msg; }
function errorBox(main, e) { main.prepend(el('p', { class: 'notice', role: 'alert' }, 'Daten konnten nicht geladen werden: ' + e.message)); }

function filterBar(fields, onChange, onReset) {
  const bar = el('form', { class: 'filters', role: 'search', 'aria-label': 'Filter', autocomplete: 'off' });
  const inputs = {};
  for (const f of fields) {
    const input = f.options ? el('select', { autocomplete: 'off' }, el('option', { value: '' }, f.noAll || 'alle'), f.options.map(([v, t]) => el('option', { value: v }, t))) : el('input', { type: f.type || 'search', autocomplete: 'off' });
    input.addEventListener('input', onChange); inputs[f.key] = input;
    bar.append(el('label', { class: f.wide ? 'grow' : null }, f.label, input));
  }
  const reset = el('button', { class: 'btn', type: 'button' }, 'Zurücksetzen');
  reset.onclick = () => { Object.values(inputs).forEach(i => i.value = ''); if (onReset) onReset(); onChange(); };
  bar.append(reset); bar.addEventListener('submit', e => e.preventDefault());
  return { bar, val: k => inputs[k].value.trim(), reset };
}

async function banner(main) {
  const h = await load('health.json');
  const last = h.last_success_at ? new Date(h.last_success_at) : null;
  const stale = !last || (Date.now() - last.getTime()) > h.stale_after_hours * 3600 * 1000;
  const bad = Object.entries(h.per_source_status).filter(([, s]) => s.status === 'failed').map(([k]) => k);
  main.append(el('p', { class: 'updated' }, el('span', {}, 'Letzter erfolgreicher Lauf: ' + fmtTime(h.last_success_at)), el('span', {}, 'Nächster geplanter Lauf: ' + fmtTime(h.next_planned_at) + ' (ohne Gewähr)')));
  if (stale) main.append(el('p', { class: 'notice' }, last ? 'Hinweis: Der letzte erfolgreiche Lauf ist älter als ' + h.stale_after_hours + ' Stunden.' : 'Hinweis: Es gab noch keinen erfolgreichen Lauf.'));
  if (bad.length) main.append(el('p', { class: 'notice' }, 'Quelle(n) mit Abruffehler: ' + bad.join(', ') + '. Vorhandene Daten bleiben erhalten.'));
}

const HINT = 'Unbestätigt: bisher nur Medien- oder Parteiquellen, kein amtlicher Beleg.';

function policyDocs(p, events) {
  const ids = new Set();
  for (const r of [...events.flatMap(e => e.evidence), ...p.latest_evidence]) ids.add(r.document_id);
  return [...ids];
}
function isUnconfirmed(ids, dm) { return !ids.some(i => dm[i] && dm[i].source_kind === 'official'); }
function sourceDetails(evidence, dm, label) {
  const ids = [...new Set(evidence.map(r => r.document_id))].filter(i => dm[i]);
  if (!ids.length) return null;
  return el('details', { class: 'src' }, el('summary', {}, (label || 'Quellen') + ' (' + ids.length + ')'), sourceList(evidence, dm));
}

async function pagePolicies(main, live) {
  const [pols, docs, man] = await Promise.all([load('policies.json'), load('documents.json'), load('manifest.json')]);
  const dm = docs.items, id = new URLSearchParams(location.search).get('id');
  const allEvents = await loadYears('events', man.event_years);
  const byPolicy = {};
  for (const e of allEvents) (byPolicy[e.policy_id] = byPolicy[e.policy_id] || []).push(e);

  if (id) return detail(main, live, pols.items.find(x => x.id === id), byPolicy[id] || [], dm);

  main.append(el('p', { class: 'updated' }, 'Aktualisiert: ' + fmtTime(man.generated_at)));
  let statusFilter = '', page = 1;
  const tiles = el('ul', { class: 'stats', 'aria-label': 'Vorhaben nach Status' });
  const tileBtn = {};
  for (const [k, v] of Object.entries(STATUS)) {
    const b = el('button', { type: 'button', class: 'stat s-' + k, 'aria-pressed': 'false' }, el('strong', {}, String(man.counts.by_status[k] || 0)), el('span', {}, v[1] + ' ' + v[0]));
    b.onclick = () => { statusFilter = statusFilter === k ? '' : k; page = 1; draw(); };
    tileBtn[k] = b; tiles.append(el('li', {}, b));
  }
  const list = el('div');
  const { bar, val, reset } = filterBar([
    { key: 'q', label: 'Suche', wide: true }, { key: 'level', label: 'Ebene', options: Object.entries(LEVEL) },
    { key: 'sort', label: 'Sortierung', options: [['title', 'Titel A–Z'], ['quellen', 'Meiste Quellen']], noAll: 'Letztes Ereignis' },
  ], () => { page = 1; draw(); }, () => { statusFilter = ''; });
  function draw() {
    for (const [k, b] of Object.entries(tileBtn)) b.setAttribute('aria-pressed', String(statusFilter === k));
    const q = val('q').toLowerCase(), lv = val('level'), sort = val('sort');
    const rows = pols.items.map(p => ({ p, ev: byPolicy[p.id] || [] })).map(r => ({ ...r, ids: policyDocs(r.p, r.ev) }));
    let items = rows.filter(r => (!q || (r.p.title + ' ' + r.p.short_description).toLowerCase().includes(q)) && (!statusFilter || r.p.current_status === statusFilter) && (!lv || r.p.government_level === lv));
    items.sort(sort === 'title' ? (a, b) => a.p.title.localeCompare(b.p.title, 'de') : sort === 'quellen' ? (a, b) => b.ids.length - a.ids.length : (a, b) => (b.p.last_event_date || '').localeCompare(a.p.last_event_date || ''));
    status(live, items.length + ' Vorhaben gefunden.');
    counter.textContent = items.length + ' von ' + pols.items.length + ' Vorhaben' + (statusFilter ? ' · Status: ' + STATUS[statusFilter][0] : '');
    if (!items.length) { list.replaceChildren(el('p', { class: 'notice' }, pols.items.length ? 'Kein Vorhaben passt zu den Filtern.' : 'Noch keine Vorhaben erfasst. Vorhaben erscheinen erst nach belegter Prüfung.')); return; }
    paginate(items, page, 20, list, r => policyCard(r, dm), n => { page = n; draw(); window.scrollTo({ top: 0 }); });
  }
  const counter = el('p', { class: 'count', 'aria-hidden': 'true' });
  main.append(tiles, bar, counter, list); draw();
}

function policyCard({ p, ev, ids }, dm) {
  const unconf = isUnconfirmed(ids, dm);
  const refs = [...ev.flatMap(e => e.evidence), ...p.latest_evidence];
  return el('article', { class: 'card s-' + p.current_status },
    el('div', { class: 'meta' }, badge(p.current_status, p.current_stage), el('span', {}, 'Letztes Ereignis: ' + fmtDate(p.last_event_date))),
    el('h3', {}, el('a', { href: 'policies.html?id=' + encodeURIComponent(p.id) }, p.title)),
    el('p', {}, p.short_description),
    latestUpdate(p, ev),
    el('ul', { class: 'chips' }, el('li', { class: 'chip' }, LEVEL[p.government_level]), el('li', { class: 'chip' }, ids.length + (ids.length === 1 ? ' Quelle' : ' Quellen')),
      el('li', { class: 'chip' }, ev.length + (ev.length === 1 ? ' Ereignis' : ' Ereignisse')),
      unconf ? el('li', { class: 'chip warn', title: HINT }, p.current_status === 'in_progress' ? 'Laut Medienbericht, unbestätigt' : 'Unbestätigt: kein amtlicher Beleg') : el('li', { class: 'chip official' }, 'Amtlicher Beleg')),
    originLink(refs, dm),
    sourceDetails(refs, dm, 'Alle Quellen'));
}

function latestUpdate(p, ev) {
  const last = [...ev].sort((a, b) => (b.event_date || '').localeCompare(a.event_date || ''))[0];
  if (!last || ev.length < 2 || last.description === p.short_description) return null;
  return el('p', { class: 'update' }, el('strong', {}, 'Neuester Stand (' + fmtDate(last.event_date) + '): '), last.description);
}

function originLink(refs, dm) {
  const d = refs.map(r => dm[r.document_id]).find(Boolean);
  if (!d) return null;
  const r = refs.find(x => dm[x.document_id] === d), sec = sectionLabel(r && r.locator);
  return el('p', { class: 'origin' }, 'Ursprungsmeldung: ', extLink(d.url, sec || d.title || d.source_id), ' ', el('span', { class: 'muted' }, '(' + (sec ? 'in: ' + (d.title || d.source_id) + ', ' : '') + (KIND[d.source_kind] || d.source_kind) + ')'));
}

function detail(main, live, p, events, dm) {
  if (!p) { main.append(el('p', { class: 'notice' }, 'Vorhaben nicht gefunden.'), el('a', { href: 'index.html' }, 'Zur Übersicht')); return; }
  main.querySelector('h1')?.remove(); main.querySelector('.lead')?.remove();
  const ids = policyDocs(p, events);
  let asc = true;
  const tl = el('ol', { class: 'timeline', 'aria-label': 'Ereignisse' });
  const draw = () => tl.replaceChildren(...[...events].sort((a, b) => (a.event_date || '9999').localeCompare(b.event_date || '9999') * (asc ? 1 : -1)).map(e =>
    el('li', { class: 's-' + e.resulting_status },
      el('div', { class: 'meta' }, el('strong', {}, fmtDate(e.event_date)), badge(e.resulting_status, e.stage), el('span', {}, e.event_type)),
      el('p', {}, e.description), sourceList(e.evidence, dm))));
  const sortBtn = el('button', { class: 'btn', type: 'button' }, 'Reihenfolge umkehren');
  sortBtn.onclick = () => { asc = !asc; draw(); };
  const fact = (k, v) => el('div', { class: 'fact' }, el('b', {}, k), v);
  main.append(...[el('a', { class: 'back', href: 'index.html' }, '← Alle Vorhaben'), el('h1', {}, p.title), el('div', { class: 'meta' }, badge(p.current_status, p.current_stage)),
    isUnconfirmed(ids, dm) ? el('p', { class: 'notice' }, HINT) : null,
    p.current_stage === 'repealed' ? el('p', { class: 'notice' }, 'Hinweis: Dieses Vorhaben wurde später aufgehoben; der Status „Umgesetzt“ bleibt als Historie sichtbar.') : null,
    el('p', { class: 'lead' }, p.short_description),
    el('div', { class: 'facts' }, fact('Ebene', LEVEL[p.government_level]), fact('Gebiet', p.geography || 'Sachsen-Anhalt'), fact('Instrument', p.instrument),
      fact('Erstes Ereignis', fmtDate(p.first_event_date)), fact('Letztes Ereignis', fmtDate(p.last_event_date)), fact('Quellen', String(ids.length))),
    p.actors.length ? el('div', {}, el('h3', {}, 'Beteiligte'), el('ul', {}, p.actors.map(a => el('li', {}, a.name + ' – ' + ROLE[a.role])))) : null,
    el('h3', {}, 'Quellen / Ursprungsmeldungen'), sourceList([...events.flatMap(e => e.evidence), ...p.latest_evidence], dm),
    el('h3', {}, 'Ereignisse und Belege'), sortBtn, tl].filter(Boolean));
  draw(); status(live, 'Vorhaben geladen.');
}
const ROLE = { initiator: 'Initiator', supporter: 'Unterstützer', opponent: 'Gegner', decision_maker: 'Entscheidungsträger', implementer: 'Umsetzer' };

async function pageArchive(main, live) {
  const man = await load('manifest.json');
  main.append(el('p', { class: 'notice' }, 'Das Archiv beginnt frühestens ' + fmtDate(man.backfill_from) + '. Abdeckung und Lücken stehen unter „Quellen“; ein vollständiger Bestand wird nicht versprochen.'));
  const years = man.event_years;
  if (!years.length) { main.append(el('p', { class: 'notice' }, 'Noch keine archivierten Ereignisse.')); return; }
  const sel = el('select', {}, years.map(y => el('option', { value: y }, y)));
  const list = el('div'); main.append(el('label', {}, 'Jahr', sel), list);
  const [docs, pols] = await Promise.all([load('documents.json'), load('policies.json')]);
  const titles = Object.fromEntries(pols.items.map(p => [p.id, p.title]));
  async function draw() {
    const items = (await loadYears('events', [sel.value])).sort((a, b) => (b.event_date || '').localeCompare(a.event_date || ''));
    status(live, items.length + ' Ereignisse im Jahr ' + sel.value);
    list.replaceChildren(...items.map(e => el('article', { class: 'card' }, el('div', { class: 'meta' }, fmtDate(e.event_date), badge(e.resulting_status, e.stage)),
      el('h3', {}, el('a', { href: 'policies.html?id=' + encodeURIComponent(e.policy_id) }, titles[e.policy_id] || e.policy_id)), el('p', {}, e.description), sourceList(e.evidence, docs.items))));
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
    if (page === 'sources') await banner(main);
    if (page === 'policies') await pagePolicies(main, live);
    else if (page === 'archive') await pageArchive(main, live);
    else if (page === 'sources') await pageSources(main);
  } catch (e) { errorBox(main, e); }
  try { const man = await load('manifest.json'); const f = document.getElementById('changed'); if (f) f.textContent = 'Datenstand: ' + fmtTime(man.generated_at); } catch (e) { /* Footer-Hinweis optional */ }
}
init();
