/*
 * Minimal runtime for the dashboard page.
 *
 * Loads the CSV datasets, recomputes derived tables ("calcs") whenever a
 * filter changes, and redraws every element marked data-draw="name".
 * Exposes a small `window.dash` API: data, calc, draw, onData, params,
 * setParams, colors.
 */
(function () {
  const datasets = {};          // id -> {status, data}
  const sources = {};           // id -> csv url
  const calcs = [];             // [{id, inputs, fn}] in declaration order
  const draws = new Map();      // name -> fn | {mount, update, unmount}
  const mounted = new WeakMap();// element -> value returned by mount
  const listeners = [];
  let params = {};
  let ready = false;

  function compute() {
    for (const c of calcs) {
      const inputs = c.inputs.map((id) => datasets[id]);
      if (inputs.some((d) => !d || d.status !== 'ok')) { datasets[c.id] = {status: 'loading', data: null}; continue; }
      try {
        datasets[c.id] = {status: 'ok', data: c.fn(...inputs.map((d) => d.data))};
      } catch (err) {
        console.error(`calc ${c.id} failed`, err);
        datasets[c.id] = {status: 'error', data: null, message: String(err)};
      }
    }
  }

  function runDraw(name) {
    const d = draws.get(name);
    if (!d) return;
    document.querySelectorAll(`[data-draw="${name}"]`).forEach((el) => {
      try {
        if (typeof d === 'function') d(el);
        else {
          if (!mounted.has(el)) { el.replaceChildren(); mounted.set(el, d.mount ? d.mount(el) : undefined); }
          if (d.update) d.update(el, mounted.get(el));
        }
      } catch (err) { console.error(`drawing ${name} failed`, err); }
    });
  }

  function refresh() {
    if (!ready) return;
    compute();
    listeners.forEach((fn) => { try { fn(); } catch (err) { console.error(err); } });
    draws.forEach((_, name) => runDraw(name));
  }

  window.dash = {
    colors: ['var(--accent)', 'var(--accent-2)', 'var(--accent-3)'],
    data(id) {
      const d = datasets[id] || {status: 'loading', data: null};
      return {status: d.status, data: d.data == null ? [] : d.data, message: d.message, columns: d.columns};
    },
    calc(id, spec) { calcs.push({id, inputs: spec.inputs, fn: spec.fn}); },
    draw(name, fn) {
      if (fn === undefined) { runDraw(name); return; }
      draws.set(name, fn);
      if (ready) runDraw(name);
    },
    onData(fn) { listeners.push(fn); if (ready) fn(); },
    params() { return Object.assign({}, params); },
    setParams(next) { Object.assign(params, next); refresh(); },
    resetParams() { params = Object.assign({}, window.DASH_DEFAULTS || {}); refresh(); },
    _source(id, url) { sources[id] = url; datasets[id] = {status: 'loading', data: null}; },
  };

  params = Object.assign({}, window.DASH_DEFAULTS || {});

  window.addEventListener('DOMContentLoaded', async () => {
    await Promise.all(Object.entries(sources).map(async ([id, url]) => {
      try {
        const rows = await d3.csv(url);
        datasets[id] = {status: 'ok', data: rows, columns: rows.columns};
      } catch (err) {
        console.error(`could not load ${url}`, err);
        datasets[id] = {status: 'error', data: null, message: String(err)};
      }
    }));
    ready = true;
    refresh();
    let lastWidth = document.documentElement.clientWidth;
    new ResizeObserver(() => {
      const w = document.documentElement.clientWidth;
      if (Math.abs(w - lastWidth) > 4) { lastWidth = w; draws.forEach((_, name) => runDraw(name)); }
    }).observe(document.documentElement);
  });
})();
