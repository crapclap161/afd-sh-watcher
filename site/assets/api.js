// Lädt ausschließlich statische JSON-Dateien relativ zu document.baseURI (funktioniert unter /repo/).
const cache = new Map();
export function load(name) {
  if (!cache.has(name)) {
    cache.set(name, fetch(new URL('data/' + name, document.baseURI)).then(r => {
      if (!r.ok) throw new Error(name + ': HTTP ' + r.status);
      return r.json();
    }));
  }
  return cache.get(name);
}
export async function loadYears(prefix, years) {
  const parts = await Promise.all(years.map(y => load(prefix + '-' + y + '.json')));
  return parts.flatMap(p => p.items);
}
