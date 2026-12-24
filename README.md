# Husky Path backend (demo prototype)

The backend for **Husky Path**, a student-built AI assistant that helps UW students plan courses for
**Electrical and Computer Engineering (ECE)**. It answers from a fixed set of UW course data instead of
searching the web, so it doesn't pick up last year's or wrong information.

> **Prototype for demo day (Dec 3).** Course data was collected from the public UW catalog on 2026-11-16.
> It is not connected to MyPlan, DARS or registration. Students should confirm everything with an adviser.

## How it works

1. The front end sends the student's question and profile (completed courses, credits wanted, goals).
2. **Code** (not AI) checks prerequisites, ECE placement progress and credit totals (`checks.py`).
3. **Claude** (Anthropic's Claude API) writes the answer using only our course list and those check results (`ai.py`).
4. The backend removes any course the AI names that isn't in our data, then sends back course cards.
5. If the AI isn't connected or fails, a rule-based answer is returned instead, so the demo keeps working.

## Run it (Mac)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then open .env and paste your Claude API key
uvicorn app:app --reload
```

Then open **http://127.0.0.1:8000** for the full Husky Path app (Adeline's front end connected to this backend),
or **http://127.0.0.1:8000/docs** to try each endpoint directly.

On Windows with Smart App Control, run tools through Python: `python -m pip ...`, `python -m pytest -q`,
`python -m uvicorn app:app --reload`.

**Getting a Claude API key:** go to https://platform.claude.com, sign in, add a little credit under **Billing**, then
**Settings → API keys → Create key**, and paste it after `ANTHROPIC_API_KEY=` in `backend/.env`. Never commit `.env`.
The default model, `claude-haiku-5-5`, is the fastest and cheapest; the rules and catalog are sent with prompt caching,
so repeat questions cost less.

**Check it's connected:** open http://127.0.0.1:8000/health. `"ai_connected": true` means the key was found.
If chat answers say *"The AI isn't connected right now"*, the response's `ai_error` field says why
(for example a wrong key). Run `python tools/test_claude.py` to test your key (add model names to compare, e.g.
`python tools/test_claude.py claude-haiku-5-5 claude-sonnet-5-5`).

**Quarter and section times:** Husky Path plans for **Spring 2027** (`PLANNING_QUARTER` in `.env`). Section times show
only when `data/sections_spring2027.json` exists. UW hadn't published the Spring 2027 Time Schedule as of 2026-12-17, so
until then answers give sequencing advice and say section times aren't available. When it's out: copy
`data/source/team_ece_spring2027.TEMPLATE.json` to `team_ece_spring2027.json`, fill in real sections from the Time
Schedule, and run `python tools/build_sections.py`.

**Run the tests:** `pytest -q` inside `backend/`. They use a fake AI, so no key is needed.

**The front end** lives in `frontend/` and is served at http://127.0.0.1:8000/ automatically. See
`frontend/CHANGES.md` for what changed from Adeline's version. If the backend is off, the page still opens
from `frontend/index.html` and falls back to her scripted demo replies.

## Put it online (Render)

The repo includes `render.yaml`, so Render can set everything up from GitHub.

1. Go to **https://render.com**, click **Get Started**, and sign up with **GitHub**.
2. Click **New** → **Blueprint**, connect GitHub if asked, and pick this repository.
3. When it asks for **ANTHROPIC_API_KEY**, paste your Claude API key. Leave the other values as they are.
4. Click **Deploy Blueprint** (Render may call it **Apply**). The first build takes a few minutes.
5. Open the link Render shows (like `https://husky-path.onrender.com`) and check `/health` says `"ai_connected": true`.

After that, every `git push` to `main` updates the site automatically.

- **Free plan:** the site sleeps after 15 minutes with no visitors; the next visit takes about a minute to wake it.
  Before a demo, open the link a few minutes early.
- **Always on:** in Render, open the service → **Settings** → **Instance Type** → **Starter** (paid).
- **Fair use:** each visitor can ask `CHAT_LIMIT` questions (default 20) per 10 minutes, so one person
  can't use up the Claude API credit. Change it in Render under **Environment**.
- **The key** lives only in Render's settings, never in GitHub.

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/health` | Is it running, how many courses, is the AI key set |
| GET | `/courses?search=` | Search courses by code, title or description |
| GET | `/courses/{code}` | One course (`ee215`, `E E 215` and `EE 215` all work) |
| POST | `/check` | Placement progress, graduation progress, courses you're ready for, and a draft-quarter check |
| POST | `/chat` | Ask a question; returns `title`, `intro`, `cards`, `follow`, `source` (`ai` or `fallback`) |

Example `/chat` request:

```json
{
  "message": "What should I take next quarter?",
  "profile": {
    "program": "ece",
    "status": "undeclared",
    "major": "Engineering Undeclared, aiming for ECE",
    "completed": "MATH 124 3.5, CHEM 142, ENGR 101",
    "in_progress": "MATH 125, CSE 121, ENGL 131",
    "credits": 15,
    "goals": "robotics"
  },
  "preferences": ["No Friday classes"],
  "plan": [],
  "history": []
}
```

Each card has `code`, `title`, `credits`, `reason` (from the AI), `reqLabel`, `description`,
`prereq_text`, `url`, `offered`, `fits` and `warns` (from our checks).

## Files

| File | Purpose |
| --- | --- |
| `frontend/` | Adeline's Husky Path front end, connected to the backend by `frontend/backend.js` |
| `backend/app.py` | The API (also serves `frontend/`) |
| `backend/checks.py` | Prerequisite, placement, requirement and credit checks (no AI) |
| `backend/ai.py` | The only file that talks to the Claude API; swap providers here |
| `backend/data/ece_courses.json` | 118 courses: all E E courses plus required MATH, PHYS, CHEM, CSE, STAT, IND E, BIOL, ENGR |
| `backend/data/ece_requirements.json` | ECE placement and graduation requirements (Autumn 2025+ rules) |
| `backend/data/ece_sample_plan.json` | Official sample four-year plan for Engineering Undeclared students |
| `backend/data/sections_<quarter>.json` | Sections for one quarter (SLN, days, times, instructor), built by `tools/build_sections.py`. Only the `PLANNING_QUARTER` file is used; `sections_winter2027.json` is kept for the tests |
| `render.yaml`, `.python-version` | Settings Render uses to put the site online |
| `backend/tools/build_data.py` | Rebuilds the three data files; edit course facts here |
| `backend/test_checks.py` | Tests |
| `DATA_GAPS.md` | What the sources didn't say, and what to verify |

## Sources

- [ECE degree requirements and sample four-year plan (College of Engineering)](https://www.engr.washington.edu/current/academics/4-year-plans/ece-degree-requirements)
- [BSECE degree requirements (UW ECE)](https://www.ece.uw.edu/academics/bachelor-of-science/bsece/degree-requirements/)
- [UW course catalog](https://www.washington.edu/students/crscat/): E E, MATH, AMATH, PHYS, CHEM, CSE, STAT, IND E, BIOL, ENGR

## My Roadmap (multi-year plans)

`backend/roadmap.py` builds several complete plans from the student's courses until graduation (Balanced, Major courses first, Lighter quarters + summers, Graduate early). Every plan is built and checked by code: prerequisites come first, courses sit in quarters they are usually offered, E E courses wait for ECE placement, and every ECE requirement is covered, including gen-eds (A&H, SSc, DIV, W, natural sciences to 45 credits), advanced electives, capstone and free electives up to 180 credits. Claude only compares the plans and recommends one (`ai.explain_roadmaps`); without a key, a rule-based comparison is shown.

On the **My Roadmap** page students pick a plan, then drag courses between quarters, move or remove them, and add courses. Each edit is re-checked by `POST /roadmap/check`.

Endpoints: `POST /roadmap` (build + compare) and `POST /roadmap/check` (check an edited plan). Tests: `backend/test_roadmap.py`.

## Computer Science (Allen School)

Husky Path also supports the **B.S. in Computer Science**. Students pick their program when they first open the app (Computer Science: direct admit or planning to apply; ECE: in the major or Engineering Undeclared), and can change it anytime. The chat, degree progress and My Roadmap then follow that program's rules. The app sends `program` and `status` to the backend; older clients that only send free-text `major` still work.

- **Courses:** all 90 undergraduate CSE courses (plus STAT 391 and BIOL 180) from the UW catalog, read 2026-12-24, in `backend/cse_data.py`. Prerequisites are parsed from the catalog text and tested.
- **Quarters offered:** from the Allen School's preliminary 2026-27 teaching schedule when the catalog doesn't list them.
- **Requirements:** `backend/data/cs_requirements.json`, from the current CS requirement sheet (REV. 9/2023): MATH 124-126 + MATH 208, one approved science, CSE 123/143, CSE 311/312/331/332/351, four 400-level core + two more core + one core or capstone, 33 CSE core/elective credits, and College of Arts & Sciences gen-eds (A&H 20, SSc 20, NSc 20, +15 any area, 10 W, 5 DIV, foreign language).
- **Pre-majors:** CSE majors courses are only planned after the Allen School application courses are done; admission is not guaranteed.
- Tests: `backend/test_cs.py`.

## Updating courses from the chat

Students can tell the assistant what they've taken instead of editing My Courses: "I finished MATH 124 with a 3.7 and I'm taking CSE 123 now", "I dropped PHYS 121", "add CSE 311 to my plan". `backend/profile_edits.py` reads these with rules (not the AI), `/chat` applies them before answering and returns `course_update` (the new course lists and what changed), and the app saves them with an Undo button. Questions and hypotheticals never change the profile. Tests: `backend/test_profile_edits.py`.

`GET /courses?search=…&program=cs&status=direct` and `GET /courses/{code}?program=…&status=…` label requirements for the student's program (without `program`, ECE labels as before).

