// Alle Datenstrings werden mit textContent gerendert, niemals per innerHTML.
export function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') e.className = v; else if (v !== null && v !== undefined) e.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k !== null && k !== undefined) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
}
export function safeUrl(u) { try { const x = new URL(u); return (x.protocol === 'https:' || x.protocol === 'http:') ? x.href : null; } catch { return null; } }
export function extLink(url, text) {
  const h = safeUrl(url);
  return h ? el('a', { href: h, rel: 'noopener noreferrer', target: '_blank' }, text) : el('span', {}, text);
}
export const STATUS = { planned: ['Geplant', '○'], in_progress: ['In Arbeit', '◐'], done: ['Umgesetzt', '●'], rejected: ['Gescheitert', '✕'], unverified: ['Unklar', '?'] };
export const STAGE = { announced: 'Angekündigt', submitted: 'Eingebracht', referred: 'Überwiesen', debated: 'Beraten', amended: 'Geändert', adopted: 'Beschlossen', promulgated: 'Verkündet', effective: 'In Kraft', implementing: 'Wird umgesetzt', implemented: 'Umgesetzt', rejected: 'Abgelehnt', withdrawn: 'Zurückgezogen', lapsed: 'Erledigt', repealed: 'Aufgehoben', unclear: 'Unklar' };
export const LEVEL = { state: 'Land', municipal: 'Kommunal', federal_impact: 'Bund mit Landesbezug' };
export const KIND = { official: 'amtlich', party: 'Partei', media: 'Medien', other: 'sonstige' };
export function badge(status, stage) {
  const [t, icon] = STATUS[status] || ['Unklar', '?'];
  return el('span', { class: 's-' + status + ' badge' }, icon + ' ' + t + (stage && STAGE[stage] ? ' · ' + STAGE[stage] : ''));
}
export function fmtDate(d) {
  if (!d) return 'Datum unbekannt';
  const x = new Date(d.length === 10 ? d + 'T12:00:00Z' : d);
  return isNaN(x) ? d : x.toLocaleDateString('de-DE', { timeZone: 'Europe/Berlin', day: '2-digit', month: '2-digit', year: 'numeric' });
}
export function fmtTime(d) {
  if (!d) return 'unbekannt';
  const x = new Date(d);
  return isNaN(x) ? d : x.toLocaleString('de-DE', { timeZone: 'Europe/Berlin', dateStyle: 'medium', timeStyle: 'short' }) + ' Uhr';
}
// Bei Livetickern/Sammelseiten ist der Abschnittstitel (Locator) aussagekräftiger als der Seitentitel.
const GENERIC = /^(artikelanfang|zwischenüberschrift|absatz\b.*|seite\b.*|s\. ?\d.*|überschrift|titel|teaser|anreißer)$/i;
export function sectionLabel(loc) { return loc && loc.length > 12 && !GENERIC.test(loc.trim()) ? loc.trim() : null; }
export function sourceList(evidence, docs) {
  const seen = new Set(), ul = el('ul', { class: 'sources', 'aria-label': 'Originalquellen' });
  for (const r of evidence) {
    if (seen.has(r.document_id)) continue; seen.add(r.document_id);
    const d = docs[r.document_id];
    if (!d) continue;
    const sec = sectionLabel(r.locator);
    const li = sec
      ? el('li', {}, extLink(d.url, sec), ' ', el('span', { class: 'muted' }, 'in: ' + (d.title || d.source_id) + ' (' + (KIND[d.source_kind] || d.source_kind) + (d.link_status !== 'ok' ? ', Link eingeschränkt/nicht erreichbar' : '') + ')'))
      : el('li', {}, extLink(d.url, d.title || d.source_id), ' ', el('span', { class: 'muted' }, '(' + (KIND[d.source_kind] || d.source_kind) + (r.locator ? ', ' + r.locator : '') + (d.link_status !== 'ok' ? ', Link eingeschränkt/nicht erreichbar' : '') + ')'));
    ul.append(li);
  }
  return ul;
}
export function paginate(items, page, size, container, renderItem, onPage) {
  container.replaceChildren();
  const pages = Math.max(1, Math.ceil(items.length / size)); page = Math.min(Math.max(1, page), pages);
  items.slice((page - 1) * size, page * size).forEach(i => container.append(renderItem(i)));
  const prev = el('button', { class: 'btn', type: 'button' }, 'Zurück'), next = el('button', { class: 'btn', type: 'button' }, 'Weiter');
  if (page <= 1) prev.disabled = true; if (page >= pages) next.disabled = true;
  prev.onclick = () => onPage(page - 1); next.onclick = () => onPage(page + 1);
  if (pages > 1) container.append(el('div', { class: 'pager' }, prev, el('span', {}, 'Seite ' + page + ' von ' + pages), next));
}
