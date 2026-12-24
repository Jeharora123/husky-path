"""Husky Path backend: the AI course-planning assistant for UW ECE (demo prototype).

Run:  uvicorn app:app --reload        (from the backend/ folder)
Docs: http://127.0.0.1:8000/docs
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from collections import defaultdict, deque

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

load_dotenv(Path(__file__).parent / ".env")

import ai  # noqa: E402  (load .env before reading keys)
import checks  # noqa: E402
import profile_edits  # noqa: E402
import roadmap  # noqa: E402

app = FastAPI(title="Husky Path backend", version="0.1.0",
              description="Demo prototype. Course data from the UW catalog; always confirm in MyPlan and with an adviser.")

# The front end may be opened straight from a file (origin "null") or another port, so allow all origins.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ---------------------------------------------------------------- request shapes

class Profile(BaseModel):
    name: str | None = None
    major: str | None = None
    program: str | None = Field(default=None, description="'cs' or 'ece', from the app's program picker")
    status: str | None = Field(default=None, description="'direct' or 'premajor' (CS); 'admitted' or 'undeclared' (ECE)")
    quarter: str | None = None
    credits: int | float | str | None = 15
    completed: Any = Field(default="", description="'CSE 121, MATH 124 3.5' or a list of codes / {code, grade}")
    in_progress: Any = ""
    goals: str | None = None
    english_comp_done: bool | None = None


class ChatRequest(BaseModel):
    message: str
    profile: Profile = Profile()
    preferences: list[str] = []
    plan: list[str] = Field(default=[], description="Course codes in the student's draft for the target quarter")
    history: list[dict] = Field(default=[], description="Earlier turns: [{role: 'user'|'assistant', text: '...'}]")
    plan_sections: dict[str, str] = Field(default={}, description="Section letter chosen for each draft course, e.g. {'MATH 126': 'A'}")


class CheckRequest(BaseModel):
    profile: Profile = Profile()
    plan: list[str] = []


# ---------------------------------------------------------------- per-visitor limit
# When the site is public, anyone with the link uses our Claude API credit. Keep each visitor to a fair share.

CHAT_LIMIT = int(os.getenv("CHAT_LIMIT", "20") or 20)      # questions per visitor...
CHAT_WINDOW = int(os.getenv("CHAT_WINDOW", "600") or 600)  # ...per this many seconds
_recent: dict[str, deque] = defaultdict(deque)


def visitor_id(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")   # set by Render's proxy
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")


def check_limit(request: Request) -> None:
    if CHAT_LIMIT <= 0:
        return
    now, q = time.monotonic(), _recent[visitor_id(request)]
    while q and now - q[0] > CHAT_WINDOW:
        q.popleft()
    if len(q) >= CHAT_LIMIT:
        wait = int(CHAT_WINDOW - (now - q[0])) + 1
        raise HTTPException(429, f"You've asked {CHAT_LIMIT} questions in the last {CHAT_WINDOW // 60} minutes. "
                                 f"Please wait about {max(1, wait // 60)} minute(s) and try again.")
    q.append(now)


# ---------------------------------------------------------------- helpers

QUARTERS = {"A": "Autumn", "W": "Winter", "Sp": "Spring", "S": "Summer"}


def quarters_text(code: str | None) -> str:
    return ", ".join(QUARTERS[q] for q in re.findall(r"Sp|A|W|S", code or ""))


def course_card(code: str, reason: str, student: checks.Student, avoid_friday: bool = False) -> dict:
    c = checks.COURSES[code]
    st = checks.prereq_status(code, student)
    fits, warns = [], []
    label = checks.requirement_label(code, student)
    if label.startswith("For non-majors"):
        warns.append("This course is for non-majors, so it doesn't count toward the CS major.")
    elif not label.startswith("Not a listed"):
        fits.append(f"Counts toward: {label}")
    if code in student.completed:
        warns.append("You've already completed this course.")
    elif code in student.in_progress:
        warns.append("You're taking this now.")
    elif st["status"] == "met" and st["grade_check"]:
        warns.append("Prerequisites likely met, but needs a grade check: " + checks.grade_check_text(st["grade_check"]))
    elif st["status"] == "met":
        fits.append("Prerequisites met (based on what you entered)")
    elif st["status"] == "no_prereqs":
        fits.append("No prerequisites listed")
    else:
        warns.append("Prerequisites not met yet: " + "; ".join(st["missing"]))
    sec_fits, sec_warns = checks.section_notes(code, student, avoid_friday)
    fits += sec_fits
    warns += sec_warns
    note = checks.timing_note(code, student)
    if note:
        warns.insert(0, note)
    warns += st["notes"]
    if not checks.target_has_sections(student):
        q = student.target_quarter
        warns.append(checks.no_sections_text(q or checks.PLANNING_QUARTER) + ". "
                     + (f"Usually offered: {quarters_text(c['offered'])}; " if c.get("offered") else "")
                     + "confirm in MyPlan.")
    elif not checks.sections_for(code):
        warns.append(f"Usually offered: {quarters_text(c['offered'])} (not confirmed for a specific quarter)" if c.get("offered")
                     else "Quarters offered not listed in the catalog; check MyPlan")
    credits = c["credits"] if c["credits"] == c["credits_max"] else f"{c['credits']}-{c['credits_max']}"
    return {"code": code, "title": c["title"], "credits": credits, "reason": reason, "reqLabel": label,
            "description": c["description"], "prereq_text": c["prereq_text"], "url": c["url"],
            "offered": c.get("offered"), "fits": fits, "warns": warns,
            "sections": [{**s, "text": checks.section_text(s)} for s in checks.sections_for(code)]}


_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_CREDIT_NUM = re.compile(r"\b(\d{1,2})(?:\.\d)?\s*-?\s*credits?\b", re.I)
_SMALL_NUM = re.compile(r"(?<![\d:.])(\d{1,2})(?:\.0)?(?![\d:])")   # not course numbers or clock times
_TOTAL_WORDS = re.compile(r"\b(total|add(?:s|ing)? up|bring|brings|come to|comes to|plan|quarter|schedule|load|balanced|taking|currently|enrolled|registered)\b", re.I)
_SUBSTITUTE = re.compile(r"\b(instead of|in place of|replace|replaces|substitut\w*|swap|rather than)\b", re.I)


def _clean_intro(intro: str, allowed_credits: set[int]) -> str:
    """Safety net for AI wording: drop sentences that state a credit total the code didn't compute,
    or that claim MATH 207 and MATH 208 can replace each other; never say a course was 'added'."""
    lines = []
    for line in intro.strip().splitlines():   # line by line, so Markdown bullets and paragraphs survive
        kept = []
        for sent in _SENTENCE.split(line.strip()):
            # In a sentence about credits and a plan/total, every small number must be one the code computed.
            nums = {int(n) for n in _SMALL_NUM.findall(sent)} if _CREDIT_NUM.search(sent) else set()
            if nums and _TOTAL_WORDS.search(sent) and not nums <= allowed_credits:
                continue
            if re.search(r"\b207\b", sent) and re.search(r"\b208\b", sent) and _SUBSTITUTE.search(sent):
                continue
            kept.append(sent)
        joined = " ".join(kept)
        if joined.strip() not in ("", "-", "*") or not line.strip():
            lines.append(joined)
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    out = re.sub(r"\b(?:I've|I have|I)\s+(?:also\s+)?added\b", "I suggest adding", out)
    out = re.sub(r"\b(?:has|have)\s+been\s+added\b", "is suggested", out)
    out = re.sub(r"\badded (?:it |them )?to your (?:draft|plan|schedule)\b", "suggested for your plan", out)
    return out


MATH_RULE = ("ECE needs both MATH 207 (or AMATH 351) and MATH 208 (or AMATH 352); "
             "neither one replaces the other.")


def shape_reply(raw: dict, student: checks.Student, source: str, avoid_friday: bool = False) -> dict:
    """Validate the AI's answer: keep only real course codes from our data, attach checked facts."""
    cards, dropped = [], []
    for item in (raw.get("courses") or [])[:6]:
        if not isinstance(item, dict):
            continue
        code = checks.normalize_code(item.get("code", ""))
        if code in checks.COURSES and all(cd["code"] != code for cd in cards):
            cards.append(course_card(code, str(item.get("reason", ""))[:400], student, avoid_friday))
        elif item.get("code"):
            dropped.append(str(item.get("code")))
    intro = str(raw.get("intro", ""))[:1200]
    new_total = sum(checks.credits_of(cd["code"]) for cd in cards
                    if cd["code"] not in student.completed and cd["code"] not in student.in_progress)
    allowed = {new_total, checks.current_load(student)["total_credits"]} | {checks.credits_of(cd["code"]) for cd in cards}
    cleaned = _clean_intro(intro, allowed)
    if (student.major == "ece" and re.search(r"\b207\b", intro) and re.search(r"\b208\b", intro)
            and cleaned != intro and MATH_RULE not in cleaned):
        cleaned = (cleaned + " " + MATH_RULE).strip()
    intro = cleaned or "Here are courses to consider."
    if dropped:
        intro += f" (Removed {', '.join(dropped)}: not in our verified course data.)"
    follow = [str(f)[:120] for f in (raw.get("follow") or []) if f][:3]
    title = raw.get("title")
    title = "Here's what I found." if title is None else str(title)[:200]   # "" = a casual reply with no heading
    if not checks.target_has_sections(student) and student.target_quarter and checks.SECTIONS_QUARTER:
        title = title.replace(checks.SECTIONS_QUARTER, student.target_quarter)
    general = bool(raw.get("general_knowledge")) and source == "ai"
    return {"title": title, "intro": intro, "cards": cards,
            "follow": follow, "source": source, "general": general,
            "disclaimer": f"Demo prototype. Confirm requirements in DARS/MyPlan and with {checks.reqs(student)['adviser']}."}


