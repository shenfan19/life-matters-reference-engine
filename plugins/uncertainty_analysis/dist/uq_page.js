// uq_page.js: helpers shared by the uncertainty_analysis and robust_optimization pages.
// The robust_optimization page loads this file from ../../uncertainty_analysis/bundle/uq_page.js,
// so it depends on this plugin the same way its backend does.
// Every model string reaches the page through textContent, never as HTML.

window.UQ = (() => {
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const query = new URLSearchParams(location.search);

  function applyTheme(theme) { document.documentElement.dataset.theme = theme === 'dark' ? 'dark' : 'light'; }
  function langKey(lang) { return String(lang || 'en').startsWith('zh') ? 'zh' : 'en'; }

  // el('div', {class: 'x', onclick: f}, 'text', child) builds an element; strings become text nodes.
  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
      else if (k === 'class') node.className = v;
      else if (k === 'style') node.style.cssText = v;
      else if (k === 'value') node.value = v;
      else node.setAttribute(k, v === true ? '' : v);
    }
    for (const c of children.flat()) if (c !== undefined && c !== null && c !== false) node.append(c instanceof Node ? c : String(c));
    return node;
  }
  function svg(tag, attrs, ...children) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v !== undefined && v !== null) node.setAttribute(k, v);
    for (const c of children.flat()) if (c !== undefined && c !== null) node.append(c instanceof Node ? c : String(c));
    return node;
  }

  function fmt(v) {
    if (v === null || v === undefined || Number.isNaN(v)) return '–';
    if (!Number.isFinite(v)) return v > 0 ? '∞' : '-∞';
    const a = Math.abs(v);
    if (a !== 0 && (a >= 1e5 || a < 1e-3)) return v.toExponential(2);
    return String(Number(v.toPrecision(4)));
  }
  function pct(p) { return (p === null || p === undefined) ? '–' : `${Math.round(p * 1000) / 10}%`; }

  async function api(plugin, endpoint, inputs) {
    let res;
    try {
      res = await fetch(`/api/plugins/${plugin}/${endpoint}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ inputs }),
      });
    } catch (e) { return { success: false, error: String(e) }; }
    let data = null;
    try { data = await res.json(); } catch { /* not JSON */ }
    if (!res.ok) return { success: false, error: (data && (data.detail || data.error)) || `HTTP ${res.status}` };
    return data || { success: false, error: 'Empty answer' };
  }

  // Shows seconds since start in `node` until the returned stop() is called.
  function timer(node, label) {
    const t0 = performance.now();
    const tick = () => { node.textContent = `${label} ${Math.round((performance.now() - t0) / 1000)} s`; };
    tick();
    const id = setInterval(tick, 1000);
    return () => { clearInterval(id); return (performance.now() - t0) / 1000; };
  }

  // One decision value as the user reads it: a number, or the named choice for an index dimension.
  function dimText(dim, v) {
    if (dim.options && dim.options.length) return dim.options[Math.max(0, Math.min(dim.options.length - 1, Math.round(v)))];
    return fmt(v);
  }

  // Inputs for every decision dimension. Returns { node, get(), set(x) }.
  function dimsForm(dims, x0) {
    const rows = dims.map((d, i) => {
      let input;
      if (d.options && d.options.length) {
        input = el('select', {}, d.options.map((o, k) => el('option', { value: String(k) }, o)));
      } else {
        input = el('input', { type: 'number', min: d.lo, max: d.hi, step: d.step || 'any' });
      }
      input.dataset.i = i;
      const range = d.options ? '' : `${fmt(d.lo)} – ${fmt(d.hi)}`;
      return { d, input, row: el('label', { class: 'dim' }, el('span', { class: 'dim-name', title: d.label }, d.label), input, el('span', { class: 'mute' }, range)) };
    });
    const set = x => rows.forEach((r, i) => { r.input.value = r.d.options ? String(Math.round(x[i] || 0)) : String(Number((x[i] ?? r.d.lo).toPrecision(6))); });
    const get = () => rows.map(r => {
      const v = Number(r.input.value);
      return Number.isFinite(v) ? Math.min(r.d.hi, Math.max(r.d.lo, v)) : r.d.lo;
    });
    set(x0);
    return { node: el('div', { class: 'dims' }, rows.map(r => r.row)), get, set };
  }

  // Histogram of `values` in an SVG of the given size.
  //   marks: [{v, label, cls}] vertical lines, labels on alternating rows;  band: [lo, hi] shaded range;
  //   isBad(v): values for which it is true are stacked on top of each bar in the warning color.
  function histogram(values, { width = 420, height = 160, marks = [], band = null, isBad = null, unitLabel = '' } = {}) {
    const vals = values.filter(Number.isFinite);
    const pad = { l: 8, r: 8, t: 30, b: 22 };
    const root = svg('svg', { width, height, viewBox: `0 0 ${width} ${height}`, class: 'hist' });
    if (!vals.length) return root;
    let lo = Math.min(...vals), hi = Math.max(...vals);
    for (const m of marks) { lo = Math.min(lo, m.v); hi = Math.max(hi, m.v); }
    if (hi - lo < 1e-12 * Math.max(1, Math.abs(hi))) { lo -= 0.5 * Math.max(1e-9, Math.abs(lo) || 1); hi += 0.5 * Math.max(1e-9, Math.abs(hi) || 1); }
    const nb = Math.max(5, Math.min(30, Math.ceil(Math.sqrt(vals.length))));
    const w = (hi - lo) / nb;
    const ok = new Array(nb).fill(0), bad = new Array(nb).fill(0);
    for (const v of vals) (isBad && isBad(v) ? bad : ok)[Math.min(nb - 1, Math.floor((v - lo) / w))]++;
    const cmax = Math.max(...ok.map((c, k) => c + bad[k]));
    const X = v => pad.l + (v - lo) / (hi - lo) * (width - pad.l - pad.r);
    const Y = c => height - pad.b - c / cmax * (height - pad.t - pad.b);
    if (band) root.append(svg('rect', { class: 'band', x: X(band[0]), y: pad.t - 4, width: Math.max(1, X(band[1]) - X(band[0])), height: height - pad.b - pad.t + 4 }));
    for (let k = 0; k < nb; k++) {
      const c = ok[k] + bad[k];
      if (!c) continue;
      const x0 = X(lo + k * w) + 1, x1 = X(lo + (k + 1) * w) - 1, bw = Math.max(1, x1 - x0);
      const tip = svg('title', {}, `${fmt(lo + k * w)} – ${fmt(lo + (k + 1) * w)}: ${c}` + (bad[k] ? ` (${bad[k]} ✗)` : ''));
      if (ok[k]) { const r = svg('rect', { class: 'bar', x: x0, y: Y(ok[k]), width: bw, height: height - pad.b - Y(ok[k]), rx: 1.5 }); r.append(tip.cloneNode(true)); root.append(r); }
      if (bad[k]) { const r = svg('rect', { class: 'bar over', x: x0, y: Y(c), width: bw, height: Y(ok[k]) - Y(c), rx: 1.5 }); r.append(tip); root.append(r); }
    }
    root.append(svg('line', { class: 'axis', x1: pad.l, x2: width - pad.r, y1: height - pad.b, y2: height - pad.b }));
    root.append(svg('text', { class: 'tick', x: pad.l, y: height - 6 }, fmt(lo)));
    root.append(svg('text', { class: 'tick', x: width - pad.r, y: height - 6, 'text-anchor': 'end' }, fmt(hi) + (unitLabel ? ' ' + unitLabel : '')));
    marks.forEach((m, k) => {
      const x = X(m.v);
      root.append(svg('line', { class: 'mark ' + (m.cls || ''), x1: x, x2: x, y1: pad.t - 4 - (k % 2) * 12, y2: height - pad.b }));
      if (m.label) root.append(svg('text', { class: 'mark-label', x, y: 10 + (k % 2) * 12, 'text-anchor': x > width * 0.8 ? 'end' : x < width * 0.2 ? 'start' : 'middle' }, `${m.label} ${fmt(m.v)}`));
    });
    return root;
  }

  // A long label shortened for a narrow place; the full text goes in a title attribute by the caller.
  function short(text, n = 28) { text = String(text); return text.length > n ? text.slice(0, n - 1) + '…' : text; }

  function ready() { parent.postMessage({ type: 'lm-ready' }, '*'); }

  // Calls onInit(model, lang) whenever the host sends lm-init; theme is applied here.
  function listen(onInit) {
    window.addEventListener('message', e => {
      if (!e.data || e.data.type !== 'lm-init') return;
      applyTheme(e.data.theme);
      onInit(e.data.model || null, langKey(e.data.lang));
    });
  }

  applyTheme(query.get('theme'));
  return { el, svg, short, fmt, pct, api, timer, dimText, dimsForm, histogram, ready, listen, applyTheme, langKey, initialLang: langKey(query.get('lang')) };
})();
