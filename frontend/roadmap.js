/* My Roadmap: several complete multi-year plans built and checked by the backend (roadmap.py),
   compared by Claude, then editable here (drag courses between quarters, move, remove, add).
   Every edit is re-checked by /roadmap/check. The chosen plan is saved in this browser only. */
(function () {
  const $ = id => document.getElementById(id);
  const X = () => window.HPX || {};
  const API = () => X().API ?? '';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const md = s => esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
  const STORE = 'huskyPathRoadmap.v1';
  const SEASONS = ['Winter', 'Spring', 'Summer', 'Autumn'];
  const qIndex = n => { const [s, y] = String(n).split(' '); return Number(y) * 4 + SEASONS.indexOf(s); };
  const qName = i => `${SEASONS[i % 4]} ${Math.floor(i / 4)}`;
  const academicYear = n => { const i = qIndex(n); const y = Math.floor(i / 4); return SEASONS[i % 4] === 'Autumn' ? y : y - 1; };
  const KIND = { course: 'Course', gen_ed: 'Gen-ed', nsc: 'Science', core: 'Major core', elective: 'Major elective', prof: 'Prof. issues', capstone: 'Capstone', free: 'Free elective' };

  let result = null;        // last /roadmap response
  let quarters = null;      // the plan being edited: [{name, items:[...]}]
  let planId = null;
  let issues = [];
  let checkTimer = null;

  function load() {
    try { const s = JSON.parse(localStorage.getItem(STORE) || 'null'); if (s) ({ result, quarters, planId, issues } = { issues: [], ...s }); } catch { /* ignore */ }
  }
  function save() {
    try { localStorage.setItem(STORE, JSON.stringify({ result, quarters, planId, issues, options: options() })); } catch { /* private mode */ }
  }

  function options() {
    const n = id => Number($(id)?.value || 0);
    return {
      start: $('rmStart').value, grad: $('rmGrad').value, summers: $('rmSummers').checked, language_done: $('rmLang') ? $('rmLang').checked : true,
      gen_ed_done: { 'A&H': n('rmAH'), 'SSc': n('rmSSc'), 'DIV': n('rmDIV'), 'W': n('rmW'), 'NSc': n('rmNSc') },
      extra_credits: n('rmExtra')
    };
  }
  function profile() { return X().profilePayload ? X().profilePayload() : {}; }
  const post = (path, body) => fetch(`${API()}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    .then(async r => { if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `Error ${r.status}`); return r.json(); });

  // ---------------------------------------------------------------- build
  async function build() {
    const btn = $('rmBuild');
    btn.disabled = true; btn.textContent = 'Building roadmaps…';
    $('rmOptions').innerHTML = '<p class="rm-loading">Checking every prerequisite and requirement, then asking Claude to compare the plans…</p>';
    $('rmEditor').innerHTML = '';
    try {
      result = await post('/roadmap', { profile: profile(), options: options() });
      planId = result.advice.recommended || result.plans[0].id;
      usePlan(planId, false);
      renderOptions();
    } catch (e) {
      $('rmOptions').innerHTML = `<div class="rm-issue error">Couldn't build roadmaps: ${esc(e.message)}</div>`;
    } finally {
      btn.disabled = false; btn.textContent = result ? '↻ Rebuild roadmaps' : 'Build my roadmaps';
    }
  }

  function usePlan(id, announce = true) {
    const p = result.plans.find(x => x.id === id);
    if (!p) return;
    planId = id;
    quarters = p.quarters.map(q => ({ name: q.name, items: q.items.map(x => ({ ...x })) }));
    issues = p.issues;
    save(); renderOptions(); renderEditor();
    if (announce && window.notify) window.notify(`Using "${p.name}". Drag courses to change it.`);
  }

  // ---------------------------------------------------------------- plan options (Claude's comparison)
  function renderOptions() {
    if (!result) { $('rmOptions').innerHTML = ''; return; }
    const adv = result.advice || { plans: [] };
    const cards = result.plans.map(p => {
      const a = adv.plans.find(x => x.id === p.id) || {};
      const s = p.summary;
      const errors = p.issues.filter(i => i.level === 'error').length;
      return `<article class="rm-card ${p.id === planId ? 'active' : ''}">
        <div class="rm-card-head"><b>${esc(p.name)}</b>${p.id === adv.recommended ? '<span class="rm-rec">Recommended</span>' : ''}</div>
        <p class="rm-about">${esc(a.best_for || p.about)}</p>
        <ul class="rm-stats"><li><span>Graduate</span><b>${esc(s.graduation)}</b></li><li><span>Avg load</span><b>${s.avg_load} cr</b></li>
          <li><span>Heaviest</span><b>${s.max_load} cr</b></li><li><span>Summers</span><b>${s.summers}</b></li></ul>
        ${a.watch_out ? `<p class="rm-watch">⚠ ${esc(a.watch_out)}</p>` : ''}
        ${errors ? `<p class="rm-watch">${errors} issue(s) to fix</p>` : ''}
        <button type="button" data-use="${esc(p.id)}" ${p.id === planId ? 'disabled' : ''}>${p.id === planId ? 'Editing this plan' : 'Use this plan'}</button>
      </article>`;
    }).join('');
    const src = (result.program ? `${result.program}. ` : '') + (result.advice_source === 'ai' ? 'Compared by Claude' : 'Compared by rule checks (AI offline)');
    $('rmOptions').innerHTML = `<div class="rm-advice">${md(adv.intro || '')}<small>${src}. Plans are built and checked by code against UW catalog data.</small></div>
      <div class="rm-cards">${cards}</div>`;
  }

  // ---------------------------------------------------------------- editor
  function allQuarterNames() {
    if (!quarters?.length) return [];
    const start = qIndex(($('rmStart').value) || quarters[0].name);
    const end = Math.max(qIndex($('rmGrad').value || quarters[quarters.length - 1].name), ...quarters.map(q => qIndex(q.name)));
    const names = [];
    for (let i = start; i <= end; i++) {
      const n = qName(i);
      if (SEASONS[i % 4] === 'Summer' && !$('rmSummers').checked && !quarters.some(q => q.name === n)) continue;
      names.push(n);
    }
    return names;
  }

  function renderEditor() {
    const box = $('rmEditor');
    if (!quarters) { box.innerHTML = ''; return; }
    const names = allQuarterNames();
    const byName = Object.fromEntries(quarters.map(q => [q.name, q]));
    const years = {};
    names.forEach(n => (years[academicYear(n)] ||= []).push(n));
    const total = quarters.reduce((t, q) => t + q.items.reduce((a, x) => a + Number(x.credits || 0), 0), 0) + (result?.credits?.done_credits || 0);
    const qIssues = n => issues.filter(i => i.quarter === n);
    const general = issues.filter(i => !i.quarter);
    const itemHTML = (x, n) => {
      const bad = issues.some(i => i.quarter === n && i.code && i.code === x.code && i.level === 'error');
      return `<li class="rm-item k-${esc(x.kind)} ${bad ? 'bad' : ''}" draggable="true" data-id="${esc(x.id)}" data-q="${esc(n)}" title="${esc(x.requirement || '')}">
        <div><b>${esc(x.code || x.title)}</b>${x.code ? `<small>${esc(x.title)}</small>` : ''}<small class="rm-req">${esc(KIND[x.kind] || '')} · ${esc(x.requirement || '')}</small>
        ${(x.notes || []).map(t => `<small class="rm-note">${esc(t)}</small>`).join('')}</div>
        <span class="rm-cr">${x.credits}</span>
        <div class="rm-item-actions"><select data-move="${esc(x.id)}" data-from="${esc(n)}" aria-label="Move ${esc(x.code || x.title)}">
          <option value="">Move…</option>${names.filter(m => m !== n).map(m => `<option>${m}</option>`).join('')}</select>
          <button type="button" data-remove="${esc(x.id)}" data-from="${esc(n)}" aria-label="Remove ${esc(x.code || x.title)}">×</button></div></li>`;
    };
    const quarterHTML = n => {
      const q = byName[n] || { name: n, items: [] };
      const cr = q.items.reduce((a, x) => a + Number(x.credits || 0), 0);
      const qi = qIssues(n);
      const col = { Autumn: 1, Winter: 2, Spring: 3, Summer: 4 }[n.split(' ')[0]];
      return `<section class="rm-q ${n.startsWith('Summer') ? 'summer' : ''}" style="grid-column:${col}" data-drop="${esc(n)}">
        <header><b>${esc(n)}</b><span class="${cr > 18 ? 'heavy' : ''}">${cr} cr</span></header>
        <ul>${q.items.map(x => itemHTML(x, n)).join('') || '<li class="rm-empty">Drop a course here</li>'}</ul>
        ${qi.map(i => `<div class="rm-issue ${esc(i.level)}">${esc(i.text)}</div>`).join('')}
        <form class="rm-add" data-add="${esc(n)}"><input placeholder="Add course, e.g. CSE 163" aria-label="Add a course to ${esc(n)}"><button>Add</button></form>
      </section>`;
    };
    const p = result?.plans.find(x => x.id === planId);
    box.innerHTML = `<div class="rm-editor-head"><div><h2>${esc(p ? p.name : 'Your roadmap')} <small>· edited plan</small></h2>
        <span>${total} of ${result?.credits?.total_required || 180} credits planned · ${issues.filter(i => i.level === 'error').length} problem(s)</span></div>
        <div class="rm-editor-actions"><button type="button" id="rmReset">Reset to this plan</button><button type="button" id="rmAsk">Ask the assistant about it</button></div></div>
      ${general.length ? `<div class="rm-general">${general.map(i => `<div class="rm-issue ${esc(i.level)}">${esc(i.text)}</div>`).join('')}</div>` : ''}
      ${issues.some(i => i.level === 'error') ? '<div class="rm-issue error">Some quarters have problems; they are marked in red below.</div>'
        : '<div class="rm-ok">✓ Every requirement is covered and every prerequisite comes first.</div>'}
      ${Object.entries(years).map(([y, ns]) => `<div class="rm-year"><h3>${y}–${String(Number(y) + 1).slice(2)}</h3><div class="rm-row ${names.some(m => m.startsWith('Summer')) ? 'with-summer' : ''}">${ns.map(quarterHTML).join('')}</div></div>`).join('')}
      <p class="rm-disclaimer">${esc(result?.disclaimer || '')}</p>`;
  }

  // ---------------------------------------------------------------- edits
  function find(id, from) { const q = quarters.find(x => x.name === from); return q && q.items.find(x => x.id === id); }
  function moveItem(id, from, to) {
    if (!to || to === from) return;
    const src = quarters.find(x => x.name === from); const item = find(id, from);
    if (!item) return;
    src.items = src.items.filter(x => x !== item);
    let dst = quarters.find(x => x.name === to);
    if (!dst) { dst = { name: to, items: [] }; quarters.push(dst); quarters.sort((a, b) => qIndex(a.name) - qIndex(b.name)); }
    dst.items.push(item);
    changed();
  }
  function removeItem(id, from) {
    const q = quarters.find(x => x.name === from);
    q.items = q.items.filter(x => x.id !== id);
    changed();
  }
  async function addCourse(to, raw) {
    const code = raw.trim().toUpperCase();
    if (!code) return;
    let item;
    try {
      const r = await fetch(`${API()}/courses/${encodeURIComponent(code)}`);
      if (!r.ok) throw new Error();
      const c = await r.json();
      item = { id: `${c.code}#${Date.now()}`, code: c.code, title: c.title, credits: c.credits, kind: 'course', requirement: c.requirement || 'Added by you', notes: [] };
    } catch {
      item = { id: `${code}#${Date.now()}`, code: null, title: code, credits: 5, kind: 'free', requirement: 'Added by you (not in our course data; counted as 5 credits)', notes: [] };
    }
    let dst = quarters.find(x => x.name === to);
    if (!dst) { dst = { name: to, items: [] }; quarters.push(dst); quarters.sort((a, b) => qIndex(a.name) - qIndex(b.name)); }
    dst.items.push(item);
    changed();
  }
  function changed() {
    quarters = quarters.filter(q => q.items.length || qIndex(q.name) <= qIndex($('rmGrad').value));
    save(); renderEditor();
    clearTimeout(checkTimer);
    checkTimer = setTimeout(recheck, 250);
  }
  async function recheck() {
    try {
      const r = await post('/roadmap/check', { profile: profile(), options: options(), quarters: quarters.filter(q => q.items.length) });
      issues = r.issues; save(); renderEditor();
    } catch (e) { if (window.notify) window.notify(`Couldn't re-check the plan: ${e.message}`); }
  }

  // ---------------------------------------------------------------- events
  function wire() {
    $('rmBuild').addEventListener('click', build);
    $('rmSummers').addEventListener('change', () => { save(); renderEditor(); });
    $('rmOptions').addEventListener('click', e => { const b = e.target.closest('[data-use]'); if (b) usePlan(b.dataset.use); });
    const ed = $('rmEditor');
    ed.addEventListener('change', e => { const s = e.target.closest('[data-move]'); if (s) moveItem(s.dataset.move, s.dataset.from, s.value); });
    ed.addEventListener('click', e => {
      const rm = e.target.closest('[data-remove]'); if (rm) return removeItem(rm.dataset.remove, rm.dataset.from);
      if (e.target.id === 'rmReset' && result) return usePlan(planId);
      if (e.target.id === 'rmAsk') {
        const brief = quarters.filter(q => q.items.length).map(q => `${q.name}: ${q.items.map(x => x.code || x.title).join(', ')}`).join('; ');
        const input = $('messageInput');
        if (input) { input.value = `Here is my roadmap: ${brief}. Does it look good, and what would you change?`.slice(0, 1900); }
        if (window.showView) window.showView('chat');
        input?.focus();
      }
    });
    ed.addEventListener('submit', e => { const f = e.target.closest('[data-add]'); if (!f) return; e.preventDefault(); addCourse(f.dataset.add, f.querySelector('input').value); });
    ed.addEventListener('dragstart', e => { const li = e.target.closest('[data-id]'); if (!li) return; e.dataTransfer.setData('text/plain', JSON.stringify({ id: li.dataset.id, from: li.dataset.q })); li.classList.add('dragging'); });
    ed.addEventListener('dragend', e => e.target.closest?.('[data-id]')?.classList.remove('dragging'));
    ed.addEventListener('dragover', e => { const q = e.target.closest('[data-drop]'); if (q) { e.preventDefault(); q.classList.add('over'); } });
    ed.addEventListener('dragleave', e => e.target.closest('[data-drop]')?.classList.remove('over'));
    ed.addEventListener('drop', e => {
      const q = e.target.closest('[data-drop]'); if (!q) return;
      e.preventDefault(); q.classList.remove('over');
      try { const d = JSON.parse(e.dataTransfer.getData('text/plain')); moveItem(d.id, d.from, q.dataset.drop); } catch { /* not ours */ }
    });
  }

  function init() {
    if (!$('roadmapPage')) return;
    // quarter pickers
    const start = qIndex('Winter 2027');
    const opts = (from, to, sel) => { let h = ''; for (let i = from; i <= to; i++) { if (SEASONS[i % 4] === 'Summer') continue; const n = qName(i); h += `<option ${n === sel ? 'selected' : ''}>${n}</option>`; } return h; };
    $('rmStart').innerHTML = opts(start, start + 8, 'Spring 2027');
    $('rmGrad').innerHTML = opts(start + 4, start + 24, 'Spring 2030');
    load();
    try {
      const saved = JSON.parse(localStorage.getItem(STORE) || 'null')?.options;
      if (saved) {
        if (saved.start) $('rmStart').value = saved.start;
        if (saved.grad) $('rmGrad').value = saved.grad;
        $('rmSummers').checked = !!saved.summers;
        if ($('rmLang')) $('rmLang').checked = saved.language_done !== false;
        const g = saved.gen_ed_done || {};
        [['rmAH', 'A&H'], ['rmSSc', 'SSc'], ['rmDIV', 'DIV'], ['rmW', 'W'], ['rmNSc', 'NSc']].forEach(([id, k]) => { $(id).value = g[k] || 0; });
        $('rmExtra').value = saved.extra_credits || 0;
      } else if (X().profilePayload) {
        const q = X().profilePayload().quarter; if (q && [...$('rmStart').options].some(o => o.value === q)) $('rmStart').value = q;
      }
    } catch { /* ignore */ }
    wire();
    if (result) { $('rmBuild').textContent = '↻ Rebuild roadmaps'; renderOptions(); renderEditor(); }
  }
  init();
})();
