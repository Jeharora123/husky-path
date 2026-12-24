/* Husky Path: program picker. Students choose their program before anything else, and the whole app
   (backend requests, starter questions, labels, sample student) follows that choice. Nothing defaults to ECE.
   Loaded after backend.js. */
(() => {
  const PROGRAMS = {
    'cs:direct': {
      program: 'cs', status: 'direct', name: 'Computer Science', status_label: 'Direct admit',
      major: 'Computer Science (direct admit)', school: 'Paul G. Allen School',
      prompts: ['What should I take next quarter?', 'When can I take CSE 311?', 'What do I still need for my CS degree?']
    },
    'cs:premajor': {
      program: 'cs', status: 'premajor', name: 'Computer Science', status_label: 'Planning to apply',
      major: 'Computer Science (planning to apply)', school: 'Paul G. Allen School',
      prompts: ['What should I take next quarter?', 'What do I need for the Allen School application?', 'Can I take CSE 123 next quarter?']
    },
    'ece:admitted': {
      program: 'ece', status: 'admitted', name: 'Electrical & Computer Engineering', status_label: 'In the ECE major',
      major: 'Electrical & Computer Engineering (in the major)', school: 'Department of ECE',
      prompts: ['What should I take next quarter?', 'What do I still need for my ECE degree?', 'Can I take E E 233 next quarter?']
    },
    'ece:undeclared': {
      program: 'ece', status: 'undeclared', name: 'Electrical & Computer Engineering', status_label: 'Engineering Undeclared, aiming for ECE',
      major: 'Engineering Undeclared, aiming for ECE', school: 'Department of ECE',
      prompts: ['What should I take next quarter?', 'What do I still need for ECE placement?', 'Can I take E E 215 next quarter?']
    }
  };
  const ROADMAP_STORE = 'huskyPathRoadmap.v1';
  const esc = window.HPX.esc;
  const current = () => PROGRAMS[`${studentProfile.program}:${studentProfile.status}`] || null;
  window.HPProgram = { current, PROGRAMS };

  // The profile form keeps the choice in hidden fields, so "Save profile" and the sample student keep it too.
  profileField.program = 'studentProgram';
  profileField.status = 'studentStatus';

  /* ---------- the picker ---------- */
  const gate = document.createElement('div');
  gate.className = 'program-gate hidden';
  gate.setAttribute('role', 'dialog');
  gate.setAttribute('aria-modal', 'true');
  gate.setAttribute('aria-labelledby', 'gateTitle');
  const option = (key, label, hint) => `<button type="button" class="gate-option" data-program="${key}"><b>${label}</b><small>${hint}</small><span aria-hidden="true">→</span></button>`;
  gate.innerHTML = `<div class="gate-card">
      <button type="button" class="close gate-close hidden" aria-label="Keep my current program">×</button>
      <div class="gate-logo"><span>H</span><b>Husky Path</b></div>
      <span class="eyebrow" id="gateEyebrow">WELCOME</span>
      <h1 id="gateTitle">Which program are you planning for?</h1>
      <p class="gate-lead">Husky Path checks prerequisites, requirements and your 4-year roadmap against this program. You can change it anytime.</p>
      <div class="gate-programs">
        <section class="gate-program"><div class="gate-program-head"><span class="gate-icon" aria-hidden="true">⌘</span><div><h2>Computer Science</h2><small>Paul G. Allen School</small></div></div>
          ${option('cs:direct', 'I\'m a direct admit', 'Admitted to CS from high school')}
          ${option('cs:premajor', 'I\'m planning to apply', 'Taking the courses for the Allen School application')}</section>
        <section class="gate-program"><div class="gate-program-head"><span class="gate-icon" aria-hidden="true">⚡</span><div><h2>Electrical &amp; Computer Engineering</h2><small>Department of ECE</small></div></div>
          ${option('ece:admitted', 'I\'m in the ECE major', 'Already placed or admitted into ECE')}
          ${option('ece:undeclared', 'Engineering Undeclared', 'Working toward ECE placement')}</section>
      </div>
      <button type="button" class="gate-other" aria-expanded="false" aria-controls="gateOtherNote">My major isn't listed</button>
      <p class="gate-other-note hidden" id="gateOtherNote">Husky Path covers these two programs right now. More UW majors are coming. We don't guess requirements for other majors, because a wrong plan is worse than none. For now, use MyPlan and DARS, and talk to your adviser.</p>
      <p class="gate-change-note hidden">Changing your program clears your conversation and roadmap, which were built for the old program. Your courses and preferences stay.</p>
    </div>`;
  document.body.appendChild(gate);

  let lastFocus = null;
  function openGate(isChange) {
    lastFocus = document.activeElement;
    gate.querySelector('.gate-close').classList.toggle('hidden', !isChange);
    gate.querySelector('.gate-change-note').classList.toggle('hidden', !isChange);
    gate.querySelector('#gateEyebrow').textContent = isChange ? 'CHANGE PROGRAM' : 'WELCOME TO HUSKY PATH';
    gate.querySelectorAll('[data-program]').forEach(b => {
      const on = b.dataset.program === `${studentProfile.program}:${studentProfile.status}`;
      b.classList.toggle('current', on);
      b.setAttribute('aria-current', on ? 'true' : 'false');
    });
    gate.classList.remove('hidden');
    document.body.classList.add('gate-open');
    (gate.querySelector('.gate-option.current') || gate.querySelector('.gate-option')).focus();
  }
  function closeGate() {
    gate.classList.add('hidden');
    document.body.classList.remove('gate-open');
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  function choose(key) {
    const p = PROGRAMS[key]; if (!p) return;
    const before = `${studentProfile.program || ''}:${studentProfile.status || ''}`;
    const changed = Boolean(studentProfile.program) && before !== key;
    Object.assign(studentProfile, { program: p.program, status: p.status, major: p.major });
    try { localStorage.setItem(PROFILE_KEY, JSON.stringify(studentProfile)); } catch { /* storage blocked */ }
    if (changed) {   // answers and plans for the old program would now be wrong
      try { localStorage.removeItem(ROADMAP_STORE); } catch { /* ignore */ }
      location.reload();
      return;
    }
    closeGate();
    syncProfile();
    notify(`Planning for ${p.name} · ${p.status_label}`);
  }
  gate.addEventListener('click', e => {
    const b = e.target.closest('[data-program]');
    if (b) return choose(b.dataset.program);
    if (e.target.closest('.gate-close')) return closeGate();
    const other = e.target.closest('.gate-other');
    if (other) {
      const note = gate.querySelector('.gate-other-note');
      note.classList.toggle('hidden');
      other.setAttribute('aria-expanded', String(!note.classList.contains('hidden')));
    }
  });
  gate.addEventListener('keydown', e => {
    if (e.key === 'Escape' && current()) closeGate();
    if (e.key === 'Tab') {   // keep keyboard focus inside the picker
      const f = [...gate.querySelectorAll('button:not(.hidden)')].filter(b => b.offsetParent !== null);
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  document.addEventListener('click', e => { if (e.target.closest('[data-change-program]')) openGate(true); });

  /* ---------- the rest of the app follows the program ---------- */
  const chip = document.createElement('button');
  chip.type = 'button';
  chip.className = 'program-chip';
  chip.setAttribute('data-change-program', '');
  document.querySelector('.chat-head > div').appendChild(chip);

  const prevSync = syncProfile;
  syncProfile = function () {
    prevSync();
    const p = current();
    const short = p ? (p.program === 'cs' ? 'Computer Science' : 'ECE') : 'Choose a program';
    chip.innerHTML = p ? `<span aria-hidden="true">◆</span> ${esc(p.name)} · ${esc(p.status_label)} <i>Change</i>` : 'Choose your program';
    chip.title = 'Change program';
    $('topbarQuarter').textContent = `${studentProfile.quarter} · ${short}`;
    $('contextMajor').textContent = p ? `${p.name}` : 'No program chosen';
    const sub = document.querySelector('#contextMajor + small');
    if (sub) sub.textContent = p ? `${p.status_label} · ${p.school}` : 'Choose a program to see requirements';
    const label = $('programLabel');
    if (label) label.innerHTML = p ? `<b>${esc(p.name)}</b> <small>${esc(p.status_label)} · ${esc(p.school)}</small>` : '<b>No program chosen</b>';
    const lead = document.querySelector('.welcome .bubble > p:not(.scope-note)');
    if (lead) lead.textContent = p
      ? `Ask about prerequisites, requirements, and what to take next. Answers use UW catalog data and the ${p.program === 'cs' ? 'Allen School Computer Science' : 'UW ECE'} requirements.`
      : 'Ask about prerequisites, requirements, and what to take next.';
    const starters = document.querySelector('.welcome .starter-prompts');
    if (starters && p) starters.innerHTML = p.prompts.map(q => `<button class="prompt">${esc(q)}</button>`).join('');
  };

  syncProfile();
  if (!current()) openGate(false);
})();