# ---------------------------------------------------------------- endpoints

@app.get("/health")
def health():
    return {"ok": True, "courses": len(checks.COURSES),
            "ai_connected": bool(os.getenv("ANTHROPIC_API_KEY", "").strip()),
            "model": os.getenv("CLAUDE_MODEL", ai.DEFAULT_MODEL),
            "planning_quarter": checks.PLANNING_QUARTER, "sections_quarter": checks.SECTIONS_QUARTER}


def _label_student(program: str, status: str):
    """Requirement labels follow the student's program ('cs'/'ece' and status); none given = ECE, as before."""
    return checks.student_from_profile({"program": program, "status": status}) if program else None


@app.get("/courses")
def list_courses(search: str = "", program: str = "", status: str = ""):
    q = search.lower().strip()
    who = _label_student(program, status)
    out = [{"code": c["code"], "title": c["title"], "credits": c["credits"], "label": checks.requirement_label(c["code"], who)}
           for c in checks.COURSES.values()
           if not q or q in c["code"].lower() or q in c["title"].lower() or q in c["description"].lower()]
    return {"count": len(out), "courses": out}


@app.get("/courses/{code}")
def get_course(code: str, program: str = "", status: str = ""):
    norm = checks.normalize_code(code)
    if norm not in checks.COURSES:
        raise HTTPException(404, f"{code} is not in our UW course data.")
    return {**checks.COURSES[norm], "requirement": checks.requirement_label(norm, _label_student(program, status)),
            "sections": [{**s, "text": checks.section_text(s)} for s in checks.sections_for(norm)]}


