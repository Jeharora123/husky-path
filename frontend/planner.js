/* Husky Path planner: Fix a conflict, Find another section, Preview a what-if, other options and Undo.
   Loaded after backend.js. Nothing here registers for classes. The real draft only changes when the
   student clicks an action (Switch to section…, Add…, Apply); previews never touch it. */
(() => {
  const X = window.HPX;
  if (!X) return;
  const { esc } = X;
  const DAYN = { M: 'Mon', T: 'Tue', W: 'Wed', Th: 'Thu', F: 'Fri' };
  const dayList = days => {
    const n = days.map(d => DAYN[d]);
    return n.length > 1 ? `${n.slice(0, -1).join(', ')} and ${n[n.length - 1]}` : n[0] || '';
  };
  const clock = m => `${(Math.floor(m / 60) + 11) % 12 + 1}:${String(m % 60).padStart(2, '0')}`;
  const range = (s, e) => `${clock(s)}–${clock(e)} ${e < 720 ? 'AM' : 'PM'}`;
  const secShort = x => `${x.days.join('')} ${range(x.start, x.end)}`;
  const LABEL = { fits: 'Fits your plan', avoids: 'Avoids conflicts', pref: 'Meets your preference',
    verify: 'Prerequisite needs verification', nomatch: 'No matching section found', future: 'Future option — prerequisites not yet met' };
  const badge = (kind, text) => `<span class="pl-badge pl-${kind}">${esc(text)}</span>`;
  const isReal = code => !!(course(code) && course(code).real);
  const secsOf = code => (course(code)?.sections || []);
  const secBy = (code, letter) => secsOf(code).find(x => x.section === letter);
  const overlapOf = (a, b) => {
    if (!a || !b) return null;
    const days = a.days.filter(d => b.days.includes(d)), s = Math.max(a.start, b.start), e = Math.min(a.end, b.end);
    return days.length && s < e ? { days, s, e } : null;
  };
  const credits = codes => codes.reduce((n, c) => n + (course(c)?.credits || 0), 0);
  const plural = (n, w) => `${n} ${w}${n === 1 ? '' : /s$/.test(w) ? 'es' : 's'}`;
  const dataNote = () => X.hasSectionTimes() ? `Based on ${X.SECTION_QUARTER} section data and UW catalog rules.`
    : `${X.noTimesText()}; this is sequencing advice from UW catalog rules.`;
  const constraintsLine = (noFri = X.noFriday(), limit = Number(studentProfile.credits) || 15) =>
    `<p class="pl-constraints"><b>Your constraints:</b> ~${limit} credits · ${noFri ? 'No Friday classes' : 'Fridays OK'} · ${esc(studentProfile.quarter)}</p>`;

  /* ---------- checks for any plan: codes + assignment {code: section} ---------- */
  function analyze(codes, assignment, noFri) {
    const issues = [];
    const withSec = codes.filter(c => assignment[c]);
    for (let i = 0; i < withSec.length; i++) for (let j = i + 1; j < withSec.length; j++) {
      const a = withSec[i], b = withSec[j], sa = assignment[a], sb = assignment[b], ov = overlapOf(sa, sb);
      if (!ov) continue;
      const fixes = [];
      for (const mv of [a, b]) {
        for (const x of secsOf(mv)) {
          if (x.section === assignment[mv].section || (noFri && x.days.includes('F'))) continue;
          if (withSec.every(o => o === mv || !overlapOf(x, assignment[o]))) { fixes.push({ code: mv, sec: x }); break; }
        }
      }
      issues.push({ type: 'conflict', a, b, fixes,
        text: `${a} section ${sa.section} conflicts with ${b} section ${sb.section} on ${dayList(ov.days)} from ${range(ov.s, ov.e)}.`,
        none: fixes.length ? '' : `${LABEL.nomatch}: every section of ${a} and ${b} either overlaps${noFri ? ' or meets on Friday' : ''} in the ${X.SECTION_QUARTER} data.` });
    }
    if (noFri) for (const c of withSec) {
      if (!assignment[c].days.includes('F')) continue;
      const ok = secsOf(c).filter(x => !x.days.includes('F') && withSec.every(o => o === c || !overlapOf(x, assignment[o])));
      issues.push({ type: 'friday', a: c, fixes: ok.length ? [{ code: c, sec: ok[0] }] : [],
        text: `${c} section ${assignment[c].section} meets on Friday, but your preference is “No Friday classes”.`,
        none: ok.length ? '' : `${LABEL.nomatch}: all listed sections of ${c} meet on Friday. You could relax that preference, choose another course, or check MyPlan.` });
    }
    return issues;
  }
  // "10 credits, 1 conflict": the same short summary everywhere (before → after).
  function summary(codes, assignment, noFri, limit) {
    const issues = X.hasSectionTimes() ? analyze(codes.filter(isReal), assignment, noFri) : [];
    const conf = issues.filter(i => i.type === 'conflict').length, fri = issues.filter(i => i.type === 'friday').length;
    const cr = credits(codes);
    return [`${cr} credits`, X.hasSectionTimes() ? (conf ? plural(conf, 'conflict') : 'no conflicts') : 'times not checked',
      fri ? plural(fri, 'Friday class') : '', limit && cr > limit ? `over ${limit}-credit limit` : ''].filter(Boolean).join(', ');
  }
  const beforeAfter = (before, after, label = 'After') =>
    `<div class="pl-ba"><span><small>Current</small>${esc(before)}</span><i aria-hidden="true">→</i><span class="after"><small>${esc(label)}</small>${esc(after)}</span></div>`;
  const draftAssignment = () => Object.fromEntries(plan.filter(isReal).map(c => [c, course(c).lecture ? secBy(c, course(c).lecture.id) : null]));
  const draftIssues = () => X.hasSectionTimes() ? analyze(plan.filter(isReal), draftAssignment(), X.noFriday()) : [];
  const draftSummary = () => summary(plan, draftAssignment(), X.noFriday());
  const summaryWith = (code, sec) => summary(plan, { ...draftAssignment(), [code]: sec }, X.noFriday());

  /* ---------- Undo for the most recent draft change ---------- */
  let lastChange = null;
  const snapshot = () => ({ plan: [...plan], chosen: { ...X.chosen } });
  function describe(before) {
    const added = plan.filter(c => !before.plan.includes(c)), removed = before.plan.filter(c => !plan.includes(c));
    const moved = plan.filter(c => before.plan.includes(c) && before.chosen[c] && X.chosen[c] && before.chosen[c] !== X.chosen[c]);
    return [...added.map(c => `added ${c}`), ...removed.map(c => `removed ${c}`),
      ...moved.map(c => `${c} section ${before.chosen[c]} → ${X.chosen[c]}`)].join(', ');
  }
  function track(fn) {
    const before = snapshot();
    fn();
    const label = describe(before);
    if (label) lastChange = { before, label };
    renderPlan();
    return label;
  }
  document.addEventListener('click', e => {   // changes made by the original buttons (Add, ×, Remove, Clear)
    const t = e.target.closest('[data-add],[data-remove],[data-switch],#clearPlan');
    if (!t) return;
    const before = snapshot();
    setTimeout(() => { const label = describe(before); if (label) { lastChange = { before, label }; renderPlan(); } }, 0);
  }, true);
  function undo() {
    if (!lastChange) return;
    const { before, label } = lastChange;
    plan = [...before.plan];
    Object.keys(X.chosen).forEach(k => delete X.chosen[k]);
    Object.assign(X.chosen, before.chosen);
    plan.filter(isReal).forEach(c => { if (X.chosen[c]) X.setSection(course(c), X.chosen[c]); });
    lastChange = null;
    renderPlan();
    notify(`Undone: ${label}`);
  }
  const undoHTML = () => lastChange
    ? `<div class="pl-undo"><span>Last change: ${esc(lastChange.label)}</span><button type="button" data-undo>Undo</button></div>` : '';

  /* ---------- the three main actions, by the plan and on the schedule page ---------- */
  const toolsHTML = where => `<div class="pl-tools pl-tools-${where}" role="group" aria-label="Plan tools">
    <button type="button" data-tool="fix">Fix a conflict <span class="pl-count" hidden></span></button>
    <button type="button" data-tool="section">Find another section</button>
    <button type="button" data-tool="whatif">Preview a what-if</button></div>`;
  $('planItems').insertAdjacentHTML('beforebegin', toolsHTML('side'));
  document.querySelector('.schedule-toolbar').insertAdjacentHTML('afterend', toolsHTML('page'));

  function issueLines(issues) {
    if (!issues.length) return '';
    return `<div class="pl-issues" role="alert">${issues.map(it => `<p class="pl-issue-line ${it.type}">⚠ ${esc(it.text)}</p>`).join('')}
      <button type="button" class="pl-fixbtn" data-tool="fix">Fix ${issues.length > 1 ? 'these' : 'this'} →</button></div>`;
  }
  const prevRenderPlan = renderPlan;
  renderPlan = function () {
    prevRenderPlan();
    const issues = draftIssues();
    const ok = plan.length && !issues.length && X.hasSectionTimes() && plan.some(c => course(c)?.lecture)
      ? `<div class="pl-okline">${badge('ok', LABEL.fits)} no time conflicts${X.noFriday() ? ' · no Friday classes' : ''}</div>` : '';
    $('planSummary').innerHTML = (plan.length
      ? `<div class="plan-total">Draft: <b>${esc(draftSummary())}</b> · target ~${esc(studentProfile.credits)}</div>${issueLines(issues)}${ok}` : '') + undoHTML();
    document.querySelectorAll('.pl-count').forEach(el => { el.hidden = !issues.length; el.textContent = issues.length; });
    document.querySelectorAll('.pl-tools').forEach(el => { el.hidden = !plan.length; });
  };
  const prevTimetable = renderTimetable;
  renderTimetable = function () {
    prevTimetable();
    const alerts = $('scheduleAlerts');
    alerts.querySelectorAll('.conflict').forEach(el => el.remove());
    alerts.insertAdjacentHTML('afterbegin', issueLines(draftIssues()) + undoHTML());
  };

  /* ---------- Fix a conflict ---------- */
  function openFix() {
    if (!X.hasSectionTimes()) {
      openModal(`<span class="eyebrow">FIX A CONFLICT</span><h2 id="modalTitle">Can't check times for ${esc(studentProfile.quarter)}</h2><p class="detail-text">${esc(dataNote())}</p>`, true); return;
    }
    const issues = draftIssues(), now = draftSummary();
    const body = !issues.length
      ? `<p class="pl-big-ok">${badge('ok', LABEL.fits)} No conflicts in your draft${X.noFriday() ? ' and no Friday classes' : ''}.</p><p class="detail-text">Draft: ${esc(now)}. Use <b>Find another section</b> if you'd still like different times.</p>`
      : issues.map(it => `<section class="pl-problem"><p class="pl-problem-text">⚠ ${esc(it.text)}</p>
          ${it.fixes.map(f => `<div class="pl-option">${beforeAfter(now, summaryWith(f.code, f.sec), `After switching ${f.code}`)}
            <button type="button" class="act-primary" data-fix="${esc(f.code)}|${esc(f.sec.section)}">Switch ${esc(f.code)} to section ${esc(f.sec.section)} (${esc(secShort(f.sec))})</button></div>`).join('')}
          ${it.none ? `<p class="pl-none">${esc(it.none)}</p><div class="pl-actions"><button type="button" class="act-secondary" data-alts="${esc(it.a)}">Other courses instead of ${esc(it.a)}</button>${it.b ? `<button type="button" class="act-secondary" data-alts="${esc(it.b)}">Other courses instead of ${esc(it.b)}</button>` : ''}</div>` : ''}</section>`).join('');
    openModal(`<span class="eyebrow">FIX A CONFLICT</span><h2 id="modalTitle">${issues.length ? `${plural(issues.length, 'problem')} in your draft` : 'Your draft has no conflicts'}</h2>
      ${constraintsLine()}${body}<p class="disclaimer">${esc(dataNote())} Switching only changes your planning draft; you can undo it.</p>`, true);
  }

  /* ---------- Find another section ---------- */
  function openFindSection(code) {
    if (!X.hasSectionTimes()) {
      openModal(`<span class="eyebrow">FIND ANOTHER SECTION</span><h2 id="modalTitle">No section times for ${esc(studentProfile.quarter)}</h2><p class="detail-text">${esc(dataNote())}</p>`, true); return;
    }
    const withSecs = plan.filter(c => isReal(c) && secsOf(c).length > 1);
    if (!code) {
      if (withSecs.length === 1) return openFindSection(withSecs[0]);
      openModal(`<span class="eyebrow">FIND ANOTHER SECTION</span><h2 id="modalTitle">Which course?</h2>
        ${withSecs.length ? `<div class="pl-pick">${withSecs.map(c => `<button type="button" data-findsec="${esc(c)}"><b>${esc(c)}</b><span>now section ${esc(course(c).lecture?.id || '?')} · ${secsOf(c).length} sections</span></button>`).join('')}</div>`
          : `<p class="detail-text">None of the courses in your draft has more than one ${X.SECTION_QUARTER} section in our data.</p>`}`, true);
      return;
    }
    const cur = course(code)?.lecture?.id, now = draftSummary(), as = draftAssignment();
    const rows = secsOf(code).map(x => {
      const clash = plan.filter(o => o !== code && as[o] && overlapOf(x, as[o]));
      const fri = X.noFriday() && x.days.includes('F');
      const isCur = x.section === cur;
      const tag = isCur ? badge('info', 'Current section')
        : clash.length ? badge('bad', `Conflicts with ${clash.join(', ')}`) : fri ? badge('bad', 'Meets Friday') : badge('ok', LABEL.avoids);
      return `<li class="${isCur ? 'is-current' : ''}"><div><b>Section ${esc(x.section)}</b> · ${esc(secShort(x))} ${tag}
          ${isCur ? '' : beforeAfter(now, summaryWith(code, x), `With section ${x.section}`)}
          <details class="pl-more"><summary>More details</summary>${esc(x.instructor)} · SLN ${esc(x.sln)}</details></div>
        ${isCur ? '' : `<button type="button" class="${clash.length || fri ? 'act-secondary' : 'act-primary'}" data-fix="${esc(code)}|${esc(x.section)}">Switch to section ${esc(x.section)}</button>`}</li>`;
    }).join('');
    openModal(`<span class="eyebrow">FIND ANOTHER SECTION</span><h2 id="modalTitle">${esc(code)} · ${esc(course(code)?.title || '')}</h2>${constraintsLine()}
      <ul class="pl-secs">${rows}</ul>
      <p class="detail-text"><button type="button" class="act-link" data-alts="${esc(code)}">Other courses for the same requirement →</button></p>
      <p class="disclaimer">${esc(dataNote())} Switching only changes your planning draft; you can undo it.</p>`, true);
  }
  function applyFix(code, letter) {
    const c = course(code); if (!c) return;
    track(() => X.setSection(c, letter));
    if (!$('modal').classList.contains('hidden')) closeModal();
    notify(`${code} is now section ${letter}. Draft: ${draftSummary()}. Undo is in the plan panel.`);
  }

  /* ---------- course data from the backend ---------- */
  async function ensureCourse(code) {
    if (isReal(code)) return course(code);
    const r = await fetch(`${X.API}/courses/${encodeURIComponent(code)}`);
    if (!r.ok) throw new Error(`${code} is not in our ECE course data.`);
    const d = await r.json();
    X.upsert({ code: d.code, title: d.title, credits: d.credits === d.credits_max ? d.credits : `${d.credits}-${d.credits_max}`,
      reqLabel: d.requirement, reason: '', description: d.description, prereq_text: d.prereq_text, url: d.url,
      offered: d.offered, sections: d.sections });
    return course(code);
  }
  const post = (path, body) => fetch(`${X.API}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ profile: X.profilePayload(), ...body }) }).then(r => { if (!r.ok) throw new Error(); return r.json(); });
  const prereqBadge = o => o.prereq === 'future' ? badge('future', LABEL.future)
    : o.prereq === 'needs_verification' ? badge('verify', LABEL.verify) : badge('ok', 'Prerequisites met');
  const prereqDetail = o => [
    o.prereq === 'future' && o.missing.length ? `Missing: ${o.missing.join('; ')}` : '',
    o.grade_check?.length ? o.grade_check.map(g => `${g.code} needs ${g.min_grade} or higher (${g.why})`).join('; ') : '',
    o.recommended_prep?.length ? `Recommended preparation (not required): ${o.recommended_prep.join(', ')}` : ''
  ].filter(Boolean).map(t => `<small class="pl-detail">${esc(t)}</small>`).join('');
  const quartersText = code => (code || '').match(/Sp|A|W|S/g)?.map(q => ({ A: 'Autumn', W: 'Winter', Sp: 'Spring', S: 'Summer' })[q]).join(', ') || '';

  /* ---------- Other options (requirement alternatives) ---------- */
  async function openAlternatives(code) {
    openModal(`<span class="eyebrow">OTHER OPTIONS</span><h2 id="modalTitle">Loading options for ${esc(code)}…</h2>`, true);
    let d;
    try { await ensureCourse(code); d = await post('/alternatives', { code, plan }); }
    catch { $('modalBody').innerHTML = `<span class="eyebrow">OTHER OPTIONS</span><h2 id="modalTitle">Couldn't load options</h2><p class="detail-text">The Husky Path backend isn't reachable right now. Try again in a moment.</p>`; return; }
    const inPlan = plan.includes(code), noFri = X.noFriday(), times = X.hasSectionTimes(), as = draftAssignment();
    const others = plan.filter(c => c !== code && as[c]);
    const altCards = d.alternatives.map(a => {
      let fit = '', best = null;
      if (a.prereq !== 'future') {
        if (!times) fit = badge('info', `No ${studentProfile.quarter} section times`);
        else if (!a.sections.length) fit = badge('bad', `${LABEL.nomatch} in ${X.SECTION_QUARTER}`);
        else {
          best = a.sections.find(x => !others.some(o => overlapOf(x, as[o])) && !(noFri && x.days.includes('F')));
          fit = best ? badge('ok', `${others.length ? LABEL.avoids : LABEL.fits} · section ${best.section}`) : badge('bad', LABEL.nomatch);
        }
      }
      const main = a.prereq === 'future' ? '<small class="pl-detail">For future planning only.</small>'
        : inPlan ? `<button type="button" class="act-primary" data-alt-replace="${esc(code)}|${esc(a.code)}">Replace ${esc(code)} with ${esc(a.code)}</button><button type="button" class="act-secondary" data-whatif-swap="${esc(code)}|${esc(a.code)}">Preview first</button>`
        : `<button type="button" class="act-primary" data-alt-add="${esc(a.code)}">＋ Add ${esc(a.code)}</button>`;
      return `<article class="pl-alt"><div class="pl-alt-head"><b>${esc(a.code)} · ${esc(a.title)}</b><span>${esc(a.credits)} credits</span></div>
        <div>${prereqBadge(a)} ${fit}</div><div class="pl-actions">${main}</div>
        <details class="pl-more"><summary>More details</summary><small class="pl-detail">Counts toward ${esc(a.requirement)}. The UW ECE requirement lists ${esc(a.code)} as an “or” option, so it can count instead of ${esc(code)}.</small>
          ${prereqDetail(a)}${best ? `<small class="pl-detail">Section ${esc(best.section)} · ${esc(secShort(best))} · ${esc(best.instructor)}</small>` : ''}</details></article>`;
    }).join('');
    const offered = course(code)?.offered;
    $('modalBody').innerHTML = `<span class="eyebrow">OTHER OPTIONS</span>
      <h2 id="modalTitle">Instead of ${esc(code)} · ${esc(d.course.title)}</h2>${constraintsLine()}
      ${inPlan && times && secsOf(code).length > 1 ? `<div class="pl-same"><span>Keep ${esc(code)} at a different time?</span><button type="button" class="act-secondary" data-findsec="${esc(code)}">Find another section</button></div>` : ''}
      <h3 class="pl-h">Courses that meet the same requirement</h3>
      ${altCards || `<p class="pl-none">No other course meets this requirement in our data. Courses aren't substitutes unless the UW ECE requirement rules list them.</p>`}
      <details class="pl-more"><summary>Take it later instead</summary><p class="detail-text">You could take ${esc(code)} in a later quarter${offered ? `; it's usually offered ${esc(quartersText(offered))} (catalog pattern, not confirmed)` : ''}. Check which courses need it first.</p></details>
      <p class="disclaimer">${esc(dataNote())} Nothing changes in your draft until you choose an action.</p>`;
  }
  async function addAlt(code, letter) {
    await ensureCourse(code);
    const label = track(() => {
      if (!plan.includes(code)) plan = [...plan, code];
      if (letter) X.setSection(course(code), letter); else X.autoPick(course(code));
    });
    if (!$('modal').classList.contains('hidden')) closeModal();
    notify(label ? `Draft: ${label}. Now ${draftSummary()}.` : `${code} is already planned.`);
  }
  async function replaceAlt(orig, alt) {
    await ensureCourse(alt);
    const label = track(() => { plan = plan.map(c => (c === orig ? alt : c)).filter((c, i, a) => a.indexOf(c) === i); X.autoPick(course(alt)); });
    closeModal();
    notify(`Draft: ${label}. Now ${draftSummary()}.`);
  }

  /* ---------- scenarios (used by the What-if panel and chat previews) ---------- */
  // A scenario is a copy { plan, chosen, noFri, limit }. It never points at the real draft.
  const fromDraft = () => ({ plan: [...plan], chosen: { ...X.chosen }, noFri: X.noFriday(), limit: Number(studentProfile.credits) || 15 });
  const scenAssign = sc => X.hasSectionTimes() ? Object.fromEntries(sc.plan.filter(isReal).map(c => [c, secBy(c, sc.chosen[c]) || null])) : {};
  function pickIn(sc, code, avoidLetter) {
    const secs = secsOf(code); if (!secs.length) return null;
    const as = scenAssign(sc);
    const order = secs.filter(x => x.section !== avoidLetter)
      .sort((a, b) => (sc.noFri && a.days.includes('F')) - (sc.noFri && b.days.includes('F')));
    const good = order.find(x => Object.entries(as).every(([o, s]) => o === code || !overlapOf(x, s))) || order[0];
    if (good) sc.chosen[code] = good.section;
    return good;
  }
  // Apply parsed operations to a scenario copy. Returns notes about anything that couldn't be done.
  async function applyOps(sc, ops) {
    const notes = [];
    for (const op of ops) {
      if (op.op === 'nofri') sc.noFri = true;
      else if (op.op === 'limit') sc.limit = op.n;
      else if (op.op === 'remove') {
        if (sc.plan.includes(op.code)) sc.plan = sc.plan.filter(c => c !== op.code);
        else notes.push(`${op.code} isn't in your draft, so there's nothing to remove.`);
      } else if (op.op === 'add') {
        try { await ensureCourse(op.code); } catch { notes.push(`${op.code} isn't in our ECE course data.`); continue; }
        if (sc.plan.includes(op.code)) { notes.push(`${op.code} is already planned.`); continue; }
        sc.plan.push(op.code); delete sc.chosen[op.code]; pickIn(sc, op.code);
      } else if (op.op === 'section') {
        if (!sc.plan.includes(op.code)) { notes.push(`${op.code} isn't in your draft.`); continue; }
        if (!X.hasSectionTimes()) { notes.push(`No ${studentProfile.quarter} section times to change.`); continue; }
        if (op.letter) { if (secBy(op.code, op.letter)) sc.chosen[op.code] = op.letter; else notes.push(`${op.code} has no section ${op.letter} in our data.`); }
        else if (secsOf(op.code).length < 2) notes.push(`${op.code} has only one section in our data.`);
        else pickIn(sc, op.code, sc.chosen[op.code]);
      }
    }
    if (sc.noFri) sc.plan.filter(c => secBy(c, sc.chosen[c])?.days.includes('F')).forEach(c => pickIn(sc, c));
    return notes;
  }
  function changesOf(base, sc) {
    const out = [];
    base.plan.filter(c => !sc.plan.includes(c)).forEach(c => out.push({ sign: '−', text: `Remove ${c}` }));
    sc.plan.filter(c => !base.plan.includes(c)).forEach(c => {
      const s = X.hasSectionTimes() && secBy(c, sc.chosen[c]);
      out.push({ sign: '＋', text: `Add ${c}${s ? ` (section ${s.section} · ${secShort(s)})` : ''}` });
    });
    if (X.hasSectionTimes()) sc.plan.filter(c => base.plan.includes(c) && base.chosen[c] && sc.chosen[c] && base.chosen[c] !== sc.chosen[c])
      .forEach(c => out.push({ sign: '↔', text: `${c}: section ${base.chosen[c]} → ${sc.chosen[c]} (${secShort(secBy(c, sc.chosen[c]))})` }));
    return out;
  }
  async function compareHTML(base, sc) {
    try {
      const r = await post('/compare', { draft: base.plan, scenario: sc.plan });
      const grp = g => (/^ECE/.test(g) ? g : `ECE ${g}`);
      const req = r.requirement_changes.map(ch => ch.change === 'advanced'
        ? `<li>${badge('ok', 'advances')} ${esc(grp(ch.group))}: ${esc(ch.label)}</li>`
        : `<li>${badge('bad', 'no longer covered')} ${esc(grp(ch.group))}: still needs ${esc(ch.label)}</li>`).join('');
      const pre = r.scenario.courses.filter(c => !c.already_taken && c.prereq !== 'ready').map(c => `<li>${esc(c.code)}: ${prereqBadge(c)}${prereqDetail(c)}</li>`).join('');
      const taken = r.scenario.courses.filter(c => c.already_taken).map(c => `<li>${esc(c.code)}: ${badge('bad', 'Already completed or in progress')}</li>`).join('');
      return (req || '<li>ECE requirements: no change from your draft.</li>') + (pre || '<li>Prerequisites: met for every course here (based on what you entered).</li>') + taken;
    } catch { return '<li>Requirement check unavailable (backend not reachable).</li>'; }
  }
  // Put a finished scenario into the real draft (only after the student confirms).
  function commit(sc) {
    return track(() => {
      plan = [...sc.plan];
      sc.plan.filter(isReal).forEach(c => { if (sc.chosen[c] && X.hasSectionTimes()) X.setSection(course(c), sc.chosen[c]); else X.autoPick(course(c)); });
    });
  }

  /* ---------- What-if panel ---------- */
  let scen = null;   // { base: copy of the draft when started, plan, chosen, noFri, limit, stale }
  const panel = document.createElement('div');
  panel.id = 'whatifPanel'; panel.className = 'pl-panel hidden';
  panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-modal', 'true'); panel.setAttribute('aria-labelledby', 'whatifTitle');
  document.body.appendChild(panel);
  let allCodes = [];
  const knownCodes = new Set();
  fetch(`${X.API}/courses`).then(r => r.json()).then(d => {
    (d.courses || []).forEach(c => knownCodes.add(c.code));
    allCodes = (d.courses || []).map(c => `${c.code} · ${c.title}`);
  }).catch(() => {});

  const sameDraft = base => base && base.plan.join() === plan.join() && plan.every(c => base.chosen[c] === X.chosen[c]);
  const newScenario = () => { scen = { base: fromDraft(), ...fromDraft(), stale: false }; };
  function openWhatIf(sc) {
    if (sc) scen = sc;
    else if (!scen) newScenario();
    else scen.stale = !sameDraft(scen.base);
    if (!$('modal').classList.contains('hidden')) closeModal();
    panel.classList.remove('hidden');
    document.body.classList.add('pl-panel-open');
    renderWhatIf();
    panel.querySelector('#whatifTitle')?.focus();
  }
  function closeWhatIf() { panel.classList.add('hidden'); document.body.classList.remove('pl-panel-open'); }

  let compareSeq = 0;
  function renderWhatIf(confirming = false) {
    const times = X.hasSectionTimes(), base = scen.base, as = scenAssign(scen);
    const issues = times ? analyze(scen.plan.filter(isReal), as, scen.noFri) : [];
    const changes = changesOf(base, scen);
    const before = summary(base.plan, scenAssign(base), base.noFri, base.limit), after = summary(scen.plan, as, scen.noFri, scen.limit);
    const row = c => {
      const co = course(c), sec = secBy(c, scen.chosen[c]);
      const control = !times ? `<small>No ${esc(studentProfile.quarter)} section times</small>`
        : secsOf(c).length > 1 ? `<select aria-label="Section for ${esc(c)}" data-scen-sec="${esc(c)}">${secsOf(c).map(x => `<option value="${esc(x.section)}" ${x.section === scen.chosen[c] ? 'selected' : ''}>Section ${esc(x.section)} · ${esc(secShort(x))}</option>`).join('')}</select>`
        : `<small>${sec ? `Section ${esc(sec.section)} · ${esc(secShort(sec))}` : `No ${X.SECTION_QUARTER} section in our data`}</small>`;
      return `<li><div><b>${esc(c)}</b> <span>${esc(co?.title || '')}</span> <em>${esc(co?.creditsText || co?.credits || '?')} cr</em></div>${control}<button type="button" class="pl-x" data-scen-remove="${esc(c)}" aria-label="Remove ${esc(c)} from preview">×</button></li>`;
    };
    panel.innerHTML = `<div class="pl-panel-inner">
      <div class="pl-panel-head"><div><span class="eyebrow">PREVIEW A WHAT-IF</span>
        <h2 id="whatifTitle" tabindex="-1">Try changes without touching your draft</h2>
        <p class="pl-preview-banner">Preview only. Your draft doesn't change unless you choose <b>Apply to draft</b>. Previews are cleared when you refresh.</p></div>
        <button type="button" class="close" data-scen-close aria-label="Close preview">×</button></div>
      ${scen.stale ? `<div class="pl-stale" role="status"><b>Your draft changed after this preview started.</b> <button type="button" data-scen-refresh>Start from my current draft</button><button type="button" class="act-secondary" data-scen-keep>Keep this preview</button></div>` : ''}
      ${beforeAfter(before, after, 'Preview')}
      <div class="pl-cols">
        <section class="pl-scen"><h3>Preview plan</h3><ul class="pl-list">${scen.plan.length ? scen.plan.map(row).join('') : '<li class="pl-empty">No courses in this preview.</li>'}</ul>
          <form class="pl-add" data-scen-add-form><label for="scenAdd">Add a course</label><div><input id="scenAdd" list="scenCodes" placeholder="e.g. CSE 122" autocomplete="off"><datalist id="scenCodes">${allCodes.map(c => `<option value="${esc(c)}">`).join('')}</datalist><button type="submit" class="act-secondary">Add</button></div><small class="pl-add-msg" role="status"></small></form>
          <div class="pl-scen-constraints"><label><input type="checkbox" data-scen-nofri ${scen.noFri ? 'checked' : ''}> No Friday classes</label>
            <label>Credit limit <input type="number" min="1" max="25" value="${scen.limit}" data-scen-limit></label><small>Only for this preview; your saved preferences don't change.</small></div></section>
        <section><h3>What changes</h3><ul class="pl-changes">${changes.length ? changes.map(ch => `<li><b>${ch.sign}</b> ${esc(ch.text)}</li>`).join('') : '<li>No changes from your draft yet.</li>'}</ul>
          ${issues.length ? `<div class="pl-issues">${issues.map(it => `<p class="pl-issue-line ${it.type}">⚠ ${esc(it.text)}${it.fixes[0] ? ` <button type="button" class="act-link" data-scen-fix="${esc(it.fixes[0].code)}|${esc(it.fixes[0].sec.section)}">Try ${esc(it.fixes[0].code)} section ${esc(it.fixes[0].sec.section)}</button>` : ''}</p>`).join('')}</div>` : ''}
          <ul class="pl-checks" id="scenReq"><li>Checking ECE requirements…</li></ul>
          <details class="pl-more"><summary>Your current draft</summary><ul class="pl-changes">${base.plan.length ? base.plan.map(c => { const s = secBy(c, base.chosen[c]); return `<li>${esc(c)}${s && times ? ` · section ${esc(s.section)} · ${esc(secShort(s))}` : ''}</li>`; }).join('') : '<li>Empty</li>'}</ul></details></section>
      </div>
      ${confirming ? `<div class="pl-confirm" role="alertdialog" aria-labelledby="confirmTitle"><b id="confirmTitle">Apply this preview to your draft?</b>
          ${beforeAfter(draftSummary(), after, 'After applying')}
          <p>${esc(changes.map(c => c.text).join('; ') || 'No course changes')}. Your preferences don't change. You can undo this. Nothing is registered.</p>
          <button type="button" class="act-primary" data-scen-apply-yes>Yes, apply to draft</button><button type="button" class="act-secondary" data-scen-apply-no>Cancel</button></div>`
        : `<div class="pl-panel-actions"><button type="button" class="act-secondary" data-scen-reset>Start over</button><button type="button" class="act-secondary" data-scen-close>Close (keep preview)</button><button type="button" class="act-primary" data-scen-apply ${changes.length ? '' : 'disabled'}>Apply to draft…</button></div>`}
      <p class="disclaimer">${esc(dataNote())}</p></div>`;
    const seq = ++compareSeq;
    compareHTML(base, scen).then(html => { if (seq === compareSeq && $('scenReq')) $('scenReq').innerHTML = html; });
  }
  async function scenAdd(raw) {
    const code = (raw || '').split('·')[0].trim().toUpperCase().replace(/\s+/g, ' ');
    const msg = panel.querySelector('.pl-add-msg');
    if (!code) return;
    const notes = await applyOps(scen, [{ op: 'add', code }]);
    if (notes.length && msg) { msg.textContent = notes.join(' '); return; }
    renderWhatIf();
  }

  /* ---------- what-if questions typed in the chat → a structured preview card ---------- */
  const WHATIF = /^\s*(what if|what happens if|if i\b|suppose|could i (swap|replace|switch|move|drop))|\binstead of\b|\bswap\b|\breplace\b/i;
  function codesIn(text) {
    const out = [];
    const re = /\b([A-Z]{1,6}(?: [A-Z]{1,2})?)\s*(\d{3})\b/g;
    for (const m of text.toUpperCase().matchAll(re)) {
      const words = m[1].split(' ');
      let code = null;
      for (let i = 0; i < words.length && !code; i++) { const c = `${words.slice(i).join(' ')} ${m[2]}`; if (knownCodes.has(c) || isReal(c)) code = c; }
      if (code) out.push({ code, index: m.index + m[0].length - code.length });
    }
    return out;
  }
  function parseWhatIf(text) {
    if (!WHATIF.test(text)) return null;
    const ops = [], used = new Set(), codes = codesIn(text);
    const before = (c, n = 24) => text.slice(Math.max(0, c.index - n), c.index).toLowerCase();
    const instead = text.toLowerCase().indexOf('instead of');
    if (instead >= 0) {
      codes.forEach(c => { if (c.index > instead) { ops.push({ op: 'remove', code: c.code }); used.add(c.code); } });
      codes.forEach(c => { if (c.index < instead && !used.has(c.code)) { ops.push({ op: 'add', code: c.code }); used.add(c.code); } });
    } else if (/\b(replace|swap)\b/i.test(text) && codes.length >= 2) {
      ops.push({ op: 'remove', code: codes[0].code }, { op: 'add', code: codes[1].code });
      used.add(codes[0].code); used.add(codes[1].code);
    }
    for (const c of codes) {
      if (used.has(c.code)) continue;
      const after = text.slice(c.index, c.index + 60);
      const sec = after.match(/section\s+([A-Z])\b/i);
      if (/(drop|remove|without|skip|don'?t take|not take|cut)\s*$/.test(before(c))) ops.push({ op: 'remove', code: c.code });
      else if (/(move|switch|change|put)\s*$/.test(before(c)) || sec || /another section|a different section|other section/i.test(after))
        ops.push({ op: 'section', code: c.code, letter: sec ? sec[1].toUpperCase() : null });
      else ops.push({ op: 'add', code: c.code });
      used.add(c.code);
    }
    if (/(can'?t|cannot|no|without|avoid|skip)\s+(take\s+|have\s+)?(any\s+)?friday/i.test(text)) ops.push({ op: 'nofri' });
    const lim = text.match(/(\d{1,2})\s*-?\s*credits?/i);
    if (lim && /(keep|limit|max|only|at most|under|load|cap|stay)/i.test(text)) ops.push({ op: 'limit', n: Number(lim[1]) });
    return ops.length ? ops : null;
  }
  const previews = {};
  let previewSeq = 0;
  const wiActions = id => `<button type="button" class="act-primary" data-wi-apply="${id}">Apply to draft…</button><button type="button" class="act-secondary" data-wi-open="${id}">Edit in What-if</button><button type="button" class="act-link" data-wi-discard="${id}">Discard</button>`;
  async function previewInChat(text, ops) {
    const id = `wi${++previewSeq}`;
    const base = fromDraft(), sc = fromDraft();
    const notes = await applyOps(sc, ops);
    previews[id] = { ops, sc, base };
    const changes = changesOf(base, sc);
    const rules = [sc.noFri && !base.noFri ? 'No Friday classes (preview only)' : '', sc.limit !== base.limit ? `${sc.limit}-credit limit (preview only): ${credits(sc.plan) > sc.limit ? `over by ${credits(sc.plan) - sc.limit} credits` : `your ${credits(sc.plan)} credits fit`}` : ''].filter(Boolean);
    const issues = X.hasSectionTimes() ? analyze(sc.plan.filter(isReal), scenAssign(sc), sc.noFri) : [];
    const html = `<div class="wi-card" data-wi="${id}"><span class="eyebrow">WHAT-IF PREVIEW · NOT APPLIED</span>
      ${beforeAfter(summary(base.plan, scenAssign(base), base.noFri, sc.limit !== base.limit ? sc.limit : 0), summary(sc.plan, scenAssign(sc), sc.noFri, sc.limit), 'Preview')}
      <ul class="pl-changes">${changes.map(ch => `<li><b>${ch.sign}</b> ${esc(ch.text)}</li>`).join('') || '<li>No course changes.</li>'}
        ${rules.map(r => `<li><b>⚙</b> ${esc(r)}</li>`).join('')}${notes.map(n => `<li class="wi-note">ℹ ${esc(n)}</li>`).join('')}</ul>
      ${issues.length ? `<div class="pl-issues">${issues.map(it => `<p class="pl-issue-line ${it.type}">⚠ ${esc(it.text)}${it.none ? ` ${esc(it.none)}` : ''}</p>`).join('')}</div>` : ''}
      <ul class="pl-checks" data-wi-checks><li>Checking ECE requirements…</li></ul>
      <div class="wi-actions">${changes.length ? wiActions(id) : `<button type="button" class="act-secondary" data-wi-open="${id}">Edit in What-if</button><button type="button" class="act-link" data-wi-discard="${id}">Discard</button>`}</div>
      <p class="wi-foot">Your draft hasn't changed. ${esc(dataNote())}</p></div>`;
    const el = addMessage(html, 'assistant');
    compareHTML(base, sc).then(h => { const box = el.querySelector('[data-wi-checks]'); if (box) box.innerHTML = h; });
    X.history.push({ role: 'user', text }, { role: 'assistant', text: `What-if PREVIEW ONLY, not applied to the draft: ${changes.map(c => c.text).join('; ') || 'no course changes'}.` });
  }
  const prevSend = send;
  send = function (text = $('messageInput').value.trim()) {
    const ops = text ? parseWhatIf(text) : null;
    if (!ops) return prevSend(text);
    addMessage(text, 'user');
    $('messageInput').value = ''; $('messageInput').style.height = 'auto';
    previewInChat(text, ops);
  };

  /* ---------- clicks ---------- */
  document.addEventListener('click', e => {
    const t = e.target.closest('button'); if (!t) return;
    const d = t.dataset;
    if ('undo' in d) undo();
    else if (d.tool === 'fix') openFix();
    else if (d.tool === 'section') openFindSection();
    else if (d.tool === 'whatif') openWhatIf();
    else if (d.findsec) openFindSection(d.findsec);
    else if (d.fix) { const [c, s] = d.fix.split('|'); applyFix(c, s); }
    else if (d.alts) openAlternatives(d.alts);
    else if (d.addsec) { const [c, s] = d.addsec.split('|'); addAlt(c, s); }
    else if (d.altAdd) addAlt(d.altAdd);
    else if (d.altReplace) { const [o, a] = d.altReplace.split('|'); replaceAlt(o, a); }
    else if (d.whatifSwap) {
      const [o, a] = d.whatifSwap.split('|');
      const base = fromDraft(), sc = fromDraft();
      applyOps(sc, [{ op: 'remove', code: o }, { op: 'add', code: a }]).then(() => openWhatIf({ base, ...sc, stale: false }));
    }
    else if (d.wiApply) {
      const p = previews[d.wiApply]; if (!p) return;
      t.closest('.wi-actions').innerHTML = `<div class="pl-confirm"><b>Apply these changes to your draft?</b><p>${esc(changesOf(p.base, p.sc).map(c => c.text).join('; '))}. Preferences don't change. You can undo this.</p>
        <button type="button" class="act-primary" data-wi-yes="${d.wiApply}">Yes, apply to draft</button><button type="button" class="act-secondary" data-wi-no="${d.wiApply}">Cancel</button></div>`;
    }
    else if (d.wiNo) t.closest('.wi-actions').innerHTML = wiActions(d.wiNo);
    else if (d.wiYes) {
      const p = previews[d.wiYes], card = t.closest('.wi-card'); if (!p) return;
      const sc = fromDraft();   // re-run the same changes on today's draft, so nothing stale is applied
      applyOps(sc, p.ops).then(() => {
        const label = commit(sc);
        card.classList.add('is-applied');
        card.querySelector('.eyebrow').textContent = 'WHAT-IF · APPLIED TO DRAFT';
        card.querySelector('.wi-actions').innerHTML = `<p class="wi-done">✓ Applied to your draft${label ? `: ${esc(label)}` : ''}. <button type="button" class="act-link" data-undo>Undo</button></p>`;
        card.querySelector('.wi-foot').textContent = `Draft now: ${draftSummary()}.`;
        X.history.push({ role: 'assistant', text: `The student applied that what-if to the draft: ${label}.` });
        delete previews[d.wiYes];
      });
    }
    else if (d.wiOpen) {
      const p = previews[d.wiOpen]; if (!p) return;
      const base = fromDraft(), sc = fromDraft();
      applyOps(sc, p.ops).then(() => openWhatIf({ base, ...sc, stale: false }));
    }
    else if (d.wiDiscard) {
      const card = t.closest('.wi-card');
      card.classList.add('is-discarded');
      card.innerHTML = '<p class="wi-done">Preview discarded. Your draft is unchanged.</p>';
      delete previews[d.wiDiscard];
    }
    else if ('scenClose' in d) closeWhatIf();
    else if ('scenRemove' in d) { scen.plan = scen.plan.filter(c => c !== d.scenRemove); renderWhatIf(); }
    else if (d.scenFix) { const [c, s] = d.scenFix.split('|'); scen.chosen[c] = s; renderWhatIf(); }
    else if ('scenReset' in d || 'scenRefresh' in d) { newScenario(); renderWhatIf(); }
    else if ('scenKeep' in d) { scen.stale = false; scen.base = fromDraft(); renderWhatIf(); }
    else if ('scenApply' in d) renderWhatIf(true);
    else if ('scenApplyNo' in d) renderWhatIf();
    else if ('scenApplyYes' in d) {
      const label = commit(scen);
      scen = null;
      closeWhatIf();
      notify(label ? `Applied to your draft: ${label}. Undo is in the plan panel.` : 'Your draft already matched the preview.');
    }
  });
  panel.addEventListener('change', e => {
    const t = e.target;
    if (t.dataset.scenSec) { scen.chosen[t.dataset.scenSec] = t.value; renderWhatIf(); }
    else if ('scenNofri' in t.dataset) { scen.noFri = t.checked; if (scen.noFri) scen.plan.filter(c => secBy(c, scen.chosen[c])?.days.includes('F')).forEach(c => pickIn(scen, c)); renderWhatIf(); }
    else if ('scenLimit' in t.dataset) { scen.limit = Math.max(1, Math.min(25, Number(t.value) || 15)); renderWhatIf(); }
  });
  panel.addEventListener('submit', e => {
    if (!e.target.matches('[data-scen-add-form]')) return;
    e.preventDefault(); scenAdd(panel.querySelector('#scenAdd').value);
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !panel.classList.contains('hidden') && $('modal').classList.contains('hidden')) closeWhatIf();
  });

  window.HPPlanner = { parseWhatIf };   // for testing
  renderPlan();
})();
