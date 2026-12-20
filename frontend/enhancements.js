/* Optional client-only transcript review and professor lookup. No server uploads. */
(() => {
  const $ = id => document.getElementById(id);
  const safe = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const RMP_SCHOOL = 'https://www.ratemyprofessors.com/search/professors/1530';
  const facultyKey = 'huskyPath.verifiedFaculty.v1';
  let faculty = {};
  try { faculty = JSON.parse(localStorage.getItem(facultyKey) || '{}') || {}; } catch {}
  const isFictional = name => !name || /fictional|sample|TBA|unknown|staff/i.test(name);
  const getFaculty = c => {
    const override = faculty[c.code];
    if (override && override.trim()) return override.trim();
    const original = c.lecture?.instructor || '';
    return isFictional(original) ? '' : original;
  };
  const rmpLink = name => `${RMP_SCHOOL}?q=${encodeURIComponent(name)}`;
  const courseRmp = c => {
    const name = getFaculty(c);
    if (!name) return `<div class="rmp-strip"><span class="rmp-star">☆</span><div><strong>Professor not confirmed</strong><small>UW instructor assignment needed before matching Rate My Professors.</small></div><span class="rmp-muted">RMP —</span></div>`;
    return `<div class="rmp-strip"><span class="rmp-star">★</span><div><strong>${safe(name)}</strong><small>Search UW Seattle profiles · rating not verified</small></div><a href="${safe(rmpLink(name))}" target="_blank" rel="noopener noreferrer">View on RMP ↗</a></div>`;
  };
  // Attach directly beneath the recommended course description/tags on every newly generated card.
  const originalCard = cardHTML;
  cardHTML = function(card) {
    const html = originalCard(card), c = course(card.code);
    return html.replace('<div class="rec-actions">', `${courseRmp(c)}<div class="rec-actions">`);
  };
  const originalCourse = openCourse;
  openCourse = function(code) {
    originalCourse(code);
    const c = course(code);
    const body = $('modalBody');
    const panel = document.createElement('section');
    panel.className = 'professor-detail';
    panel.innerHTML = `<h3>Professor & Rate My Professors</h3>${courseRmp(c)}<form class="professor-form" id="professorForm"><label for="facultyName">Instructor for this section (from official UW schedule)</label><div><input id="facultyName" maxlength="100" value="${safe(getFaculty(c))}" placeholder="Enter verified instructor name" autocomplete="off"/><button type="submit" class="primary">Update</button></div><p>Updates are stored only in your browser. RMP is an external search, not an independently verified rating or professor-course match.</p></form>`;
    body.appendChild(panel);
    panel.querySelector('form').addEventListener('submit', e => {
      e.preventDefault();
      const name = $('facultyName').value.trim();
      if (name) faculty[code] = name; else delete faculty[code];
      try { localStorage.setItem(facultyKey, JSON.stringify(faculty)); } catch {}
      const updated = courseRmp(c);
      panel.querySelector('.rmp-strip').outerHTML = updated;
      // Existing cards can be updated in place, without restarting the chat.
      document.querySelectorAll('.recommendation').forEach(el => {
        if (el.querySelector(`[data-details="${CSS.escape(code)}"]`)) {
          const old = el.querySelector('.rmp-strip');
          if (old) old.outerHTML = updated;
        }
      });
      notify('Professor reference updated locally');
    });
  };
  // Also place RMP information next to the relevant course in the draft timetable list.
  const originalTimetable = renderTimetable;
  renderTimetable = function() {
    originalTimetable();
    $('scheduleCourseList').querySelectorAll('.schedule-list-item').forEach(item => {
      const code = item.querySelector('[data-details]')?.dataset.details;
      const c = code && course(code);
      if (c) item.insertAdjacentHTML('beforeend', courseRmp(c));
    });
  };
  // Transcript parsing: use locally extracted text only and require explicit review.
  // Reads the UW unofficial transcript layout: AP / extension / transfer credit blocks,
  // graded UW quarters, and the WORK IN PROGRESS block (this quarter's classes).
  let pending = [];
  const NOT_PASSED = new Set(['W','HW','NC','NS','I','N','X','RD','Z']);
  const parseTranscript = text => {
    const rows = [];
    // Department names can contain spaces (E E, IND E, GEN ST, CHEM E, B BIO), so allow 1-3 words.
    const codeRe = /^\s*([A-Z&]{1,6}(?: [A-Z&]{1,6}){0,2})\s*(\d{3}[A-Z]?)(?!\d)(.*)$/;
    let section = 'uw';
    for (const raw of text.split(/\r?\n/)) {
      const line = raw.toUpperCase().replace(/\s+/g, ' ').trim();
      if (!line) continue;
      if (/WORK IN PROGRESS/.test(line)) { section = 'ip'; continue; }
      if (section !== 'ip') {
        if (/ADVANCE[D]? PLACEMENT|\bAP CREDIT|INTERNATIONAL BACCALAUREATE|EXTENSION\/|EXTENSION CREDIT/.test(line) && !/^TOTAL/.test(line)) { section = 'ap'; continue; }
        if (/TRANSFER CREDIT|TRANSFERRED FROM|COLLEGE IN THE HIGH SCHOOL|RUNNING START/.test(line) && !/^TOTAL/.test(line)) { section = 'transfer'; continue; }
        if (/^(AUTUMN|WINTER|SPRING|SUMMER) \d{4}\b/.test(line)) { section = 'uw'; continue; }
      }
      if (/^(TOTAL|QTR|UW |CUM|CREDITS|NUMBER OF|HIGH SCHOOL)/.test(line)) continue;
      const m = line.match(codeRe);
      if (!m) continue;
      const dept = m[1], rest = m[3];
      if (/^(AUTUMN|WINTER|SPRING|SUMMER|TOTAL|PAGE|QTR)$/.test(dept)) continue;
      const code = `${dept} ${m[2]}`;
      // After the title come credits (e.g. 5.0) and, for graded UW courses, a grade (3.8 or CR/W...).
      const nums = [...rest.matchAll(/(?:^|\s)(\d{1,2}\.\d)(?=\s|$)/g)];
      const credit = nums.length ? Number(nums[0][1]) : null;
      let grade = '';
      if (nums.length > 1 && Number(nums[1][1]) <= 4) grade = nums[1][1];
      else if (nums.length) {
        const after = rest.slice(nums[0].index + nums[0][0].length).trim().split(' ')[0] || '';
        if (/^(CR|NC|S|NS|W|HW|I|N|X|RD|Z|P|HP|[0-4]\.\d)$/.test(after)) grade = after;
      }
      const status = section === 'ip' ? 'in_progress' : 'completed';
      const source = section === 'ip' ? 'This quarter' : section === 'ap' ? 'AP / test credit' : section === 'transfer' ? 'Transfer credit' : 'UW';
      const failed = NOT_PASSED.has(grade);
      if (rows.some(r => r.code === code && r.status === status)) continue;
      rows.push({code, credit, grade, status, source, include: !failed, note: failed ? `Not passed (${grade})` : ''});
    }
    // A course both earned (e.g. AP) and being taken now is a repeat; flag it so the student can decide.
    for (const r of rows) {
      if (r.status === 'in_progress' && rows.some(o => o.code === r.code && o.status === 'completed' && o.include))
        r.note = 'Also listed as earned credit — UW counts it once';
    }
    return rows;
  };
  function review(text) {
    pending = parseTranscript(text);
    const done = pending.filter(r => r.status === 'completed').length, now = pending.length - done;
    $('importStatus').textContent = pending.length ? `Found ${done} earned and ${now} in-progress course(s). Review before importing.` : 'No courses detected. Try pasted text with one course per line (e.g. CSE 122 4.0 3.7).';
    $('importReview').classList.toggle('hidden', !pending.length);
    $('detectedSummary').textContent = `${pending.length} possible matches`;
    $('detectedRows').innerHTML = pending.map((r,i) => `<tr><td><input aria-label="Include ${safe(r.code)}" type="checkbox" data-include="${i}" ${r.include ? 'checked' : ''}></td><td><input aria-label="Course code" value="${safe(r.code)}" data-code="${i}"></td><td><input aria-label="Credits" type="number" step="0.5" min="0" max="30" value="${r.credit ?? ''}" data-credit="${i}" placeholder="Check"></td><td><select aria-label="Status" data-status="${i}"><option value="completed" ${r.status==='completed'?'selected':''}>Completed</option><option value="in_progress" ${r.status==='in_progress'?'selected':''}>In progress</option></select> <input aria-label="Grade" data-grade="${i}" value="${safe(r.grade)}" placeholder="Grade" size="4" style="width:4.5em"><div class="field-help">${safe(r.source)}${r.note ? ' · ' + safe(r.note) : ''}</div></td></tr>`).join('');
  }
  $('parsePasted').addEventListener('click', () => review($('transcriptPaste').value));
  $('transcriptFile').addEventListener('change', async e => {
    const file = e.target.files[0];
    if (!file) return;
    if (file.size > 10*1024*1024) { $('importStatus').textContent = 'File exceeds the 10 MB limit.'; return; }
    try {
      let text = '';
      if (/\.txt$/i.test(file.name) || file.type === 'text/plain') text = await file.text();
      else if (/\.pdf$/i.test(file.name) || file.type === 'application/pdf') {
        if (!window.pdfjsLib) throw new Error('PDF reader unavailable. Check your connection or paste text.');
        const pdf = await pdfjsLib.getDocument({data: new Uint8Array(await file.arrayBuffer())}).promise;
        for (let p=1;p<=pdf.numPages;p++) {
          const page = await pdf.getPage(p), content = await page.getTextContent();
          // PDF text chunks may be reordered; extraction must be reviewed.
          let previousY = null;
          for (const item of content.items) {
            const y = item.transform?.[5];
            if (previousY !== null && y !== undefined && Math.abs(y - previousY) > 2) text += '\n';
            text += item.str + ' ';
            if (y !== undefined) previousY = y;
          }
          text += '\n';
        }
      } else throw new Error('Use a .pdf or .txt file.');
      review(text);
      if (!pending.length && /\.pdf$/i.test(file.name)) $('importStatus').textContent += ' Scanned PDFs or multi-column layouts may not parse; try pasting selectable text.';
    } catch(err) { $('importStatus').textContent = err.message; }
    finally { e.target.value = ''; }
  });
  $('cancelTranscript').addEventListener('click', () => { pending=[]; $('importReview').classList.add('hidden'); $('importStatus').textContent='Import cancelled.'; });
  $('confirmTranscript').addEventListener('click', () => {
    const q = (attr, i) => $('detectedRows').querySelector(`[data-${attr}="${i}"]`);
    const keyOf = v => (v.match(/^(.*?\d{3}[A-Z]?)\b/i)?.[1] || v).toUpperCase().replace(/\s+/g,' ').trim();
    const listOf = id => $(id).value.split(/[,;\n]+/).map(s => s.trim()).filter(Boolean);
    const completed = new Map(listOf('studentCompleted').map(v => [keyOf(v), v]));
    const inProgress = new Map(listOf('studentInProgress').map(v => [keyOf(v), v]));
    let nDone = 0, nNow = 0, creditTotal = 0;
    for (let i=0;i<pending.length;i++) {
      if (!q('include', i).checked) continue;
      const code = q('code', i).value.trim().toUpperCase().replace(/\s+/g,' ');
      if (!/^[A-Z&]{1,6}(?: [A-Z&]{1,6}){0,2} \d{3}[A-Z]?$/.test(code)) continue;
      const cr = Number(q('credit', i).value), grade = q('grade', i).value.trim();
      if (q('status', i).value === 'in_progress') { inProgress.set(code, code); nNow++; }
      else {
        // Only numeric grades are stored (e.g. "E E 215 3.8"); CR/S/AP credit is stored as the code alone.
        completed.set(code, /^[0-4](\.\d)?$/.test(grade) ? `${code} ${grade}` : code); nDone++;
        if (cr > 0 && cr <= 30) creditTotal += cr;
      }
    }
    $('studentCompleted').value = [...completed.values()].join(', ');
    $('studentInProgress').value = [...inProgress.values()].join(', ');
    $('importStatus').textContent = `Added ${nDone} completed and ${nNow} in-progress course(s) (${creditTotal} earned credits, unverified). Click Save profile to confirm. Repeats and degree applicability are not checked.`;
    $('importReview').classList.add('hidden'); pending=[];
  });
  renderTimetable();
})();