@app.post("/check")
def check(req: CheckRequest):
    s = checks.student_from_profile(req.profile.model_dump())
    r = checks.reqs(s)
    return {"program": r["program"], "program_short": r["short"], "major": s.major, "in_major": s.in_major,
            "placement": checks.placement_progress(s),
            "graduation": checks.graduation_progress(s),
            "eligible_next": checks.eligible_next(s),
            "plan": checks.check_plan(s, req.plan) if req.plan else None}


class AlternativesRequest(BaseModel):
    profile: Profile = Profile()
    code: str
    plan: list[str] = []


class CompareRequest(BaseModel):
    profile: Profile = Profile()
    draft: list[str] = []
    scenario: list[str] = []


@app.post("/alternatives")
def alternatives(req: AlternativesRequest):
    """Courses that meet the same ECE requirement as `code` (by the requirement rules only)."""
    code = checks.normalize_code(req.code)
    if not code or code not in checks.COURSES:
        raise HTTPException(404, f"{req.code} is not in our UW course data.")
    s = checks.student_from_profile(req.profile.model_dump())
    plan = [c for c in (checks.normalize_code(p) for p in req.plan) if c]
    return checks.requirement_alternatives(code, s, plan)


@app.post("/compare")
def compare(req: CompareRequest):
    """What-if planning: compare the current draft with a scenario. Never changes anything."""
    s = checks.student_from_profile(req.profile.model_dump())
    return checks.compare_plans(s, req.draft, req.scenario)


