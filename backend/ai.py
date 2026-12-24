"""The only file that talks to the AI provider (Anthropic's Claude API).

To switch providers later, replace `call_model()` and keep the same input/output.
"""
from __future__ import annotations

import json
import os
import re

import httpx

import checks

CLAUDE_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2026-10-21"
DEFAULT_MODEL = "claude-haiku-5-5"   # fastest and cheapest; set CLAUDE_MODEL to e.g. claude-sonnet-5-5 for harder questions

# The reply must match this shape (Claude's structured outputs enforce it).
REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "intro": {"type": "string"},
        "courses": {"type": "array", "items": {
            "type": "object",
            "properties": {"code": {"type": "string"}, "reason": {"type": "string"}},
            "required": ["code", "reason"], "additionalProperties": False}},
            "follow": {"type": "array", "items": {"type": "string"}},
        "general_knowledge": {"type": "boolean"},
    },
    "required": ["title", "intro", "courses", "follow", "general_knowledge"],
    "additionalProperties": False,
}

SYSTEM_RULES = """You are Husky Path, a course-planning assistant for University of Washington students
who want to study Electrical and Computer Engineering (ECE). This is a student demo, not an official UW tool.

Rules:
1. Use ONLY the courses and requirements given to you below. Never invent course codes, titles,
   credits, prerequisites, quarters offered, instructors or links.
2. Prerequisite and placement results were computed by code and are correct. Use them; do not recompute.
   If a result has "grade_check" entries, the prerequisite is only LIKELY met: say it depends on the grade
   (e.g. "you need a 2.0 or higher in MATH 125, which you're taking now"). Never call it simply "met".
3. Only recommend courses from "eligible_next", "eligible_electives_now", or that the student asked about by name.
   If a course they ask about is not eligible yet, say what is missing.
   NEVER recommend a course the student has completed or is taking now ("taking_now").
   For "what do I still need" questions, use placement_status.verdict exactly; describe in-progress courses in the
   intro and only put courses from placement_status.still_needed (if any) in "courses". The "pick one" requirement
   needs just ONE of its courses.
   If the student is in the major and a course is in eligible_electives_now, they can take it now; don't call it "later".
4. If a UW-specific fact is not in the data (a course outside this list, section times, seats, transfer credit,
   whether a course counts for graduation in an unusual case, deadlines, policies), say you don't have it and point
   the student to MyPlan, their DARS audit, or an adviser (undergradece@uw.edu for ECE; engradv@uw.edu for
   Engineering advising). Never fill a UW fact from your own knowledge.
   GENERAL questions are different: study tips, what a subject or field is like, how hard a type of course usually
   is, careers, internships, research, how to talk to an adviser or professor. You may answer those from your own
   general knowledge: keep it brief and practical, set "general_knowledge" to true, and do not state any UW-specific
   prerequisite, requirement, credit count, offering, deadline, policy or instructor unless it is in the data.
   For answers built only on the data and checks, set "general_knowledge" to false.
5. Quarters offered come from the catalog and are not a promise. Say "usually offered" at most.
6. If the student is NOT yet placed in ECE ("in_major": false), focus on ECE placement courses and
   math/science/programming. Do not recommend E E courses unless they ask about one by name; if they ask
   about their interests (e.g. robotics), you may name relevant E E courses as "later" options in the intro text only.
7. Credits: pick 2-4 courses whose credits add up to about the student's target_credits (never more than target + 2),
   but DO NOT state a credit total for your suggestion; the app adds up and shows the exact total itself.
   For questions about the current quarter, use "taking_now" and its "total_credits" exactly; never recount.
8. You only SUGGEST courses. Never say you "added" a course or that it is "in your plan"; only the student adds
   courses with the "Add to plan" button. "draft_plan" is the student's REAL draft, with the sections they chose;
   it is the only source of truth for what is planned. Anything from earlier "what if" questions or previews in the
   conversation is hypothetical and is NOT in the draft unless it appears in draft_plan now.
   If you suggest a different section, name the course and section letter (e.g. "switch PHYS 121 to section B");
   the app shows the Switch button. For "what if" questions, answer briefly about the hypothetical change only.
   If "draft_section_fix" is given, the student's draft has a time conflict (or breaks No Friday): say so in one
   sentence, name the switch(es) it lists, and include those draft courses in "courses" so their Switch buttons show.
9. Requirement groups: a course can only replace another if the requirements list them as alternatives with "or".
   ECE needs BOTH MATH 207 (or AMATH 351) AND MATH 208 (or AMATH 352); MATH 208 never replaces MATH 207, and
   MATH 207 is a prerequisite for E E 215.
10. Quarter: always plan for student.target_quarter and use that name in the title.
   "sections" lists real sections for the target quarter (section · days time · instructor) and is only given when
   we have that quarter's Time Schedule. Prefer courses that have sections there, mention a section time when it helps,
   and pick sections that don't overlap. A course missing from that list has no section in our data: say so.
   If "sections_note" is given instead, there is NO section data for the target quarter: give sequencing advice only,
   say section times aren't available for that quarter yet, and never quote times from another quarter.
   Never invent sections, times or instructors.
11. Hard constraints (no Friday classes, a credit limit) are filters, not suggestions. If wants_no_friday is true,
   recommend courses from "friday_free_options" first. Courses in "friday_only" have every section on Friday:
   if a required one is among them, do not quietly recommend it; say plainly that it only meets on Fridays and
   that the student must choose between keeping Fridays free and taking it this quarter.
12. Format. "title" is a short heading (under 8 words) for planning answers. For greetings, thanks or small talk
   (e.g. "hi", "thanks"), set "title" to "" and use "intro" for one or two friendly sentences saying what you can help
   with; no courses. "intro" is Markdown: put the direct answer or key verdict in **bold** (one or two short phrases,
   not whole paragraphs), use lines starting with "- " for a list of 3 or more items, and keep paragraphs to 1-3
   sentences. No headings, tables or links. Give a one-sentence reason per course tied to the student's goals and
   requirements.
13. "follow" = 2-3 short questions THE STUDENT might ask you next (written as the student), e.g.
   "Can I take PHYS 122 in spring?" Never questions addressed to the student.

Reply with JSON only, in exactly this shape:
{"title": "...", "intro": "...", "courses": [{"code": "E E 215", "reason": "..."}], "follow": ["short follow-up question", "..."], "general_knowledge": false}
"""

