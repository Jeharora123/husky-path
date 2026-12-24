# Front end: what changed from Adeline's version

This folder is Adeline's Husky Path front end
([Adelinezou/uw-schedule-chatbot-ai-collective-project](https://github.com/Adelinezou/uw-schedule-chatbot-ai-collective-project), commit `9ad8d7b`).
The first commit that added this folder is her code unchanged, so `git diff` against it shows every change.

## Later updates merged from Adeline's repo

- **2026-11-28:** Jennifer Yijing Wang's Nov 23 changes (commits `246db49`, `91a77ed`): new opening screen
  (`intro.js`, `intro.css`), cherry-grove background (`grove.js`), hide/show sidebar buttons with Ctrl+B and
  Ctrl+Shift+B (`sidebar.js`), and layout fixes (`layout.css`). Merged into `index.html` by hand. One difference:
  the disclaimer under the message box is **kept**, because the site is public.

## Files

| File | Change |
| --- | --- |
| `chat.js`, `data.js`, `enhancements.js`, `chat.css`, `enhancements.css` | **Unchanged** |
| `backend.js` | **New.** Connects the page to the backend (see below) |
| `backend.css` | **New.** Styles for the new parts (prerequisite line, source line, degree progress list) |
| `grove.js`, `intro.js`, `intro.css`, `layout.css`, `sidebar.js` | Jennifer's Nov 23 additions, unchanged |
| `index.html` | Loads the two new files; text changed from the Computer Science sample to ECE; new "Courses in progress" field on the profile form |

## What `backend.js` does

- **Chat:** sends the question, profile, preferences, draft plan and recent conversation to `POST /chat`,
  and shows the AI's answer as course cards with prerequisites, warnings and a catalog link.
  If the backend can't be reached, it shows Adeline's scripted reply instead, with a note saying so.
- **Course details:** real UW courses show the catalog description, credits, prerequisites, usual quarters,
  a catalog link, and a Winter 2027 sections table (SLN, time, instructor, Rate My Professors link).
- **Plan and weekly schedule:** real courses use Winter 2027 sections (team data from the Time Schedule).
  Adding a course picks a section that doesn't overlap the rest of the plan; "Switch section" tries another.
  Her calendar, time-conflict warnings and Rate My Professors links work with the real times and instructors.
  Courses with no Winter section in the data say so and aren't drawn on the calendar.
- **Degree progress:** calculated by `POST /check` from the student's courses against UW ECE requirements,
  replacing the fictional Computer Science audit (still available if the backend is down).
- **Blank profile:** every visitor starts with no name or courses ("Add your profile") and is prompted to import a
  transcript or type their courses. Answers before that are marked as general advice. Browsers that saved the old
  fictional "Jordan Lee" sample are cleared once. Name and major are optional; only courses matter.
- **Reset button** (top bar): a confirmation pop-up, then clears the conversation, profile, preferences, plan
  and chosen sections from this browser and reloads the page. Cancel or Escape keeps everything.

## Known gaps

- `taste.css` was referenced by `index.html` but never uploaded; the reference was removed on 2026-11-28.
- Transcript import still needs internet for PDFs (it loads a PDF reader from a CDN); pasted text works offline.

## Nov 29 fixes from the testing report
- Course cards: "Prerequisites likely met, but needs a grade check" when a minimum grade can't be verified (no more green "met" next to a grade warning).
- Credits are added up by code: "Suggested: X credits (not in your plan until you click Add to plan) · You're taking Y credits now". In-progress repeats (e.g. MATH 125 also held as AP credit) and GEN ST 199 / ENGL 131 now count.
- AI wording safety net: sentences with a credit total the code didn't compute, or claiming MATH 208 replaces MATH 207, are removed; "I've added" becomes "I suggest adding".
- Target quarter other than Winter 2027: no section times are quoted, drawn or used; the reply, cards, plan and calendar say so.
- No Friday classes: when every section of a suggested course meets on Friday, the reply asks which constraint to change (two buttons).
- Degree progress summaries count "in progress or partly done" items.
- Transcript import message updates after Save profile.
- Scope note (ECE only; Winter 2027 section times) on the welcome message and the My Courses page.

## Alternatives and what-if planning (planner.js, planner.css)
- Plan panel and schedule: exact overlaps ("MATH 126 section B conflicts with PHYS 121 section A on Mon, Wed and Fri from 10:30–11:20 AM"), a one-click "Switch to section A" when one fixes it, and "No matching section found…" naming the limiting constraint when none does. Same for the No Friday preference.
- Undo for the most recent draft change (add, remove, section switch, alternative, applied scenario).
- "See alternatives" on course cards and plan items: other sections (equivalent section), courses that meet the same requirement by the UW ECE "or" rules (requirement alternative), future options with unmet prerequisites, and a sequencing suggestion. Replace / Add as well / Try in a what-if plan. Backend: POST /alternatives.
- "What if?" panel: current draft vs a temporary scenario; add/remove/switch sections, scenario-only No Friday and credit limit, change summary with requirement groups advanced or no longer advanced (POST /compare), Apply with confirmation + Undo, Start over, notice when the draft changed. Never modifies the draft until applied; nothing is registered.

## Clearer planning actions (feedback round, Nov 29)
- Three buttons by the plan and on My Schedule: **Fix a conflict** (with a count), **Find another section**, **Preview a what-if**.
- Before → after line everywhere a change is offered, e.g. "Current: 10 credits, 1 conflict → After switching MATH 126: 10 credits, no conflicts".
- Course cards: recommendation, status chips and ONE main action first (＋ Add course (section A) / Switch to section B / ✓ Already planned); prerequisites, instructors and catalog info behind "More details".
- The "Suggested: …" line updates with the draft ("2 already planned · 1 not added yet").
- "What if…" questions in the chat become a preview card (changes, before → after, ECE requirement effects) with Apply to draft… / Edit in What-if / Discard. Previews never touch the draft; Apply re-runs the change on the current draft after confirmation, with Undo.
- The AI now receives the real draft with its chosen sections, and earlier previews are marked "not applied" in the history, so hypothetical sections don't leak into later answers. When the draft has a conflict, the reply offers Switch buttons for the fix.

## Program picker (Dec 24)
- **New `program.js`, `program.css`.** On first open, students choose their program before anything else: Computer Science (direct admit, or planning to apply) or Electrical & Computer Engineering (in the major, or Engineering Undeclared aiming for ECE). "My major isn't listed" explains that other majors aren't supported yet instead of quietly using another major's rules. Nothing defaults to ECE any more.
- The choice is shown as a chip under the chat heading, in the right sidebar and on My Courses (the free-text Major box is gone), each with **Change program**. Changing it keeps courses and preferences but clears the conversation and roadmap, which were built for the old program.
- Requests send `program` (`cs`/`ece`) and `status` (`direct`/`premajor`/`admitted`/`undeclared`) to the backend, so it no longer guesses the major from free text.
- Starter questions, top bar, welcome text, degree progress title and the sample student follow the program (CS sample: "Alex"; ECE sample: "Sam").
- `backend.js`: when the server can't be reached, the app now says so with a **Try again** button. Adeline's scripted demo replies and the fictional degree audit (from `chat.js` and `data.js`) are no longer shown, because they described fictional courses as if they were real. `chat.js` and `data.js` themselves are unchanged.
- `index.html`: loads the new files; ECE-only wording replaced (top bar, welcome, note under the message box, My Courses scope note, sidebar).

## Update courses from the chat, and course search (Dec 24)
- **Chat updates My Courses.** Telling the assistant "I finished MATH 124 with a 3.7 and I'm taking CSE 123 now", "I dropped PHYS 121" or "add CSE 311 to my plan" updates the profile (or draft plan) directly. The reply shows exactly what changed, with **Undo** and **View My Courses**. If the message also asks something ("…what should I take next?"), the answer uses the updated courses. Questions and hypotheticals ("can I take CSE 311?", "what if I took MATH 126?") never change anything. Parsing is done by rules in the backend (`backend/profile_edits.py`, tested), not by the AI.
- **Search on My Courses** (`backend.js`, `backend.css`): a search box above the quick-pick chips finds UW courses by code ("cse311" works too), title or topic ("data structures", "machine learning"). Each result can be marked ✓ Done or ◐ Taking now, like the chips. A course that isn't in our data (e.g. HIST 111) can still be added.
- Requirement labels in search results and course details follow the student's program (e.g. CSE 446 shows "CSE core course" for CS students; CSE 373/416 say they're for non-majors and don't count toward the CS major). `planner.js` passes the program too.