@app.post("/chat")
def chat(req: ChatRequest, request: Request):
    if not req.message.strip():
        raise HTTPException(400, "Please type a question.")
    check_limit(request)
    if len(req.message) > 2000:
        raise HTTPException(400, "Please keep questions under 2,000 characters.")
    profile = req.profile.model_dump()
    plan = [c for c in (checks.normalize_code(p) for p in req.plan) if c]
    # "I finished MATH 124 with a 3.7, add CSE 311 to my plan": update the student's courses first, so the
    # answer (if they also asked something) uses the new profile. The app applies the same update on its side.
    course_update = None
    edits = profile_edits.extract(req.message)
    if profile_edits.has_edits(edits):
        profile, changed = profile_edits.apply(profile, edits)
        plan_added = [c for c in edits["plan_add"] if c in checks.COURSES and c not in plan]
        plan_unknown = [c for c in edits["plan_add"] if c not in checks.COURSES]
        plan += plan_added
        summary = profile_edits.summary_text(changed, plan_added, plan_unknown)
        if not summary:
            summary = "- Those courses were already in your profile and plan, so nothing changed."
        course_update = {"completed": profile["completed"], "in_progress": profile["in_progress"],
                         "changed": changed, "plan_add": plan_added, "plan_unknown": plan_unknown, "summary": summary}
        if not edits["has_question"]:
            s = checks.student_from_profile(profile)
            return {"kind": "course_update", "course_update": course_update, "title": "Updated your courses",
                    "intro": summary, "cards": [], "source": "rules", "seconds": 0,
                    "current_credits": checks.current_load(s)["total_credits"],
                    "follow": ["What should I take next quarter?", "What do I still need to graduate?"]}
    s = checks.student_from_profile(profile)
    plan_codes = set(plan)
    no_friday = checks.wants_no_friday(req.preferences, req.message)
    fixed, draft_fix = {}, {}
    if checks.target_has_sections(s):
        for raw_code, letter in (req.plan_sections or {}).items():
            code = checks.normalize_code(raw_code)
            sec = next((x for x in checks.sections_for(code) if x["section"] == str(letter).upper()), None) if code else None
            if sec and code in plan_codes:
                fixed[code] = sec
        # If the draft's own sections clash (or break No Friday), find section switches that fix it.
        clash = any(checks._overlap(a, b) for i, a in enumerate(fixed.values()) for b in list(fixed.values())[i + 1:])
        friday = no_friday and any("F" in x["days"] for x in fixed.values())
        if clash or friday:
            repick = checks.pick_sections(list(fixed), no_friday)
            if not repick["conflict"]:
                draft_fix = {c: x for c, x in repick["assignment"].items() if fixed.get(c, {}).get("section") != x["section"]}
    # after a course update, "courses you asked about" come from the question part only, not the courses just added
    ask_text = (course_update and edits["question"]) or req.message
    context = ai.build_context(ask_text, profile, s, req.preferences, plan, req.plan_sections)
    if course_update:
        context["courses_just_updated"] = {
            "note": "Husky Path already saved these changes to the student's courses before this answer; the student "
                    "and check results above already include them. Don't say you can't edit their courses.",
            **course_update["changed"], "added_to_draft_plan": course_update["plan_add"]}
    if draft_fix:
        context["draft_section_fix"] = {c: checks.section_text(x) for c, x in draft_fix.items()}
    started = time.monotonic()
    try:
        raw = ai.call_model(ai.build_prompt(req.message, context, req.history, s.major))
        source = "ai"
    except ai.AIUnavailable as e:
        # after a course update, the rule-based reply answers only the question part ("what should I take next?")
        raw = ai.fallback_reply(ask_text, context, str(e))
        source = "fallback"
    reply = shape_reply(raw, s, source, checks.wants_no_friday(req.preferences, req.message))
    reply["seconds"] = round(time.monotonic() - started, 1)
    if raw.get("ai_error"):
        reply["ai_error"] = raw["ai_error"]  # for debugging; the front end doesn't need to show it
    reply["placement"] = {"done": context["placement_status"]["done_count"], "total": context["placement_status"]["total"]}
    new_cards = [cd for cd in reply["cards"] if cd["code"] not in s.completed and cd["code"] not in s.in_progress]
    total = sum(checks.credits_of(cd["code"]) for cd in new_cards)
    reply["total_credits"] = total            # suggested courses only (not yet in the student's plan)
    reply["current_credits"] = checks.current_load(s)["total_credits"]
    reply["target_quarter"] = s.target_quarter or checks.PLANNING_QUARTER
    if checks.target_has_sections(s):
        fixed = {**fixed, **draft_fix}
        picked = checks.pick_sections([cd["code"] for cd in new_cards if cd["code"] not in plan_codes], no_friday, fixed)
        reply["sections_plan"] = {"quarter": checks.SECTIONS_QUARTER,
                                  "suggested": {c: checks.section_text(x) for c, x in picked["assignment"].items()},
                                  "letters": {c: x["section"] for c, x in picked["assignment"].items()},
                                  "time_conflict": picked["conflict"], "friday_free": picked["friday_ok"],
                                  "no_section_data": picked["no_sections"]}
        stuck = checks.friday_only([cd["code"] for cd in new_cards])
        if no_friday and stuck:
            reply["constraint_notice"] = {
                "text": (f"Every {checks.SECTIONS_QUARTER} section of {', '.join(stuck)} meets on Friday, "
                         "so this suggestion can't keep Fridays free. Which would you rather change?"),
                "options": ["Friday classes are OK for required courses",
                            "Only suggest courses with no Friday classes"]}
    elif not new_cards:
        reply["sections_plan"] = None   # a casual reply or a plain answer: no quarter notice needed
    else:
        reply["sections_plan"] = None
        q = s.target_quarter or checks.PLANNING_QUARTER
        reply["quarter_notice"] = (checks.no_sections_text(q) + f". For {q}, this is sequencing advice only; "
                                   "check MyPlan or the Time Schedule for sections.")
    if new_cards and total > s.target_credits + 2:
        reply["workload_warning"] = (f"These courses add up to {total} credits, more than your ~{s.target_credits}-credit "
                                     "target. Pick the ones that matter most for placement.")
    if course_update:
        reply["course_update"] = course_update
    return reply