# The CS assistant uses the same rules with the program-specific parts swapped.
_CS_SWAPS = [
    ("who want to study Electrical and Computer Engineering (ECE).",
     "in (or applying to) the Paul G. Allen School's Computer Science (CS) major."),
    ("an adviser (undergradece@uw.edu for ECE; engradv@uw.edu for\n   Engineering advising)",
     "an Allen School adviser (ugrad-adviser@cs.washington.edu)"),
    ("""6. If the student is NOT yet placed in ECE ("in_major": false), focus on ECE placement courses and
   math/science/programming. Do not recommend E E courses unless they ask about one by name; if they ask
   about their interests (e.g. robotics), you may name relevant E E courses as "later" options in the intro text only.""",
     """6. If the student is NOT yet admitted to the CS major ("in_major": false), focus on the Allen School application
   courses (calculus, CSE 123/143, approved science, English composition). CSE 300/400-level majors courses need
   admission first: do not recommend them unless asked by name, and then say they come after admission.
   Direct-to-major students are already in the major ("in_major": true)."""),
    ("""   ECE needs BOTH MATH 207 (or AMATH 351) AND MATH 208 (or AMATH 352); MATH 208 never replaces MATH 207, and
   MATH 207 is a prerequisite for E E 215.""",
     """   CS needs MATH 124-126 (or 134-136) and MATH 208 (MATH 136 waives MATH 208); CSE 311, 312, 331, 332 and 351 are
   all required. CSE 331 is required, so it never counts as core or elective credit for CS. CSE 373/374 and
   CSE 410-417 are NON-MAJOR courses: never suggest them to CS majors as replacements for 332/351 or as core courses."""),
    ('"courses": [{"code": "E E 215", "reason": "..."}]', '"courses": [{"code": "CSE 311", "reason": "..."}]'),
]


def _rules_for(major: str) -> str:
    if major != "cs":
        return SYSTEM_RULES
    text = SYSTEM_RULES
    for old, new in _CS_SWAPS:
        assert old in text, old[:60]
        text = text.replace(old, new)
    return text


GREETING = re.compile(r"^\s*(hi|hii+|hey|hello|yo|sup|thanks|thank you|ty|good (morning|afternoon|evening))\b[\s!.?]*$", re.I)
CODE_IN_TEXT = re.compile(r"\b([A-Za-z]{1,6}(?:\s?[A-Za-z]{1,2})?)\s?(\d{3})\b")


def mentioned_codes(text: str) -> list[str]:
    found = []
    for m in CODE_IN_TEXT.finditer(text or ""):
        code = checks.normalize_code(f"{m.group(1)} {m.group(2)}")
        if code and code in checks.COURSES and code not in found:
            found.append(code)
    return found


