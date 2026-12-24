/* Husky Path: connects Adeline's front end to the Husky Path backend (POST /chat, /check),
   including section times (SLNs, instructors) when the backend has them for the target quarter on the calendar and in the plan.
   Loaded after chat.js and enhancements.js. Real UW courses come from the backend. When it can't be
   reached the app says so; her scripted demo replies (fictional courses in data.js) are no longer shown. */
(() => {
  // Same address when the backend serves this page; otherwise assume it runs locally.
  const API = location.protocol.startsWith('http') ? '' : 'http://127.0.0.1:8000';
  const QUARTER = { A: 'Autumn', W: 'Winter', Sp: 'Spring', S: 'Summer' };
  const quarters = code => (code || '').match(/Sp|A|W|S/g)?.map(q => QUARTER[q]).join(', ') || '';
  const history = [];

  /* ---------- every visitor starts with a blank profile and adds their own courses ---------- */
  Object.assign(defaultProfile, {
    name: '', major: '', program: '', status: '', quarter: 'Spring 2027', credits: 15, completed: '', in_progress: '', goals: ''
  });
  profileField.in_progress = 'studentInProgress';
  try {   // browsers that saved the old fictional sample student start fresh
    const saved = JSON.parse(localStorage.getItem(PROFILE_KEY) || 'null');
    if (saved && saved.name === 'Jordan Lee') localStorage.removeItem(PROFILE_KEY);
    else if (saved && saved.quarter === 'Winter 2027') {   // Winter has started: plan for Spring now
      saved.quarter = 'Spring 2027';
      localStorage.setItem(PROFILE_KEY, JSON.stringify(saved));
    }
  } catch { /* storage blocked: nothing saved anyway */ }
  studentProfile = readProfile();
  const hasCourses = () => Boolean((studentProfile.completed || '').trim() || (studentProfile.in_progress || '').trim());
  const firstName = () => (studentProfile.name || '').trim().split(/\s+/)[0];
  prefs = ['~15 credits'];
  D.suggestedPrefs = ['No Friday classes', '~12 credits', 'Mornings preferred', 'In-person only', 'Interested in machine learning',
    'Interested in AI', 'Interested in systems and security', 'Interested in web and app development',
    'Interested in robotics', 'Interested in embedded systems', 'Interested in energy systems', 'Balance technical and writing-heavy courses'];

  const prevSync = syncProfile;
  syncProfile = function () {
    prevSync();
    $('topbarQuarter').textContent = `${studentProfile.quarter} · UW catalog data`;
    const name = (studentProfile.name || '').trim();
    $('profileName').textContent = name || 'Add your profile';
    $('profileInitial').textContent = (name[0] || '?').toUpperCase();
    document.querySelector('.welcome .bubble b').textContent = name ? `Hi ${firstName()}! What would you like help with?` : 'Hi! What would you like help with?';
    let nudge = document.querySelector('.profile-nudge');
    if (!nudge) {
      nudge = document.createElement('div');
      nudge.className = 'profile-nudge';
      nudge.innerHTML = '<span>Start by adding your courses so answers fit you: import your unofficial transcript or type what you\'ve taken.</span><button type="button" data-open-profile>Add my courses →</button>';
      document.querySelector('.welcome .bubble').appendChild(nudge);
    }
    nudge.hidden = hasCourses();
  };
  document.addEventListener('click', event => {
    if (event.target.closest('[data-open-profile]')) showView('profile');
  });

  const prevAdd = addMessage;   // user avatar shows the student's initial instead of a fixed "J"
  addMessage = function (html, who) {
    const el = prevAdd(html, who);
    const av = el && el.querySelector('.user-avatar');
    if (av) av.textContent = ((studentProfile.name || '').trim()[0] || '?').toUpperCase();
    return el;
  };

  /* ---------- sections for one quarter (team data from the Time Schedule, if the backend has it) ---------- */
  const DAYNAME = { M: 'Mon', T: 'Tue', W: 'Wed', Th: 'Thu', F: 'Fri' };
  const clock12 = m => `${(Math.floor(m / 60) + 11) % 12 + 1}:${String(m % 60).padStart(2, '0')}`;
  const half = m => (m < 12 * 60 ? 'AM' : 'PM');
  const timeText = s => `${s.days.map(d => DAYNAME[d]).join(' · ')}, ${clock12(s.start)}${half(s.start) === half(s.end) ? '' : ' ' + half(s.start)}–${clock12(s.end)} ${half(s.end)}`;
  const toMeeting = s => ({ id: s.section, days: s.days, s: s.start, e: s.end, sln: s.sln,
    time: timeText(s), location: `SLN ${s.sln}`, instructor: s.instructor });
  const RMP = 'https://www.ratemyprofessors.com/search/professors/1530?q=';
  const isStaff = name => !name || /^(staff|tba)$/i.test(name.trim());
  const rmpLink = name => isStaff(name) ? '' : `<a href="${RMP}${encodeURIComponent(name.split(',')[0].trim())}" target="_blank" rel="noopener noreferrer">Rate My Professors ↗</a>`;
  const chosen = {};   // course code -> chosen section letter
  // The backend says which quarter it has section times for (null = none yet). We never draw or quote times
  // for any other quarter.
  let SECTION_QUARTER = null;
  fetch(`${API}/health`).then(r => r.json()).then(h => { SECTION_QUARTER = h.sections_quarter || null; }).catch(() => {});
  const hasSectionTimes = () => Boolean(SECTION_QUARTER) && (studentProfile.quarter || SECTION_QUARTER) === SECTION_QUARTER;
  const noTimesText = () => SECTION_QUARTER
    ? `No ${studentProfile.quarter} section times in our data (we only have ${SECTION_QUARTER}) · check MyPlan`
    : `${studentProfile.quarter} section times aren't in our data yet · check MyPlan or the Time Schedule`;
  const noFriday = () => prefs.some(p => /friday/i.test(p));

  function setSection(c, letter) {
    const sec = (c.sections || []).find(x => x.section === letter) || (c.sections || [])[0];
    c.lecture = sec ? toMeeting(sec) : null;
    if (sec) chosen[c.code] = sec.section;
  }

  // Pick a section that doesn't overlap anything already in the plan (and avoids Friday if preferred).
  function autoPick(c) {
    if (!c.sections || !c.sections.length || !hasSectionTimes()) { c.lecture = null; return; }
    if (chosen[c.code]) return setSection(c, chosen[c.code]);
    const others = plan.filter(code => code !== c.code).map(course).filter(Boolean).flatMap(meetings);
    const clash = x => others.some(m => m.days.some(d => x.days.includes(d)) && x.start < m.e && m.s < x.end);
    const order = [...c.sections].sort((a, b) => (noFriday() && a.days.includes('F')) - (noFriday() && b.days.includes('F')));
    setSection(c, (order.find(x => !clash(x)) || order[0]).section);
  }

  /* ---------- real courses from the backend, stored alongside the sample ones ---------- */
  function upsert(card) {
    const real = {
      code: card.code, title: card.title, credits: parseInt(card.credits, 10) || 0, creditsText: String(card.credits),
      reqLabel: card.reqLabel, reason: card.reason, description: card.description, prereq: card.prereq_text,
      url: card.url, offered: card.offered, sections: card.sections || [], lecture: null, quiz: null, tags: [], real: true
    };
    if (chosen[real.code] && hasSectionTimes()) setSection(real, chosen[real.code]);
    const i = D.courses.findIndex(c => c.code === card.code);
    if (i >= 0) D.courses[i] = real; else D.courses.push(real);
  }

  /* Course card: the recommendation and one next step first; everything else behind "More details". */
  const secShortText = x => `${x.days.join('')} ${clock12(x.start)}–${clock12(x.end)} ${half(x.end)}`;
  function cardStatus(warns) {
    if (warns.some(w => /already completed|taking this now/i.test(w))) return 'taken';
    if (warns.some(w => /^Prerequisites not met/.test(w))) return 'notmet';
    if (warns.some(w => /needs a grade check/.test(w))) return 'verify';
    return 'ok';
  }
  const STATUS_CHIP = { taken: ['muted', 'Already completed or in progress'], notmet: ['bad', 'Prerequisites not met yet'],
    verify: ['warn', 'Prerequisite needs verification'], ok: ['ok', 'Prerequisites met'] };
  // The part of a card that depends on the draft; redrawn whenever the draft changes.
  function cardLive(code, sugg, status) {
    const c = course(code); if (!c) return '';
    const inPlan = plan.includes(code), times = hasSectionTimes();
    const cur = inPlan && c.lecture ? (c.sections || []).find(x => x.section === c.lecture.id) : null;
    const sug = times && sugg ? (c.sections || []).find(x => x.section === sugg) : null;
    const [kind, text] = STATUS_CHIP[status] || STATUS_CHIP.ok;
    const chips = [`<span class="chip chip-${kind}">${esc(text)}</span>`];
    if (inPlan) chips.unshift('<span class="chip chip-planned">✓ Already planned</span>');
    if (!times) chips.push(`<span class="chip chip-muted">No ${esc(studentProfile.quarter)} section times</span>`);
    else if (cur) chips.push(`<span class="chip chip-muted">Your section ${esc(cur.section)} · ${esc(secShortText(cur))}</span>`);
    else if (sug) chips.push(`<span class="chip chip-muted">Suggested section ${esc(sug.section)} · ${esc(secShortText(sug))}</span>`);
    else if (!(c.sections || []).length) chips.push(`<span class="chip chip-muted">No ${SECTION_QUARTER} section in our data</span>`);
    let main;
    if (status === 'taken') main = '';
    else if (inPlan && sug && cur && sug.section !== cur.section)
      main = `<button class="act-primary" data-fix="${esc(code)}|${esc(sug.section)}">Switch to section ${esc(sug.section)}</button>`;
    else if (inPlan) main = `<button class="act-link" data-remove="${esc(code)}">Remove from draft</button>`;
    else if (sug) main = `<button class="act-primary" data-addsec="${esc(code)}|${esc(sug.section)}">＋ Add course (section ${esc(sug.section)})</button>`;
    else main = `<button class="act-primary" data-add="${esc(code)}">＋ Add course</button>`;
    return `<div class="rec-status">${chips.join('')}</div>
      <div class="rec-actions"><span>${main}${status === 'taken' ? '' : `<button class="act-secondary" data-alts="${esc(code)}">Other options</button>`}</span></div>`;
  }
  const prevCard = cardHTML;
  cardHTML = function (card) {
    const c = course(card.code);
    if (!c || !c.real) return prevCard(card);
    const warns = card.warns || [], status = cardStatus(warns);
    const sectionsList = hasSectionTimes() && c.sections.length
      ? `<li>${SECTION_QUARTER} sections: ${c.sections.map(x => `${esc(x.section)} · ${esc(secShortText(x))} · ${esc(x.instructor)}`).join('; ')}</li>` : '';
    return `<article class="recommendation real-course" data-card="${esc(c.code)}" data-sugg="${esc(card.sugg || '')}" data-status="${status}">
      <div class="rec-top"><b>${esc(c.code)} · ${esc(c.title)}</b><small>${esc(c.creditsText)} credits</small></div>
      <p class="rec-why">${esc(card.reason || c.reason || '')}</p>
      <div class="rec-live">${cardLive(c.code, card.sugg, status)}</div>
      <details class="rec-more"><summary>More details</summary><ul class="rec-notes">
        <li>Counts toward: ${esc(c.reqLabel)}</li><li class="prereq">Prerequisites: ${esc(c.prereq)}</li>
        ${(card.fits || []).filter(f => !/^Counts toward/.test(f)).map(f => `<li class="fit">✓ ${esc(f)}</li>`).join('')}${warns.map(w => `<li class="warn">⚠ ${esc(w)}</li>`).join('')}
        ${sectionsList}<li>Usually offered: ${esc(quarters(c.offered) || 'not listed')} (catalog pattern, not confirmed)</li></ul>
        <button class="act-link" data-details="${esc(c.code)}">Full course page</button> <span class="source">UW catalog · verify in MyPlan</span></details></article>`;
  };
  // Keep every reply consistent with the draft: card actions, "Already planned", and the credit line.
  function refreshReplies() {
    document.querySelectorAll('.real-course[data-card]').forEach(el => {
      const live = el.querySelector('.rec-live');
      if (live) live.innerHTML = cardLive(el.dataset.card, el.dataset.sugg, el.dataset.status);
    });
    document.querySelectorAll('.credit-line[data-codes]').forEach(el => { el.innerHTML = creditLineText(el.dataset.codes.split(','), Number(el.dataset.now) || 0); });
  }
  function creditLineText(codes, now) {
    const planned = codes.filter(c => plan.includes(c)), notYet = codes.filter(c => !plan.includes(c));
    const cr = list => list.reduce((n, c) => n + (course(c)?.credits || 0), 0);
    return `<b>Suggested: ${codes.length} course${codes.length > 1 ? 's' : ''} · ${cr(codes)} credits</b>`
      + (planned.length ? ` · ${planned.length} already planned` : '')
      + (notYet.length ? ` · ${notYet.length} not added yet (${cr(notYet)} credits)` : ' · all in your draft')
      + (now ? ` · You're taking ${now} credits now` : '');
  }

  /* ---------- chat: ask the backend, fall back to the scripted demo ---------- */
  const profilePayload = () => ({
    name: studentProfile.name, major: studentProfile.major, program: studentProfile.program || null,
    status: studentProfile.status || null, quarter: studentProfile.quarter,
    credits: Number(studentProfile.credits) || 15, completed: studentProfile.completed || '',
    in_progress: studentProfile.in_progress || '', goals: studentProfile.goals || ''
  });

  async function askBackend(text) {
    const res = await fetch(`${API}/chat`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, profile: profilePayload(), preferences: prefs, plan, history: history.slice(-6),
        plan_sections: Object.fromEntries(plan.filter(c => chosen[c]).map(c => [c, chosen[c]])) })
    });
    if (res.status === 429 || res.status === 400) {   // over the per-visitor limit, or a bad question
      const err = new Error('limit'); err.detail = (await res.json().catch(() => ({}))).detail; throw err;
    }
    if (!res.ok) throw new Error(`Backend returned ${res.status}`);
    return res.json();
  }

  const followHTML = (label, items) => items && items.length
    ? `<div class="followup">${label}<br>${items.map(f => `<button data-follow="${esc(f)}">${esc(f)}</button>`).join('')}</div>` : '';

  // Light Markdown for AI answers: **bold**, "- " bullet lists and paragraphs. Escapes everything first.
  function mdLite(text) {
    const inline = t => esc(t).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    const out = []; let list = null;
    for (const raw of String(text || '').split(/\n/)) {
      const line = raw.trim();
      const item = line.match(/^[-*•]\s+(.*)$/);
      if (item) { (list = list || []).push(`<li>${inline(item[1])}</li>`); continue; }
      if (list) { out.push(`<ul>${list.join('')}</ul>`); list = null; }
      if (line) out.push(`<p>${inline(line)}</p>`);
    }
    if (list) out.push(`<ul>${list.join('')}</ul>`);
    return out.join('');
  }

  function renderBackendReply(r) {
    r.cards.forEach(upsert);
        const source = r.source === 'ai' && r.general
      ? `General advice from Claude, not from UW data (${r.seconds}s). Check UW specifics in MyPlan, DARS or with an adviser.`
      : r.source === 'ai'
      ? `Answered by AI from UW catalog data (${r.seconds}s). ${r.disclaimer}`
      : `AI is offline, so this answer comes from rule checks on UW catalog data. ${r.disclaimer}`;
    const generic = hasCourses() ? ''
      : '<p class="advisor-caveat">I don\'t know your courses yet, so this is general advice for a new student. <button type="button" class="inline-link" data-open-profile>Add your courses</button> for a personal plan.</p>';
    const fresh = r.cards.filter(c => !(c.warns || []).some(w => /already completed|taking this now/.test(w)));
    const freshCodes = fresh.map(c => c.code);
    const credits = fresh.length
      ? `<p class="credit-line" data-codes="${esc(freshCodes.join(','))}" data-now="${r.current_credits || 0}">${creditLineText(freshCodes, r.current_credits || 0)}</p>` : '';
    const letters = (r.sections_plan && r.sections_plan.letters) || {};
    const notice = r.constraint_notice
      ? `<div class="constraint-notice"><b>⚠ ${esc(r.constraint_notice.text)}</b><div><button data-constraint="relax">${esc(r.constraint_notice.options[0])}</button><button data-constraint="keep">${esc(r.constraint_notice.options[1])}</button></div></div>` : '';
    return generic + (r.title ? `<b class="answer-title">${esc(r.title)}</b>` : '') + `<div class="answer-intro">${mdLite(r.intro)}</div>`
      + (r.quarter_notice ? `<p class="advisor-caveat">ℹ ${esc(r.quarter_notice)}</p>` : '')
      + notice + credits
      + (r.workload_warning ? `<p class="advisor-caveat">⚠ ${esc(r.workload_warning)}</p>` : '')
      + r.cards.map(c => cardHTML({ code: c.code, reason: c.reason, fits: c.fits, warns: c.warns, sugg: letters[c.code] })).join('')
      + (r.cards.length || r.title || r.general ? `<p class="source-line">${esc(source)}</p>` : '')+ followHTML('Ask a follow-up:', r.follow);
  }

  // Requirement labels ("Counts toward …") follow the student's program.
  const programQuery = () => new URLSearchParams({ program: studentProfile.program || '', status: studentProfile.status || '' }).toString();

  /* ---------- course updates from the chat ("I finished MATH 124 with a 3.7, add CSE 311 to my plan") ----------
     The backend reads the message, updates the courses and says what changed; the app saves the same update here.
     Every update can be undone from the message. */
  const undoStore = {};
  let updateCount = 0;
  async function loadCourse(code) {
    if (course(code)?.real) return course(code);
    const r = await fetch(`${API}/courses/${encodeURIComponent(code)}?${programQuery()}`);
    if (!r.ok) return null;
    const d = await r.json();
    upsert({ code: d.code, title: d.title, credits: d.credits === d.credits_max ? d.credits : `${d.credits}-${d.credits_max}`,
      reqLabel: d.requirement, reason: '', description: d.description, prereq_text: d.prereq_text, url: d.url,
      offered: d.offered, sections: d.sections });
    return course(code);
  }
  function saveProfileHere() {
    try { localStorage.setItem(PROFILE_KEY, JSON.stringify(studentProfile)); } catch { /* storage blocked */ }
    syncProfile();
  }
  async function applyCourseUpdate(cu) {
    const id = `u${++updateCount}`;
    undoStore[id] = { completed: studentProfile.completed || '', in_progress: studentProfile.in_progress || '', plan: [...plan] };
    studentProfile.completed = cu.completed;
    studentProfile.in_progress = cu.in_progress;
    saveProfileHere();
    for (const code of cu.plan_add || []) {
      const c = await loadCourse(code).catch(() => null);
      if (c && !plan.includes(code)) { plan = [...plan, code]; autoPick(c); }
    }
    if ((cu.plan_add || []).length) renderPlan();
    const changed = Object.values(cu.changed || {}).some(x => x.length) || (cu.plan_add || []).length;
    return `<div class="course-update" data-update="${id}"><b>${changed ? '✓ Updated your courses' : 'No changes needed'}</b>${mdLite(cu.summary)}
      <div class="cu-actions">${changed ? `<button type="button" data-undo-update="${id}">Undo</button>` : ''}<button type="button" data-open-profile>View My Courses</button></div></div>`;
  }
  document.addEventListener('click', event => {
    const b = event.target.closest('[data-undo-update]'); if (!b) return;
    const snap = undoStore[b.dataset.undoUpdate]; if (!snap) return;
    studentProfile.completed = snap.completed;
    studentProfile.in_progress = snap.in_progress;
    plan = snap.plan;
    saveProfileHere();
    renderPlan();
    delete undoStore[b.dataset.undoUpdate];
    const box = b.closest('.course-update');
    box.classList.add('undone');
    box.querySelector('b').textContent = '↺ Undone: your courses are back to how they were';
    b.remove();
    notify('Course update undone');
  });

  // When the server can't be reached we say so. (Adeline's scripted demo replies used fictional courses and a
  // fictional degree audit, so they are no longer shown to students.)
  const offlineReply = text => `<p class="advisor-caveat">⚠ The Husky Path server isn't responding. It may be waking up, which can take up to a minute. Your question wasn't answered, so please try again.</p>`
    + `<div class="followup"><button data-follow="${esc(text)}">Try again</button></div>`;

  send = function (text = $('messageInput').value.trim()) {
    if (!text) { $('messageInput').focus(); return; }
    addMessage(text, 'user');
    $('messageInput').value = ''; $('messageInput').style.height = 'auto';
    const loading = addMessage('<p class="answer-intro loading">Checking UW courses and requirements…</p>', 'assistant');
    askBackend(text).then(async r => {
      const update = r.course_update ? await applyCourseUpdate(r.course_update) : '';
      loading.remove();
      history.push({ role: 'user', text }, { role: 'assistant', text: r.title ? `${r.title}. ${r.intro}` : r.intro });
      addMessage(r.kind === 'course_update' ? update + followHTML('Ask next:', r.follow) : update + renderBackendReply(r), 'assistant');
    }).catch(err => {
      loading.remove();
      if (err.detail) { addMessage(`<p class="advisor-caveat">${esc(err.detail)}</p>`, 'assistant'); return; }
      addMessage(offlineReply(text), 'assistant');
    });
  };

  // The student chooses which constraint to change when the catalog can't satisfy "No Friday classes".
  document.addEventListener('click', event => {
    const b = event.target.closest('[data-constraint]'); if (!b) return;
    if (b.dataset.constraint === 'relax') {
      prefs = prefs.filter(p => !/friday/i.test(p));
      renderPrefs();
      send('Plan my quarter again. Friday classes are OK for required courses.');
    } else {
      send('Only suggest courses that have a section with no Friday classes.');
    }
  });

  /* ---------- course details ---------- */
  const prevOpenCourse = openCourse;
  openCourse = function (code) {
    const c = course(code);
    if (!c || !c.real) return prevOpenCourse(code);
    openModal(`<span class="eyebrow">COURSE DETAILS · UW CATALOG</span><h2 id="modalTitle">${esc(c.code)} · ${esc(c.title)}</h2>
      <p class="detail-text">${esc(c.description)}</p>
      <p class="detail-text"><b>${esc(c.creditsText)} credits</b> · Counts toward: ${esc(c.reqLabel)}</p>
      <p class="detail-text"><b>Prerequisites:</b> ${esc(c.prereq)}</p>
      <p class="detail-text"><b>Usually offered:</b> ${esc(quarters(c.offered) || 'not listed in the catalog')} (not a promise for a specific quarter)</p>
      ${c.sections.length ? `<table class="sections"><caption>${esc(SECTION_QUARTER || '')} sections</caption><thead><tr><th>Section</th><th>SLN</th><th>Time</th><th>Instructor</th></tr></thead><tbody>${c.sections.map(x => `<tr><th scope="row">${esc(x.section)}</th><td>${esc(x.sln)}</td><td>${esc(timeText(x))}</td><td>${esc(x.instructor)} ${rmpLink(x.instructor)}</td></tr>`).join('')}</tbody></table>
        <p class="sample-banner">${esc(SECTION_QUARTER || '')} sections from the UW Time Schedule, provided by our team. Confirm the SLN and seats in MyPlan before registering. Syllabi aren't part of this prototype.</p>`
        : `<p class="sample-banner">${hasSectionTimes() ? `No ${esc(SECTION_QUARTER)} section in our data for this course.` : esc(noTimesText()) + '.'} Check the UW Time Schedule or MyPlan. Syllabi aren't part of this prototype.</p>`}
      <p class="detail-text"><a href="${esc(c.url)}" target="_blank" rel="noopener noreferrer">Open in the UW course catalog ↗</a></p>
      ${plan.includes(c.code) ? '<p class="detail-text"><b>✓ Already planned</b> · in your draft</p>' : `<button class="primary" data-add="${esc(c.code)}">＋ Add course</button>`}`, true);
  };

  /* ---------- plan panel and weekly schedule ---------- */
  renderPlan = function () {
    $('emptyPlan').classList.toggle('hidden', plan.length > 0);
    $('planItems').innerHTML = plan.map(code => {
      const c = course(code); if (!c) return '';
      if (c.real) autoPick(c);
      const sections = c.real
        ? (c.lecture ? sectionLine('lec', c.lecture) + (c.sections.length > 1 ? `<button class="switch-section" data-findsec="${esc(c.code)}">Change section (${c.sections.length} options)</button>` : '')
          : `<div class="sect none">${hasSectionTimes() ? `No ${esc(SECTION_QUARTER)} section in our data · check the Time Schedule` : esc(noTimesText())}</div>`)
        : sectionLine('lec', c.lecture) + (c.quiz ? sectionLine('quiz', c.quiz) : '<div class="sect none">No quiz/discussion section (sample)</div>');
      return `<div class="plan-course"><div class="plan-item"><b>${esc(c.code)}</b><span>${esc(c.creditsText || c.credits)} cr</span><button data-details="${esc(c.code)}">View details</button><button data-remove="${esc(c.code)}" aria-label="Remove ${esc(c.code)}">×</button></div>${sections}</div>`;
    }).join('');
    const conflicts = planConflicts(plan), total = plan.reduce((n, code) => n + (course(code)?.credits || 0), 0);
    $('planSummary').innerHTML = plan.length ? `<div class="plan-total">Draft total <b>${total} credits</b></div>`
      + conflicts.map(c => `<div class="conflict" role="alert"><b>⚠ Time conflict</b>${esc(c)}.</div>`).join('') : '';
    refreshReplies();
    renderTimetable();
  };

  const prevTimetable = renderTimetable;
  renderTimetable = function () {
    prevTimetable();
    const realInPlan = plan.map(course).filter(c => c && c.real && !c.lecture);
    $('scheduleCourseList').querySelectorAll('.schedule-list-item').forEach(item => {
      const c = course(item.querySelector('[data-details]')?.dataset.details);
      if (!c || !c.real) return;
      const small = item.querySelector('small');
      if (small) small.textContent = c.lecture
        ? `${c.creditsText} credits · ${esc(SECTION_QUARTER)} section ${c.lecture.id} · ${c.lecture.time} · SLN ${c.lecture.sln}`
        : `${c.creditsText} credits · ${hasSectionTimes() ? `no ${SECTION_QUARTER} section in our data, check the Time Schedule` : noTimesText()}`;
      if (!c.lecture) item.querySelector('.rmp-strip')?.remove();
    });
    if (realInPlan.length && !hasSectionTimes()) $('scheduleAlerts').insertAdjacentHTML('beforeend',
      `<div class="calendar-note">Your target quarter is ${esc(studentProfile.quarter)}. ${esc(noTimesText())}, so courses aren't drawn on the calendar. Use this list for sequencing and check MyPlan for times.</div>`);
    else if (realInPlan.length) $('scheduleAlerts').insertAdjacentHTML('beforeend',
      `<div class="calendar-note">${realInPlan.map(c => esc(c.code)).join(', ')} ${realInPlan.length === 1 ? 'is a' : 'are'} course${realInPlan.length === 1 ? '' : 's'} with no ${esc(SECTION_QUARTER || '')} section in our data, so ${realInPlan.length === 1 ? 'it isn\'t' : 'they aren\'t'} drawn on the calendar.</div>`);
  };

  document.addEventListener('click', event => {
    const b = event.target.closest('[data-switch]'); if (!b) return;
    const c = course(b.dataset.switch); if (!c || !c.sections.length) return;
    const i = c.sections.findIndex(x => x.section === chosen[c.code]);
    setSection(c, c.sections[(i + 1) % c.sections.length].section);
    renderPlan();
    notify(`${c.code}: section ${c.lecture.id} · ${c.lecture.time}`);
  });

  /* ---------- Reset everything (with a confirmation pop-up) ---------- */
  function resetEverything() {
    try {   // everything Husky Path saved in this browser: profile, courses, preferences, verified professors
      for (const store of [localStorage, sessionStorage]) {
        Object.keys(store).filter(k => k.startsWith('huskyPath')).forEach(k => store.removeItem(k));
      }
    } catch { /* storage blocked: nothing was saved */ }
    location.reload();   // also clears the conversation, plan and chosen sections, which live only in memory
  }

  $('resetAll').addEventListener('click', () => {
    openModal(`<span class="eyebrow">RESET</span><h2 id="modalTitle">Start over?</h2>
      <p class="detail-text">This clears everything Husky Path has in this browser:</p>
      <ul class="reset-list"><li>Your conversation with the assistant</li><li>Your name, major, courses and goals</li>
        <li>Your preferences, draft plan and chosen sections</li></ul>
      <p class="detail-text"><b>This can't be undone.</b></p>
      <div class="reset-actions"><button type="button" class="secondary-action" id="resetCancel">Cancel</button>
        <button type="button" class="primary reset-confirm" id="resetConfirm">Reset everything</button></div>`);
    $('resetCancel').addEventListener('click', closeModal);
    $('resetConfirm').addEventListener('click', resetEverything);
    $('resetCancel').focus();   // safe default: Enter cancels
  });

  /* ---------- degree progress from the backend's requirement checks for the student's program ---------- */
  const ICON = { done: '✓', in_progress: '◐', partial: '◐', missing: '○', not_tracked: '…' };
  const STATUS = { done: 'Done', in_progress: 'In progress', partial: 'Partly done', missing: 'Still needed', not_tracked: 'Check DARS' };
  const itemRow = i => `<li class="req-${i.status}"><span class="req-icon">${ICON[i.status] || '○'}</span><b>${esc(i.label)}</b> <small>${STATUS[i.status] || ''}${i.detail ? ' · ' + esc(i.detail) : ''}</small></li>`;

  // "0 of 4 done · 1 in progress or partly done" so the summary matches the item statuses below it
  const countText = items => {
    const done = items.filter(i => i.status === 'done').length;
    const going = items.filter(i => i.status === 'in_progress' || i.status === 'partial').length;
    return `${done} of ${items.length} done` + (going ? ` · ${going} in progress or partly done` : '');
  };
  async function openDegreeReal() {
    openModal('<span class="eyebrow">DEGREE PROGRESS</span><h2 id="modalTitle">Checking requirements…</h2>', true);
    try {
      const res = await fetch(`${API}/check`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ profile: profilePayload(), plan }) });
      if (!res.ok) throw new Error();
      const d = await res.json(), p = d.placement;
      const groups = d.graduation.map(g => {
        return `<details ${g.items.some(i => i.status === 'missing' || i.status === 'partial') ? 'open' : ''}><summary><b>${esc(g.group)}</b><span>${countText(g.items)}</span></summary><ul class="req-list">${g.items.map(itemRow).join('')}</ul></details>`;
      }).join('');
      const who = window.HPProgram && HPProgram.current();
      $('modalBody').innerHTML = `<span class="eyebrow">DEGREE PROGRESS · ESTIMATE${who ? ' · ' + esc(who.status_label.toUpperCase()) : ''}</span><h2 id="modalTitle">${esc(d.program || '')}</h2>
        <p class="sample-banner">Calculated from the courses in your profile against UW ${d.major === 'cs' ? 'Computer Science requirements (current Allen School sheet)' : 'ECE requirements (Autumn 2025+ rules)'}. This is a planning estimate, not your DARS audit. Confirm with ${d.major === 'cs' ? 'Allen School advising' : 'an ECE adviser'}.</p>
        <details open><summary><b>${esc(p.label)}</b><span>${countText(p.items)} · ${esc(p.deadline)}</span></summary><ul class="req-list">${p.items.map(itemRow).join('')}</ul><p class="disclaimer">${esc(p.note)}</p></details>
        ${groups}`;
    } catch {
      $('modalBody').innerHTML = '<span class="eyebrow">DEGREE PROGRESS</span><h2 id="modalTitle">Server not responding</h2><p class="detail-text">The Husky Path server isn\'t responding. It may be waking up, which can take up to a minute.</p><button class="primary" id="retryDegree">Try again</button>';
      $('retryDegree').addEventListener('click', openDegreeReal);
    }
  }
  openDegree = openDegreeReal;
  ['openDegree', 'navDegree'].forEach(id => {   // replace the buttons so they lose the old listeners
    const old = $(id), fresh = old.cloneNode(true);
    old.replaceWith(fresh);
    fresh.addEventListener('click', openDegreeReal);
  });

  /* ---------- "Try a sample student": a fictional first-year in the chosen program, taking Winter quarter now ---------- */
  const SAMPLES = {
    cs: { name: 'Alex (sample)', quarter: 'Spring 2027', credits: 15,
      completed: 'MATH 124 3.7, CSE 122 3.8, ENGL 131 3.5, CHEM 142 3.3', in_progress: 'MATH 125, CSE 123',
      goals: 'Interested in machine learning and software engineering' },
    ece: { name: 'Sam (sample)', quarter: 'Spring 2027', credits: 15,
      completed: 'GEN ST 199, ENGR 101, MATH 124 3.6, CSE 122 3.8, CHEM 142 3.4', in_progress: 'MATH 125, PHYS 121',
      goals: 'Interested in embedded systems and robotics' }
  };
  $('trySample').addEventListener('click', () => {
    if (!studentProfile.program) { document.querySelector('[data-change-program]')?.click(); return; }
    const SAMPLE = { ...SAMPLES[studentProfile.program === 'cs' ? 'cs' : 'ece'],
      program: studentProfile.program, status: studentProfile.status, major: studentProfile.major };
    for (const [key, id] of Object.entries(profileField)) $(id).value = SAMPLE[key] ?? '';
    $('studentForm').requestSubmit();          // same path as Save profile: stores it and refreshes the page
    refreshPicker();
    showView('chat');
    notify('Sample student loaded: taking Winter quarter now (fictional). Use Reset to clear.');
  });

  /* ---------- Course picker: tap first-year courses instead of typing or importing ---------- */
  const PICK_GROUPS = [
    ['Math', ['MATH 124', 'MATH 125', 'MATH 126', 'MATH 207', 'MATH 208']],
    ['Physics & chemistry', ['PHYS 121', 'PHYS 122', 'PHYS 123', 'CHEM 142']],
    ['Programming', ['CSE 121', 'CSE 122', 'CSE 123', 'CSE 142', 'CSE 143']],
    ['Writing & first-year', ['ENGL 131', 'ENGR 101', 'GEN ST 199']]
  ];
  const codeKey = v => (v.match(/^(.*?\d{3}[A-Z]?)\b/i)?.[1] || v).toUpperCase().replace(/\s+/g, ' ').trim();
  const entries = id => $(id).value.split(/[,;\n]+/).map(x => x.trim()).filter(Boolean);
  const stateOf = code => entries('studentCompleted').some(v => codeKey(v) === code) ? 'done'
    : entries('studentInProgress').some(v => codeKey(v) === code) ? 'now' : 'off';
  const setList = (id, list) => { $(id).value = list.join(', '); };
  function setState(code, state) {
    const done = entries('studentCompleted'), now = entries('studentInProgress');
    const keep = done.find(v => codeKey(v) === code);             // keeps a grade typed earlier (MATH 124 3.6)
    setList('studentCompleted', [...done.filter(v => codeKey(v) !== code), ...(state === 'done' ? [keep || code] : [])]);
    setList('studentInProgress', [...now.filter(v => codeKey(v) !== code), ...(state === 'now' ? [code] : [])]);
  }
  const NEXT = { off: 'done', done: 'now', now: 'off' };
  const LABEL = { off: '', done: '✓ Done', now: '◐ Taking now' };
  const picker = document.createElement('div');
  picker.className = 'course-picker';
  picker.innerHTML = `<div class="course-search">
      <label for="courseSearch"><b>Search UW courses</b><span class="field-help">Type a course code or a topic, e.g. "CSE 311" or "data structures", then mark it done or taking now.</span></label>
      <input id="courseSearch" type="search" placeholder="Search by code, title or topic…" autocomplete="off" aria-controls="courseResults">
      <div id="courseResults" class="search-results" aria-live="polite"></div></div>
    <div class="picker-head"><b>Quick pick: first-year courses</b>
      <span class="field-help">Tap once = completed · twice = taking now · three times = remove. Add grades in the box below if you know them.</span></div>
    ${PICK_GROUPS.map(([name, codes]) => `<div class="picker-group"><small>${name}</small><div class="picker-chips">${codes.map(c =>
      `<button type="button" class="pick-chip" data-pick="${c}" aria-pressed="false">${c}<i></i></button>`).join('')}</div></div>`).join('')}`;
  $('studentCompleted').closest('label').before(picker);
  function refreshPicker() {
    picker.querySelectorAll('[data-pick]').forEach(b => {
      const st = stateOf(b.dataset.pick);
      b.dataset.state = st;
      b.setAttribute('aria-pressed', String(st !== 'off'));
      b.querySelector('i').textContent = LABEL[st];
      const title = COURSES[b.dataset.pick]?.title;
      b.title = `${title ? title + ' · ' : ''}${st === 'off' ? 'Not taken' : LABEL[st].slice(2)}`;
    });
  }
  const COURSES = {};
  fetch(`${API}/courses`).then(r => r.ok ? r.json() : []).then(list => {
    (Array.isArray(list) ? list : list.courses || []).forEach(c => { COURSES[c.code] = c; });
    refreshPicker();
  }).catch(() => {});
  picker.addEventListener('click', e => {
    const b = e.target.closest('[data-pick]');
    if (!b) return;
    setState(b.dataset.pick, NEXT[stateOf(b.dataset.pick)]);
    refreshPicker();
    $('profileSaved').textContent = 'Click Save profile to keep changes';
  });
  ['studentCompleted', 'studentInProgress'].forEach(id => $(id).addEventListener('input', () => { refreshPicker(); renderSearch(); }));

  /* search: the backend searches codes, titles and descriptions; codes come first, then titles, then topics */
  const searchBox = picker.querySelector('#courseSearch'), results = picker.querySelector('#courseResults');
  let searchSeq = 0, lastResults = [], lastQuery = '';
  const squash = s => s.toUpperCase().replace(/\s+/g, '');
  const looksLikeCode = q => /^[a-z&]{1,6}(\s?[a-z&]{1,3})?\s?\d{3}[a-z]?$/i.test(q.trim());
  const typedCode = q => q.trim().toUpperCase().replace(/^([A-Z& ]*?[A-Z&])\s*(\d{3}[A-Z]?)$/, '$1 $2').replace(/\s+/g, ' ');
  function rank(list, q) {
    const Q = squash(q), words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const score = c => squash(c.code) === Q ? 0 : squash(c.code).startsWith(Q) ? 1
      : words.every(w => c.title.toLowerCase().includes(w)) ? 2 : 3;
    return [...list].sort((a, b) => score(a) - score(b) || a.code.localeCompare(b.code, undefined, { numeric: true }));
  }
  function searchRow(code, title, sub) {
    const st = stateOf(code);
    const btn = (state, label) => `<button type="button" class="search-set" data-search-set="${esc(code)}|${state}" aria-pressed="${st === state}">${label}</button>`;
    return `<div class="search-row" data-state="${st}"><div class="search-info"><b>${esc(code)}</b> <span>${esc(title)}</span>${sub ? `<small>${esc(sub)}</small>` : ''}</div>
      <div class="search-actions">${btn('done', '✓ Done')}${btn('now', '◐ Taking now')}</div></div>`;
  }
  function renderSearch() {
    const q = searchBox.value.trim();
    if (!q) { results.innerHTML = ''; return; }
    const rows = lastResults.slice(0, 8).map(c => searchRow(c.code, c.title, `${c.credits} credits${c.label ? ' · ' + c.label : ''}`));
    const code = looksLikeCode(q) ? typedCode(q) : null;
    if (code && !lastResults.some(c => squash(c.code) === squash(code)))
      rows.unshift(searchRow(code, 'Not in our course data', 'You can still add it to your courses (e.g. a gen-ed). Requirement checks may not count it.'));
    results.innerHTML = rows.length ? rows.join('') + (lastResults.length > 8 ? `<p class="search-more">${lastResults.length - 8} more · type more of the name to narrow it down</p>` : '')
      : `<p class="search-empty">No UW courses in our data match "${esc(q)}". Try a course code like CSE 311.</p>`;
  }
  let searchTimer;
  searchBox.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(async () => {
      const q = searchBox.value.trim(), seq = ++searchSeq;
      if (!q) { lastResults = []; renderSearch(); return; }
      let list;
      try { list = (await fetch(`${API}/courses?search=${encodeURIComponent(q)}&${programQuery()}`).then(r => r.json())).courses || []; }
      catch { list = Object.values(COURSES).filter(c => (c.code + ' ' + c.title).toLowerCase().includes(q.toLowerCase())).map(c => ({ ...c, label: '' })); }
      const byCode = squash(q).length >= 3 ? Object.values(COURSES).filter(c => squash(c.code).startsWith(squash(q))) : [];
      for (const c of byCode) if (!list.some(x => x.code === c.code)) list.push({ ...c, label: '' });   // "cse311" (no space) still finds CSE 311
      if (seq !== searchSeq) return;   // a newer search finished first
      lastQuery = q; lastResults = rank(list, q);
      renderSearch();
    }, 180);
  });
  searchBox.addEventListener('keydown', e => { if (e.key === 'Enter') e.preventDefault(); });   // don't submit the form
  results.addEventListener('click', e => {
    const b = e.target.closest('[data-search-set]'); if (!b) return;
    const [code, state] = b.dataset.searchSet.split('|');
    setState(code, stateOf(code) === state ? 'off' : state);
    refreshPicker(); renderSearch();
    $('profileSaved').textContent = 'Click Save profile to keep changes';
  });
  $('confirmTranscript').addEventListener('click', refreshPicker);   // after a transcript import fills the boxes
  const syncBeforePicker = syncProfile;
  syncProfile = function () { syncBeforePicker(); refreshPicker(); };
  // After Save profile: replace the import's "click Save profile" reminder and redraw the plan for the new quarter.
  $('studentForm').addEventListener('submit', () => {
    if (/Save profile/.test($('importStatus').textContent)) $('importStatus').textContent = '✓ Imported courses are saved to your profile.';
    renderPlan();
  });

  // Shared with planner.js (alternatives and what-if planning).
  window.HPX = { API, programQuery, chosen, setSection, autoPick, upsert, hasSectionTimes, timeText, profilePayload,
    noFriday, get SECTION_QUARTER() { return SECTION_QUARTER; }, noTimesText, esc, refreshReplies, history };

  syncProfile(); renderPrefs(); renderPlan();
})();