# ---------------------------------------------------------------- roadmaps

class RoadmapOptions(BaseModel):
    start: str | None = Field(default=None, description="First quarter to plan, e.g. 'Spring 2027' (default: planning quarter)")
    grad: str | None = Field(default=None, description="Target graduation quarter, e.g. 'Spring 2030'")
    summers: bool = False
    gen_ed_done: dict[str, float] = Field(default={}, description="Credits already done: {'A&H': 5, 'SSc': 0, 'DIV': 5, 'W': 0, 'NSc': 0}")
    language_done: bool = Field(default=True, description="CS (Arts & Sciences): foreign language requirement already met")
    extra_credits: int | float = Field(default=0, description="AP/transfer/other credits not in the course list")


class RoadmapRequest(BaseModel):
    profile: Profile = Profile()
    options: RoadmapOptions = RoadmapOptions()
    explain: bool = True


class RoadmapCheckRequest(BaseModel):
    profile: Profile = Profile()
    options: RoadmapOptions = RoadmapOptions()
    quarters: list[dict] = Field(default=[], description="[{name: 'Spring 2027', items: [{id, code, title, credits, kind}]}]")


def _roadmap_inputs(profile: Profile, options: RoadmapOptions):
    s = checks.student_from_profile(profile.model_dump())
    raw = options.model_dump()
    raw["start"] = raw.get("start") or s.target_quarter or checks.PLANNING_QUARTER
    try:
        return s, roadmap.options_from(raw)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/roadmap")
def build_roadmap(req: RoadmapRequest, request: Request):
    """Several complete multi-year plans (built and checked by code); Claude compares them for the student."""
    s, o = _roadmap_inputs(req.profile, req.options)
    if roadmap.q_index(o.grad) < roadmap.q_index(o.start):
        raise HTTPException(400, "The graduation quarter must come after the start quarter.")
    result = roadmap.build_roadmaps(s, o)
    result["program"] = checks.reqs(s)["program"]
    result["major"] = s.major
    started = time.monotonic()
    result["advice_source"] = "rules"
    result["advice"] = ai.roadmap_fallback(result)
    if req.explain:
        try:
            check_limit(request)
        except HTTPException:
            req.explain = False   # over the AI limit: show the rule-based comparison instead
    if req.explain:
        try:
            result["advice"] = ai.explain_roadmaps(result, req.profile.model_dump())
            result["advice_source"] = "ai"
        except ai.AIUnavailable as e:
            result["ai_error"] = str(e)
    result["seconds"] = round(time.monotonic() - started, 1)
    return result


@app.post("/roadmap/check")
def check_roadmap(req: RoadmapCheckRequest):
    """Re-check a roadmap the student edited: order, quarters offered, loads and missing requirements."""
    s, o = _roadmap_inputs(req.profile, req.options)
    try:
        for q in req.quarters:
            roadmap.q_index(q.get("name", ""))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    quarters = sorted([q for q in req.quarters if q.get("items")], key=lambda q: roadmap.q_index(q["name"]))
    return roadmap.check_roadmap(s, o, quarters)


# Serve the Husky Path front end at http://127.0.0.1:8000/ (the repo's frontend/ folder by default;
# set FRONTEND_DIR in .env to use a different folder). Registered last so the API routes above win.
_frontend = os.getenv("FRONTEND_DIR", "").strip() or str(Path(__file__).resolve().parent.parent / "frontend")
if Path(_frontend).is_dir():
    app.mount("/", StaticFiles(directory=_frontend, html=True), name="frontend")