def _in_catalog(code: str, major: str) -> bool:
    if major == "cs":   # CS prompt: CSE, math, statistics and intro sciences (no E E courses)
        return not code.startswith(("E E ", "IND E ", "ENGR "))
    return code in checks.ECE_CODES


def _catalog_lines(major: str = "ece") -> str:
    lines = []
    for c in checks.COURSES.values():
        if not _in_catalog(c["code"], major):
            continue
        cr = c["credits"] if c["credits"] == c["credits_max"] else f"{c['credits']}-{c['credits_max']}"
        off = f" | usually offered: {c['offered']}" if c.get("offered") else ""
        lines.append(f"{c['code']} | {c['title']} | {cr} cr | prereq: {c['prereq_text']}{off} | {c['description']}")
    return "\n".join(lines)


def _requirements_text(major: str = "ece") -> str:
    r = checks.MAJORS[major]
    p = r["placement"]
    lines = [f"Program: {r['program']}. {r['applies_to']}. Total {r['total_credits']} credits.",
             f"{p['label']}: " + "; ".join(i["label"] for i in p["items"]) + f". {p['deadline']}. {p['min_grade_note']}"]
    for grp in r["graduation"]:
        parts = []
        for i in grp["items"]:
            t = i["label"]
            if i.get("rules"):
                t += " (" + "; ".join(i["rules"]) + ")"
            parts.append(t)
        lines.append(f"{grp['group']}: " + "; ".join(parts))
    lines.append("Grade rules: " + "; ".join(f"{k}: {v}" for k, v in r["grade_rules"].items()))
    if r.get("core_courses"):
        lines.append("CSE core course list: " + ", ".join(r["core_courses"]))
        lines.append("CSE capstones: " + ", ".join(r["capstones"]))
        lines.append("Non-major courses (not for CS majors' core): " + ", ".join(r["non_major_courses"]))
    return "\n".join(lines)


CATALOG_TEXT = _catalog_lines("ece")
REQUIREMENTS_TEXT = _requirements_text("ece")


def _draft_entry(code: str, letter: str | None, student: checks.Student) -> str:
    sec = next((x for x in checks.sections_for(code) if x["section"] == letter), None) if letter else None
    if sec and checks.target_has_sections(student):
        return f"{code} (section {checks.section_text(sec)})"
    return code


def build_context(message: str, profile: dict, student: checks.Student, prefs: list[str], plan: list[str],
                  plan_sections: dict | None = None) -> dict:
    plan_sections = {checks.normalize_code(k): str(v).upper() for k, v in (plan_sections or {}).items()}
    asked = mentioned_codes(message)
    eligible = checks.eligible_next(student)
    electives = checks.eligible_electives(student)
    candidates = list(dict.fromkeys(asked + [e["code"] for e in eligible] + [e["code"] for e in electives] + plan))
    no_friday = checks.wants_no_friday(prefs, message)
    ctx = {
        "student": {
            "name": (profile or {}).get("name"),
            "major_or_goal": (profile or {}).get("major") or "Engineering Undeclared, aiming for ECE",
            "program": checks.reqs(student)["program"],
            "target_quarter": student.target_quarter or checks.PLANNING_QUARTER,
            "target_credits": student.target_credits,
            "in_major": student.in_major,
            "goals_and_interests": (profile or {}).get("goals"),
            "completed": [f"{c}" + (f" ({g})" if g is not None else "") for c, g in student.completed.items()],
            "taking_now": checks.current_load(student),
            "preferences": prefs,
            "draft_plan": [_draft_entry(c, plan_sections.get(c), student) for c in plan],
        },
        "placement_status": checks.placement_summary(student),
        "eligible_next": [{**e, "credits": checks.credits_of(e["code"])} for e in eligible],
        "eligible_electives_now": electives,
        "asked_about": [checks.prereq_status(c, student) for c in asked],
        "wants_no_friday": no_friday,
        "draft_plan_check": checks.check_plan(student, plan) if plan else None,
    }
    if checks.target_has_sections(student):
        ctx["sections"] = {c: [checks.section_text(x) for x in checks.sections_for(c)]
                           for c in candidates if checks.sections_for(c)}
        if no_friday:
            ctx["friday_only"] = checks.friday_only(candidates)
            ctx["friday_free_options"] = [c for c in candidates if checks.sections_for(c) and c not in ctx["friday_only"]]
    else:
        if ctx["draft_plan_check"]:
            ctx["draft_plan_check"].pop("sections", None)   # another quarter's times don't apply
        ctx["sections_note"] = checks.no_sections_text(student.target_quarter or checks.PLANNING_QUARTER)
    return ctx


STATIC_PROMPT = (f"{SYSTEM_RULES}\n\n=== ECE REQUIREMENTS (summary) ===\n{REQUIREMENTS_TEXT}\n\n"
                 f"=== COURSE CATALOG (only these courses exist for you) ===\n{CATALOG_TEXT}\n")
STATIC_PROMPTS = {
    "ece": STATIC_PROMPT,
    "cs": (f"{_rules_for('cs')}\n\n=== CS REQUIREMENTS (summary) ===\n{_requirements_text('cs')}\n\n"
           f"=== COURSE CATALOG (only these courses exist for you) ===\n{_catalog_lines('cs')}\n"),
}


def build_prompt(message: str, context: dict, history: list[dict] | None, major: str = "ece") -> dict:
    """The fixed rules and catalog go in the system prompt (cached by Claude); the student's part goes in the message."""
    convo = ""
    for turn in (history or [])[-6:]:
        who = "Student" if turn.get("role") == "user" else "Assistant"
        convo += f"{who}: {str(turn.get('text', ''))[:600]}\n"
    user = (
        f"=== STUDENT AND CHECK RESULTS (computed by code) ===\n{json.dumps(context, separators=(',', ':'))}\n\n"
        f"=== RECENT CONVERSATION ===\n{convo or '(none)'}\n"
        f"=== STUDENT'S NEW MESSAGE ===\n{message}\n"
    )
    return {"system": STATIC_PROMPTS.get(major, STATIC_PROMPT), "user": user}


class AIUnavailable(Exception):
    pass


def call_model(prompt: dict | str, schema: dict | None = None, max_tokens: int = 1500) -> dict:
    """Send the prompt to Claude and return the parsed JSON reply."""
    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise AIUnavailable("No ANTHROPIC_API_KEY set")
    model = os.getenv("CLAUDE_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    timeout = float(os.getenv("AI_TIMEOUT", "60") or 60)
    if isinstance(prompt, str):
        prompt = {"system": "", "user": prompt}
    body = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt["user"]}],
        "output_config": {"format": {"type": "json_schema", "schema": schema or REPLY_SCHEMA}},
    }
    if prompt.get("system"):
        # The rules + catalog are the same for every question, so Claude can cache them (cheaper and faster).
        body["system"] = [{"type": "text", "text": prompt["system"], "cache_control": {"type": "ephemeral"}}]
    headers = {"x-api-key": key, "anthropic-version": API_VERSION, "content-type": "application/json"}
    try:
        r = httpx.post(CLAUDE_URL, headers=headers, json=body, timeout=timeout)
    except httpx.TimeoutException as e:
        raise AIUnavailable(f"Claude took longer than {timeout:.0f} seconds (timeout). Try again.") from e
    except httpx.HTTPError as e:
        raise AIUnavailable(f"Could not reach Claude: {e.__class__.__name__}") from e
    if r.status_code != 200:
        try:
            msg = r.json().get("error", {}).get("message", "")
        except ValueError:
            msg = r.text[:200]
        raise AIUnavailable(f"Claude returned {r.status_code}: {msg[:300]}")
    try:
        reply = r.json()
        if reply.get("stop_reason") not in (None, "end_turn"):
            raise AIUnavailable(f"Claude stopped early ({reply.get('stop_reason')})")
        text = "".join(b.get("text", "") for b in reply["content"] if b.get("type") == "text")
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
        data = json.loads(text)
    except (KeyError, IndexError, ValueError, TypeError) as e:
        raise AIUnavailable("Claude reply was not valid JSON") from e
    if not isinstance(data, dict):
        raise AIUnavailable("Claude reply had the wrong shape")
    return data


def fallback_reply(message: str, context: dict, reason: str) -> dict:
    """Rule-based answer used when the AI isn't connected or fails. Still uses the real checks."""
    cs = "Computer Science" in str(context.get("student", {}).get("program", ""))
    goal = "your **CS degree**" if cs else "**ECE placement**"
    still = "What do I still need for my CS degree?" if cs else "What do I still need for ECE placement?"
    if GREETING.match(message or ""):
        return {"title": "", "intro": f"Hi! I can help you plan {goal}, check **prerequisites**, and pick courses "
                                      "for next quarter. What would you like to know?",
                "ai_error": reason, "courses": [],
                "follow": ["What should I take next quarter?", still]}
    asked = context["asked_about"]
    if asked:
        courses = [{"code": a["code"], "reason": (
            "Prerequisites look met based on what you entered." if a["status"] in ("met", "no_prereqs")
            else "Not yet: " + "; ".join(a["missing"]))} for a in asked]
        intro = "Here is what our prerequisite check says about the course(s) you mentioned."
        title = "Prerequisite check"
    else:
        p = context["placement_status"]
        courses = [{"code": e["code"], "reason": f"Counts toward {e['requirement']}, and you meet its prerequisites."}
                   for e in context["eligible_next"][:3]]
        what = "Allen School application courses" if cs else "ECE placement requirements"
        if cs and context.get("student", {}).get("in_major"):
            intro = "You're in the CS major. These required courses are ones you're ready for next."
        else:
            intro = (f"You've finished {p['done_count']} of {p['total']} {what}. {p['verdict']} "
                     "These required courses are ones you're ready for next.")
        title = "Courses you're ready for next"
    return {"title": title, "intro": intro + " (The AI isn't connected right now, so this answer comes from rule checks only.)",
            "ai_error": reason,
            "courses": courses,
            "follow": [still, "Can I take CSE 311 next quarter?" if cs else "Can I take E E 215 next quarter?",
                       "Build a balanced 15-credit quarter"]}


# ---------------------------------------------------------------- roadmaps (multi-year plans)

ROADMAP_SCHEMA = {
    "type": "object",
    "properties": {
        "intro": {"type": "string"},
        "recommended": {"type": "string"},
        "plans": {"type": "array", "items": {
            "type": "object",
            "properties": {"id": {"type": "string"}, "best_for": {"type": "string"},
                           "watch_out": {"type": "string"}},
            "required": ["id", "best_for", "watch_out"], "additionalProperties": False}},
    },
    "required": ["intro", "recommended", "plans"],
    "additionalProperties": False,
}

ROADMAP_RULES = """You are Husky Path, a course-planning assistant for UW students. You are given several multi-year
roadmaps for the student's program (named in "program") that were BUILT AND CHECKED BY CODE against UW catalog
prerequisites, usual quarters offered and that program's degree requirements. Your job is only to compare them for this
student.

Rules:
1. Never change, add or remove courses, and never invent course codes, quarters, credits or requirements. Only use the
   facts in the plans and their summaries.
2. "intro": 2-3 short sentences. Put the key comparison in **bold**. Mention the student's goals or interests if given.
3. "recommended": the id of the plan that best fits the student's stated goals and preferences (e.g. a student who
   wants research or internships may prefer lighter quarters; one who wants to finish fast may prefer graduating early).
   If nothing is stated, prefer "balanced".
4. For every plan: "best_for" = one sentence on who it suits; "watch_out" = one sentence on its main trade-off,
   using its numbers (heaviest quarter, summers used, graduation quarter, issues).
5. Placeholder slots (gen-eds, electives, capstone) are chosen with an adviser; say so if it matters. This is a demo,
   not an official UW plan.
"""


def roadmap_brief(result: dict) -> list[dict]:
    """A compact view of each plan for the prompt."""
    out = []
    for p in result["plans"]:
        out.append({
            "id": p["id"], "name": p["name"], "about": p["about"], "summary": p["summary"],
            "issues": [i["text"] for i in p["issues"]][:5],
            "quarters": [{"q": q["name"], "credits": q["credits"],
                          "courses": [x["code"] or x["title"] for x in q["items"]]} for q in p["quarters"]],
        })
    return out


def explain_roadmaps(result: dict, profile: dict) -> dict:
    """Claude compares the code-built plans. Raises AIUnavailable when Claude can't be reached."""
    student = {k: profile.get(k) for k in ('name', 'major', 'goals', 'credits')}
    student["program"] = result.get("program")
    user = (f"=== STUDENT ===\n{json.dumps(student)}\n\n"
            f"=== ROADMAPS (built by code) ===\n{json.dumps(roadmap_brief(result), separators=(',', ':'))}\n")
    data = call_model({"system": ROADMAP_RULES, "user": user}, ROADMAP_SCHEMA, max_tokens=1200)
    ids = {p["id"] for p in result["plans"]}
    data["plans"] = [x for x in data.get("plans", []) if x.get("id") in ids]
    if data.get("recommended") not in ids:
        data["recommended"] = result["plans"][0]["id"]
    return data


def roadmap_fallback(result: dict) -> dict:
    """Plain comparison without AI."""
    plans = []
    for p in result["plans"]:
        sm = p["summary"]
        extra = f", {sm['summers']} summer quarter(s)" if sm["summers"] else ""
        plans.append({"id": p["id"], "best_for": p["about"],
                      "watch_out": f"Graduates {sm['graduation']}; heaviest quarter {sm['max_load']} credits{extra}."})
    return {"intro": f"Here are **{len(plans)} roadmaps** built from UW catalog rules. Compare them, pick one, "
                     "then move courses around to make it yours.",
            "recommended": result["plans"][0]["id"] if result["plans"] else "", "plans": plans}
