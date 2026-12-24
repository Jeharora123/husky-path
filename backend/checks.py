"""Rule checks that have a right answer: prerequisites, credits, placement and requirement progress.

No AI here. The AI only explains results that this file computes.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"


def _load(name: str):
    return json.loads((DATA_DIR / name).read_text())


COURSES: dict[str, dict] = {c["code"]: c for c in _load("ece_courses.json")["courses"]}
ECE_CODES: set[str] = set(COURSES)          # the original ECE dataset (used for the ECE AI prompt)
import cse_data  # noqa: E402  (all undergraduate CSE courses + STAT 391, BIOL 180, from the UW catalog)

for _c in cse_data.build()["courses"]:
    COURSES.setdefault(_c["code"], _c)
REQUIREMENTS: dict = _load("ece_requirements.json")   # ECE (kept as the default program)
REQUIREMENTS.setdefault("key", "ece")
REQUIREMENTS.setdefault("short", "ECE")
REQUIREMENTS.setdefault("adviser", "an ECE adviser (undergradece@uw.edu)")
MAJORS: dict[str, dict] = {"ece": REQUIREMENTS, "cs": _load("cs_requirements.json")}
SAMPLE_PLAN: dict = _load("ece_sample_plan.json")
# The quarter Husky Path plans for. Section times are used only if we have that quarter's Time Schedule
# in data/sections_<quarter>.json (e.g. sections_spring2027.json, built by tools/build_sections.py).
PLANNING_QUARTER: str = os.getenv("PLANNING_QUARTER", "Spring 2027").strip() or "Spring 2027"


def _sections_file(quarter: str) -> str:
    return "sections_" + quarter.lower().replace(" ", "") + ".json"


_SECTIONS_NAME = os.getenv("SECTIONS_FILE", "").strip() or _sections_file(PLANNING_QUARTER)
_SECTIONS_DATA: dict | None = _load(_SECTIONS_NAME) if (DATA_DIR / _SECTIONS_NAME).exists() else None
SECTIONS_QUARTER: str | None = _SECTIONS_DATA["quarter"] if _SECTIONS_DATA else None   # None = no section times
SECTIONS: dict[str, list[dict]] = {}
for _s in (_SECTIONS_DATA or {}).get("sections", []):
    SECTIONS.setdefault(_s["code"], []).append(_s)
# Usual quarters from any team section file fill catalog gaps only (they aren't tied to one quarter's times).
for _f in sorted(DATA_DIR.glob("sections_*.json")):
    for _code, _q in json.loads(_f.read_text()).get("offered_fill", {}).items():
        if _code in COURSES and not COURSES[_code].get("offered"):
            COURSES[_code]["offered"] = _q
            COURSES[_code]["offered_source"] = "team"


def no_sections_text(quarter: str) -> str:
    """Why there are no section times for `quarter`."""
    if SECTIONS_QUARTER:
        return f"No {quarter} section times in our data (we only have {SECTIONS_QUARTER})"
    return f"{quarter} section times aren't in our data yet (UW hasn't published that Time Schedule, or we haven't added it)"

# Department prefixes that are written with a space inside them at UW.
_SPACED_DEPTS = {"EE": "E E", "INDE": "IND E", "GENST": "GEN ST", "BBIO": "B BIO", "TBIOL": "T BIOL", "CHEME": "CHEM E"}
_CODE_RE = re.compile(r"^([A-Z&][A-Z& ]{0,9}?)\s*(\d{3}[A-Z]?)$")


def normalize_code(raw: str) -> str | None:
    """'ee215', 'EE 215', 'E E 215' -> 'E E 215'. Returns None if it doesn't look like a course code."""
    s = re.sub(r"\s+", " ", str(raw).upper().strip())
    m = _CODE_RE.match(s)
    if not m:
        return None
    dept = m.group(1).strip()
    squashed = dept.replace(" ", "")
    dept = _SPACED_DEPTS.get(squashed, dept)
    return f"{dept} {m.group(2)}"


# ---------------------------------------------------------------- student input

@dataclass
class Student:
    completed: dict[str, float | None] = field(default_factory=dict)  # code -> grade (None = not given)
    in_progress: set[str] = field(default_factory=set)
    english_comp_done: bool = False
    target_credits: int = 15
    in_major: bool = False  # admitted/placed into ECE (otherwise: working toward placement)
    target_quarter: str | None = None
    taking_now: list[str] = field(default_factory=list)  # every in-progress course as entered, repeats included
    major: str = "ece"   # "ece" or "cs": which program's requirements apply

    def has(self, code: str, min_grade: float | None = None, include_in_progress: bool = False) -> bool:
        if code in self.completed:
            grade = self.completed[code]
            return min_grade is None or grade is None or grade >= min_grade
        return include_in_progress and code in self.in_progress

    def grade_unknown(self, code: str) -> bool:
        return code in self.completed and self.completed[code] is None


def _parse_course_list(value) -> list[tuple[str, float | None]]:
    """Accepts 'CSE 121, MATH 124 3.5' or [{'code': 'CSE 121', 'grade': 3.5}] or ['CSE 121']."""
    out: list[tuple[str, float | None]] = []
    if not value:
        return out
    if isinstance(value, str):
        value = [p for p in re.split(r"[,;\n]+", value) if p.strip()]
    for item in value:
        grade = None
        if isinstance(item, dict):
            raw, grade = item.get("code", ""), item.get("grade")
        else:
            raw = str(item)
            m = re.match(r"^(.*?\d{3}[A-Z]?)\s+([0-4](?:\.\d)?)\s*$", raw.strip(), re.I)
            if m:
                raw, grade = m.group(1), float(m.group(2))
        code = normalize_code(raw)
        if code:
            out.append((code, float(grade) if grade not in (None, "") else None))
    return out


def student_from_profile(profile: dict | None) -> Student:
    profile = profile or {}
    s = Student()
    for code, grade in _parse_course_list(profile.get("completed")):
        s.completed[code] = grade
    s.taking_now = list(dict.fromkeys(c for c, _ in _parse_course_list(profile.get("in_progress"))))
    s.in_progress = set(s.taking_now) - set(s.completed)
    comp = profile.get("english_comp_done")
    s.english_comp_done = bool(comp) or "ENGL 131" in s.completed
    try:
        s.target_credits = int(float(profile.get("credits") or 15))
    except (TypeError, ValueError):
        s.target_credits = 15
    s.target_quarter = (str(profile.get("quarter") or "").strip() or None)
    major = str(profile.get("major") or "").lower()
    program = str(profile.get("program") or "").strip().lower()
    status = str(profile.get("status") or "").strip().lower()
    s.major = program if program in MAJORS else major_key(major)
    not_yet = any(w in major for w in ("undeclared", "aiming", "pre-", "pre ", "intended", "want", "apply", "applying",
                                       "planning to"))
    # The app's program picker sends the status explicitly; free text is only a fallback for older clients.
    if status in ("direct", "admitted"):
        s.in_major = True
    elif status in ("premajor", "undeclared"):
        s.in_major = False
    elif s.major == "cs":
        s.in_major = "direct" in major or "admitted" in major or not not_yet
    else:
        says_ece = bool(re.search(r"\bece\b|electrical", major))
        s.in_major = s.has("E E 215", include_in_progress=True) or (says_ece and not not_yet)
    return s


def major_key(text: str) -> str:
    """'Computer Science (direct admit)' -> 'cs'; anything else (ECE, Engineering Undeclared, blank) -> 'ece'."""
    t = str(text or "").lower()
    if re.search(r"computer\s*science|\bcs\b|allen school|\bcse\b", t) and "computer engineering" not in t:
        return "cs"
    return "ece"


def reqs(s: Student | None = None) -> dict:
    """The requirements of the student's program."""
    return MAJORS.get(getattr(s, "major", "ece"), REQUIREMENTS)


def placement_name(s: Student | None = None) -> str:
    return "Allen School application" if getattr(s, "major", "ece") == "cs" else "ECE placement"


def is_major_course(code: str, s: Student | None = None) -> bool:
    """Courses that need admission/placement into the student's major first."""
    if getattr(s, "major", "ece") == "cs":
        r = MAJORS["cs"]
        return code.startswith("CSE ") and _level(code) >= 300 and code not in r["non_major_courses"]
    return code.startswith("E E ") or _level(code) >= 300


# ---------------------------------------------------------------- prerequisites

def _option_met(option, s: Student, planned: set[str], conc_ok: bool, min_grade):
    codes = option if isinstance(option, list) else [option]
    for c in codes:
        if s.has(c, min_grade):
            continue
        if conc_ok and (c in planned or c in s.in_progress):
            continue
        return False
    return True


def _option_text(option) -> str:
    return " + ".join(option) if isinstance(option, list) else option


def prereq_status(code: str, s: Student, planned: set[str] | None = None) -> dict:
    """Is the student ready to take `code` next quarter?

    In-progress courses count as done (they finish before next quarter). Courses in `planned`
    (the same quarter) only count where the catalog allows taking them concurrently.
    """
    planned = set(planned or ())
    course = COURSES.get(code)
    if not course:
        return {"code": code, "status": "unknown_course", "missing": [], "notes": [
            f"{code} is not in our ECE dataset, so its prerequisites can't be checked."]}
    future = Student(completed=dict(s.completed), in_progress=set(),
                     english_comp_done=s.english_comp_done, target_credits=s.target_credits, major=s.major)
    for c in s.in_progress:
        future.completed.setdefault(c, None)

    missing, notes, grade_check = [], [], []
    for group in course["prereq"]:
        met_options = [o for o in group["any_of"] if _option_met(o, future, planned, group["concurrent_ok"], group["min_grade"])]
        if met_options:
            # Met on paper. If a minimum grade applies and we don't know the grade, it still needs checking,
            # unless another option in the group is met with a known, high-enough grade.
            if group["min_grade"]:
                def verified(o):
                    return all(future.completed.get(c) is not None for c in (o if isinstance(o, list) else [o]))
                if not any(verified(o) for o in met_options):
                    for o in met_options[:1]:
                        for c in (o if isinstance(o, list) else [o]):
                            if future.grade_unknown(c):
                                why = "you're taking it now" if c in s.taking_now else "no grade entered"
                                grade_check.append({"code": c, "min_grade": group["min_grade"], "why": why})
            continue
        text = " or ".join(_option_text(o) for o in group["any_of"])
        if group["min_grade"]:
            text += f" (minimum grade {group['min_grade']})"
        if group["concurrent_ok"]:
            text += " (may be taken at the same time)"
        if group.get("alt"):
            text += f"; or {group['alt']}"
        missing.append(text)
    rec = course.get("recommended")
    if rec and not s.has(rec, include_in_progress=True):
        notes.append(f"Recommended first: {rec}.")
    if course.get("notes"):
        notes.append(course["notes"])
    status = "no_prereqs" if not course["prereq"] else ("met" if not missing else "not_met")
    return {"code": code, "status": status, "missing": missing, "notes": notes, "grade_check": grade_check,
            "prereq_text": course["prereq_text"]}


def grade_check_text(items: list[dict]) -> str:
    """'MATH 125 needs 2.0 or higher (you're taking it now)'"""
    return "; ".join(f"{i['code']} needs {i['min_grade']} or higher ({i['why']})" for i in items)


# ---------------------------------------------------------------- requirements

def _item_status(item: dict, s: Student) -> dict:
    t = item["type"]
    mg = item.get("min_grade")
    result = {"id": item["id"], "label": item["label"], "status": "missing", "detail": ""}
    if t == "one_of":
        done = [c for c in item["courses"] if s.has(c, mg)]
        ip = [c for c in item["courses"] if c in s.in_progress]
        low = [c for c in item["courses"] if c in s.completed and not s.has(c, mg)]
        if done:
            result.update(status="done", detail=f"Completed {done[0]}")
        elif ip:
            result.update(status="in_progress", detail=f"{ip[0]} in progress")
        elif low:
            result.update(status="missing", detail=f"{low[0]} grade is below the {mg} minimum")
    elif t == "all":
        left = [c for c in item["courses"] if not s.has(c, mg)]
        ip = [c for c in left if c in s.in_progress]
        if not left:
            result.update(status="done")
        elif len(ip) == len(left):
            result.update(status="in_progress", detail=", ".join(ip) + " in progress")
        else:
            result["detail"] = "Still needs " + ", ".join(c for c in left if c not in ip)
    elif t == "sequence":
        best = None
        for opt in item["options"]:
            left = [c for c in opt if not s.has(c)]
            if best is None or len(left) < len(best[1]):
                best = (opt, left)
        opt, left = best
        ip = [c for c in left if c in s.in_progress]
        if not left:
            result.update(status="done", detail="Completed " + ", ".join(opt))
        elif len(ip) == len(left) and len(left) < len(opt):
            result.update(status="in_progress", detail=", ".join(ip) + " in progress")
        else:
            result["detail"] = "Still needs " + ", ".join(c for c in left if c not in ip)
            if len(left) < len(opt):
                result["status"] = "partial"
    elif t == "category":
        if item.get("category") == "english_comp" and s.english_comp_done:
            result.update(status="done")
        elif item.get("category") == "english_comp" and any(c in s.in_progress for c in item.get("known_courses", [])):
            result.update(status="in_progress")
        else:
            result.update(status="not_tracked", detail="Check your DARS audit; this demo doesn't track gen-ed categories.")
    elif t == "pick_n":
        r = reqs(s)
        pool = list(r.get("core_courses", []))
        if item.get("pool") == "core_or_capstone":
            pool += r.get("capstones", [])
        pool = [c for c in pool if _level(c) >= item.get("min_level", 0)]
        done = [c for c in pool if s.has(c)]
        ip = [c for c in pool if c in s.in_progress]
        n = item["count"]
        if len(done) >= n:
            result.update(status="done", detail="Completed " + ", ".join(done[:n]))
        elif len(done) + len(ip) >= n:
            result.update(status="in_progress", detail=", ".join(ip) + " in progress")
        elif done or ip:
            result.update(status="partial", detail=f"{len(done)} of {n} done")
        else:
            result["detail"] = f"Choose {n} from the CSE core list"
    elif t in ("electives", "advisor"):
        result.update(status="not_tracked", detail=f"Plan this with {reqs(s).get('adviser', 'an adviser')}.")
    return result


def placement_progress(s: Student) -> dict:
    p = reqs(s)["placement"]
    items = [_item_status(i, s) for i in p["items"]]
    done = sum(i["status"] == "done" for i in items)
    return {"label": p["label"], "deadline": p["deadline"], "note": p["min_grade_note"],
            "done": done, "total": len(items), "items": items}


def placement_summary(s: Student) -> dict:
    """Plain-language placement status so the AI doesn't have to interpret raw data."""
    p = placement_progress(s)
    done = [i["label"] + (f" ({i['detail']})" if i["detail"] else "") for i in p["items"] if i["status"] == "done"]
    ip = [i["label"] + (f" ({i['detail']})" if i["detail"] else "") for i in p["items"] if i["status"] == "in_progress"]
    missing = [i["label"] for i in p["items"] if i["status"] not in ("done", "in_progress")]
    if s.major == "cs" and s.in_major:
        verdict = ("You're already in the CS major (direct admit or admitted), so you don't need to apply. "
                   "These courses still count toward the degree.")
    elif s.major == "cs":
        verdict = ("All Allen School application courses are complete." if not missing and not ip else
                   "Application courses still needed: " + "; ".join(missing + [x.split(" (")[0] for x in ip]) + ".")
    elif not missing and not ip:
        verdict = "All placement requirements are complete."
    elif not missing:
        verdict = (f"All {p['total']} placement requirements will be complete once the in-progress courses finish "
                   "(with the minimum grades). Nothing else is needed for placement.")
    else:
        verdict = f"Still needed for placement: {'; '.join(missing)}."
    return {"done_count": p["done"], "total": p["total"], "done": done, "in_progress": ip,
            "still_needed": missing, "verdict": verdict, "deadline": p["deadline"]}


def graduation_progress(s: Student) -> list[dict]:
    return [{"group": grp["group"], "items": [_item_status(i, s) for i in grp["items"]]}
            for grp in reqs(s)["graduation"]]


# ---------------------------------------------------------------- planning helpers

def _plan_order() -> dict[str, int]:
    order, n = {}, 0
    for yr in SAMPLE_PLAN["years"]:
        for q in ("autumn", "winter", "spring"):
            for entry in yr[q]:
                for code in re.findall(r"[A-Z][A-Z ]*?\s\d{3}", entry["item"]):
                    order.setdefault(code.strip(), n)
            n += 1
    return order


PLAN_ORDER = _plan_order()


def _requirement_courses() -> dict[str, str]:
    """Courses that satisfy a placement/graduation item -> a short label for the card."""
    out = {}
    for grp in REQUIREMENTS["graduation"]:
        label = grp["group"].split(" (")[0]
        for item in grp["items"]:
            for c in item.get("courses", []):
                out.setdefault(c, label)
            for opt in item.get("options", []):
                for c in opt:
                    out.setdefault(c, label)
    for item in REQUIREMENTS["placement"]["items"]:
        for c in item.get("courses", []):
            out[c] = "ECE placement" if c not in out or out[c] in ("Sciences", "Mathematics") else out[c]
    return out


REQ_LABEL = _requirement_courses()
GRAD_LABEL = {c: grp["group"].split(" (")[0] for grp in REQUIREMENTS["graduation"] for i in grp["items"]
              for c in (i.get("courses") or [x for o in i.get("options", []) for x in o])}


def _cs_labels() -> dict[str, str]:
    r = MAJORS["cs"]
    out = {}
    for grp in r["graduation"]:
        label = grp["group"].split(" (")[0]
        for item in grp["items"]:
            for c in item.get("courses", []) + [x for o in item.get("options", []) for x in o]:
                out.setdefault(c, label)
    for c in r["core_courses"]:
        out.setdefault(c, "CSE core course")
    for c in r["capstones"]:
        out.setdefault(c, "CSE capstone")
    return out


CS_LABEL = _cs_labels()
CS_APPLY = {c for i in MAJORS["cs"]["placement"]["items"] for c in i.get("courses", [])}


def requirement_label(code: str, s: Student | None = None) -> str:
    if s is not None and s.major == "cs":
        if not s.in_major and code in CS_APPLY:
            return "Allen School application"
        if code in CS_LABEL:
            return CS_LABEL[code]
        if code in MAJORS["cs"]["non_major_courses"]:
            return "For non-majors (doesn't count toward the CS major)"
        if code.startswith("CSE ") and _level(code) >= 400:
            return "CSE senior elective"
        return "Not a listed CS requirement"
    if s is not None and s.in_major and REQ_LABEL.get(code) == "ECE placement":
        return GRAD_LABEL.get(code, "ECE requirement")
    if code in REQ_LABEL:
        return REQ_LABEL[code]
    if code.startswith("E E ") and int(code.split()[-1][:3]) >= 300:
        return "Advanced ECE elective"
    return "Not a listed ECE requirement"


def _level(code: str) -> int:
    try:
        return int(code.split()[-1][:3])
    except ValueError:
        return 0


def eligible_next(s: Student, limit: int = 12) -> list[dict]:
    """Placement and required courses the student still needs and is ready for next quarter,
    in sample-plan order (placement first)."""
    in_major = s.in_major
    r = reqs(s)
    pname = placement_name(s)
    items = [(pname, i) for i in r["placement"]["items"]]
    items += [(grp["group"].split(" (")[0], i) for grp in r["graduation"] for i in grp["items"]]
    candidates = []
    for group_label, item in items:
        if item["type"] not in ("one_of", "all", "sequence"):
            continue
        if _item_status(item, s)["status"] in ("done", "in_progress"):
            continue
        if group_label in ("Advanced ECE Electives", "Capstone", "CSE Core and Electives"):
            continue  # electives and capstone are planned with an adviser, later in the degree
        placement_first = 0 if group_label == pname else 1
        if item["type"] == "sequence":
            # follow the option the student has started (or the first, standard one)
            opt = max(item["options"], key=lambda o: sum(s.has(c, include_in_progress=True) for c in o))
            pool = [next((c for c in opt if not s.has(c, include_in_progress=True)), None)] if opt else []
            pool = [c for c in pool if c]
        else:
            pool = item.get("courses", [])
        for code in pool:
            if code in s.completed or code in s.in_progress or code not in COURSES:
                continue
            if not in_major and is_major_course(code, s):
                continue  # major courses come after placement/admission into the major
            st = prereq_status(code, s)
            if st["status"] in ("met", "no_prereqs"):
                candidates.append((placement_first, plan_order(code, s), code, f"{group_label}: {item['label']}"))
                if item["type"] == "one_of":
                    break  # one option per requirement is enough
    candidates = [(p, o, c, l) for p, o, c, l in sorted(candidates)]
    candidates = [(c[1], c[2], c[3]) for c in candidates]
    seen, out = set(), []
    for _, code, label in candidates:
        if code not in seen:
            seen.add(code)
            out.append({"code": code, "requirement": label})
    return out[:limit]


def plan_order(code: str, s: Student | None = None) -> int:
    """Position in the program's typical order (ECE: official sample plan; CS: typical sequence, then level)."""
    if getattr(s, "major", "ece") == "cs":
        order = MAJORS["cs"].get("typical_order", [])
        return order.index(code) if code in order else 20 + _level(code) // 10
    return PLAN_ORDER.get(code, 99)


def plan_year(code: str) -> int | None:
    """Year of the official sample plan in which this course appears (1-4), if it does."""
    idx = PLAN_ORDER.get(code)
    return idx // 3 + 1 if idx is not None else None


def timing_note(code: str, s: Student) -> str | None:
    """A gentle warning when a course is far ahead of where the student is."""
    if s.in_major:
        return None
    if s.major == "cs":
        if is_major_course(code, s):
            return "This is a CSE majors course: you can take it once you're admitted to the Allen School."
        return None
    year = plan_year(code)
    if code.startswith("E E ") or _level(code) >= 300:
        when = f"year {year}" if year else "later in the degree"
        return f"The official ECE plan schedules this in {when}, after placement into ECE. Focus on placement courses first."
    return None


def eligible_electives(s: Student, limit: int = 25) -> list[dict]:
    """300/400-level E E courses (and approved extras) the student is ready for now. In-major students only.
    For CS: CSE core courses and capstones the student is ready for."""
    if not s.in_major:
        return []
    if s.major == "cs":
        r = MAJORS["cs"]
        out = []
        for code in r["core_courses"] + r["capstones"]:
            if code in s.completed or code in s.in_progress or code not in COURSES:
                continue
            if prereq_status(code, s)["status"] in ("met", "no_prereqs"):
                out.append({"code": code, "title": COURSES[code]["title"], "capstone": code in r["capstones"]})
        return out[:limit]
    extras = {"E E 233", "CSE 373", "CSE 374"}
    capstones = {"E E 436", "E E 437", "E E 449", "E E 461", "E E 475", "E E 478", "E E 497", "E E 498"}
    out = []
    for code, c in COURSES.items():
        if not ((code.startswith("E E ") and _level(code) >= 300) or code in extras):
            continue
        if code in s.completed or code in s.in_progress or code in ("E E 393", "E E 490", "E E 491", "E E 492", "E E 499"):
            continue
        if prereq_status(code, s)["status"] in ("met", "no_prereqs") and c["prereq"]:
            out.append({"code": code, "title": c["title"], "capstone": code in capstones})
    return out[:limit]


# First-year courses outside the ECE dataset that students commonly list.
EXTRA_CREDITS = {"ENGL 131": 5, "GEN ST 199": 1, "ENGL 111": 5, "ENGL 121": 5, "COM 101": 5}


def credits_of(code: str) -> int:
    c = COURSES.get(code)
    return int(c["credits"]) if c else EXTRA_CREDITS.get(code, 0)


def current_load(s: Student) -> dict:
    """What the student is taking this quarter, with credits added up by code (repeats included)."""
    courses = [{"code": c, "credits": credits_of(c)} for c in s.taking_now]
    return {"courses": courses, "total_credits": sum(x["credits"] for x in courses),
            "credits_unknown": [x["code"] for x in courses if not x["credits"]]}


def target_has_sections(s: Student) -> bool:
    return SECTIONS_QUARTER is not None and (s.target_quarter or PLANNING_QUARTER) == SECTIONS_QUARTER


def friday_only(codes: list[str]) -> list[str]:
    """Courses whose every section meets on Friday."""
    return [c for c in codes if sections_for(c) and all("F" in x["days"] for x in sections_for(c))]


def check_plan(s: Student, planned: list[str]) -> dict:
    """Check a proposed quarter: prerequisites for each course + total credits vs target."""
    codes = [c for c in (normalize_code(p) for p in planned) if c]
    pset = set(codes)
    results, total, unknown = [], 0, []
    for code in codes:
        st = prereq_status(code, s, planned=pset - {code})
        st["credits"] = credits_of(code)
        st["already_taken"] = code in s.completed
        total += st["credits"]
        if code not in COURSES:
            unknown.append(code)
        results.append(st)
    target = s.target_credits
    if total > target + 2:
        load = f"{total} credits is above your ~{target}-credit target."
    elif total < max(12, target - 3):
        load = f"{total} credits is below your ~{target}-credit target" + (" and under 12 (full-time)." if total < 12 else ".")
    else:
        load = f"{total} credits fits your ~{target}-credit target."
    picked = pick_sections(codes)
    sections = {
        "quarter": SECTIONS_QUARTER,
        "suggested": {c: section_text(sec) for c, sec in picked["assignment"].items()},
        "time_conflict": picked["conflict"],
        "no_section_data": picked["no_sections"],
    }
    return {"courses": results, "total_credits": total, "target_credits": target,
            "workload": load, "unknown_courses": unknown, "sections": sections}


# ---------------------------------------------------------------- sections (one quarter)

def clock(m: int) -> str:
    h, mm = divmod(m, 60)
    return f"{(h - 1) % 12 + 1}:{mm:02d}"


def section_text(s: dict) -> str:
    """'A · MWF 9:30–10:20 · Smith, J.'"""
    return f"{s['section']} · {''.join(s['days'])} {clock(s['start'])}–{clock(s['end'])} · {s['instructor']}"


def sections_for(code: str) -> list[dict]:
    return SECTIONS.get(code, [])


def _overlap(a: dict, b: dict) -> bool:
    return bool(set(a["days"]) & set(b["days"])) and a["start"] < b["end"] and b["start"] < a["end"]


def wants_no_friday(prefs: list[str] | None, message: str = "") -> bool:
    text = " ".join(prefs or []) + " " + (message or "")
    return bool(re.search(r"no\s+friday|fridays?\s+(?:off|open|free)|keep\s+fridays", text, re.I))


def pick_sections(codes: list[str], avoid_friday: bool = False, fixed: dict | None = None) -> dict:
    """Choose one section per course so nothing overlaps (and, if asked, nothing meets on Friday).
    `fixed` = sections already chosen in the student's draft ({code: section}); new picks must avoid them.

    Returns {"assignment": {code: section}, "conflict": bool, "friday_ok": bool, "no_sections": [codes]}.
    """
    fixed = fixed or {}
    with_sections = [c for c in codes if sections_for(c) and c not in fixed]
    no_sections = [c for c in codes if not sections_for(c)]

    def search(i, chosen, friday_rule):
        if i == len(with_sections):
            return dict(chosen)
        code = with_sections[i]
        for s in sections_for(code):
            if friday_rule and "F" in s["days"]:
                continue
            if any(_overlap(s, other) for other in chosen.values()):
                continue
            chosen[code] = s
            found = search(i + 1, chosen, friday_rule)
            if found:
                return found
            del chosen[code]
        return None

    best = search(0, dict(fixed), avoid_friday) if avoid_friday else None
    friday_ok = best is not None
    if best is None:
        best = search(0, dict(fixed), False)
    conflict = best is None
    if conflict:   # no clean combination: show each course's first section so the clash is visible
        best = {c: sections_for(c)[0] for c in with_sections}
    return {"assignment": best, "conflict": conflict, "friday_ok": friday_ok if avoid_friday else True,
            "no_sections": no_sections}


def section_notes(code: str, s: Student, avoid_friday: bool = False) -> tuple[list[str], list[str]]:
    """(fits, warns) about the target quarter's sections for one course card."""
    secs = sections_for(code)
    if not target_has_sections(s):
        return [], []
    if not secs:
        return [], [f"Not in our {SECTIONS_QUARTER} section list. Check the Time Schedule before planning on it."]
    fits = [f"{SECTIONS_QUARTER}: " + "; ".join(section_text(x) for x in secs)]
    warns = []
    if avoid_friday:
        if all("F" in x["days"] for x in secs):
            warns.append(f"Every {SECTIONS_QUARTER} section meets on Friday, which doesn't fit your no-Friday preference.")
        elif any("F" in x["days"] for x in secs):
            ok = [x["section"] for x in secs if "F" not in x["days"]]
            fits.append(f"Section {', '.join(ok)} avoids Friday")
    return fits, warns


# ---------------------------------------------------------------- alternatives and what-if planning

def _requirement_items(s: Student | None = None):
    """Every requirement item with its group name (placement first)."""
    r = reqs(s)
    for item in r["placement"]["items"]:
        yield placement_name(s), item
    for grp in r["graduation"]:
        for item in grp["items"]:
            yield grp["group"].split(" (")[0], item


def _item_courses(item: dict) -> list[str]:
    if item.get("type") == "sequence":
        return [c for opt in item["options"] for c in opt]
    return list(item.get("courses", []))


def prereq_label(st: dict) -> str:
    """One status word set used everywhere: ready / needs_verification / future."""
    if st["status"] == "not_met":
        return "future"
    if st["status"] == "met" and st.get("grade_check"):
        return "needs_verification"
    return "ready"


def _course_option(code: str, s: Student, planned: set[str], kind: str, requirement: str) -> dict:
    c = COURSES[code]
    st = prereq_status(code, s, planned=planned)
    recommended = [n for n in st["notes"] if n.startswith("Recommended first")]
    return {"code": code, "title": c["title"], "credits": credits_of(code), "kind": kind, "requirement": requirement,
            "prereq": prereq_label(st), "missing": st["missing"], "grade_check": st["grade_check"],
            "recommended_prep": [r.replace("Recommended first: ", "").rstrip(".") for r in recommended],
            "offered": c.get("offered"),
            "sections": [{**x, "text": section_text(x)} for x in sections_for(code)] if target_has_sections(s) else []}


def requirement_alternatives(code: str, s: Student, plan: list[str] | None = None) -> dict:
    """Other courses that satisfy the SAME requirement item as `code`, by the ECE 'or' rules only.

    For a sequence (MATH 124-126 or honors 134-136) the alternative is the course in the same position
    of another track. Courses in an 'all of' item have no alternative."""
    plan = [p for p in (plan or []) if p != code]
    planned = set(plan)
    out, seen, labels = [], {code}, []
    for group, item in _requirement_items(s):
        if "type" not in item or code not in _item_courses(item):
            continue
        labels.append(f"{group}: {item['label']}")
        if _item_status(item, s)["status"] == "done":
            continue   # requirement already met: nothing to replace
        if item["type"] == "one_of":
            pool = item["courses"]
        elif item["type"] == "sequence":
            pos = next(opt.index(code) for opt in item["options"] if code in opt)
            pool = [opt[pos] for opt in item["options"] if len(opt) > pos]
        else:
            pool = []
        for alt in pool:
            if alt in seen or alt not in COURSES or alt in s.completed or alt in s.in_progress:
                continue
            seen.add(alt)
            opt = _course_option(alt, s, planned, "same_requirement", f"{group}: {item['label']}")
            if opt["prereq"] == "future":
                opt["kind"] = "future"
            out.append(opt)
    me = _course_option(code, s, planned, "original", labels[0] if labels else requirement_label(code, s)) \
        if code in COURSES else None
    return {"code": code, "course": me, "requirements": labels, "alternatives": out,
            "sections_quarter": SECTIONS_QUARTER, "target_quarter": s.target_quarter or PLANNING_QUARTER,
            "has_section_times": target_has_sections(s)}


def plan_requirements(s: Student, codes: list[str]) -> dict:
    """Which requirement items a planned set of courses moves forward (treated as taken next quarter)."""
    future = Student(completed=dict(s.completed), in_progress=set(s.in_progress) | set(codes),
                     english_comp_done=s.english_comp_done, target_credits=s.target_credits,
                     in_major=s.in_major, target_quarter=s.target_quarter, taking_now=list(s.taking_now),
                     major=s.major)
    out = {}
    for group, item in _requirement_items(s):
        if "type" not in item:
            continue
        by = [c for c in codes if c in _item_courses(item)]
        if not by:
            continue
        before, after = _item_status(item, s), _item_status(item, future)
        if (before["status"], before["detail"]) != (after["status"], after["detail"]) and before["status"] != "done":
            out[f"{group}|{item['id']}"] = {"group": group, "label": item["label"], "by": by,
                                             "status_after": after["status"]}
    return out


def compare_plans(s: Student, draft: list[str], scenario: list[str]) -> dict:
    """Current draft vs what-if scenario: credits, prerequisites and ECE requirement changes."""
    draft = [c for c in (normalize_code(x) for x in draft) if c]
    scenario = [c for c in (normalize_code(x) for x in scenario) if c]
    a, b = plan_requirements(s, draft), plan_requirements(s, scenario)
    changes = []
    for key in dict.fromkeys(list(b) + list(a)):
        if key in b and key not in a:
            changes.append({"label": b[key]["label"], "group": b[key]["group"], "change": "advanced", "by": b[key]["by"]})
        elif key in a and key not in b:
            changes.append({"label": a[key]["label"], "group": a[key]["group"], "change": "no_longer_advanced",
                            "by": a[key]["by"]})
    def side(codes, reqs):
        chk = check_plan(s, codes) if codes else {"courses": [], "total_credits": 0}
        return {"courses": [{"code": r["code"], "credits": r["credits"], "prereq": prereq_label(r),
                             "missing": r["missing"], "grade_check": r.get("grade_check", []),
                             "already_taken": r["already_taken"] or r["code"] in s.in_progress} for r in chk["courses"]],
                "total_credits": chk["total_credits"], "requirements": list(reqs.values())}
    return {"draft": side(draft, a), "scenario": side(scenario, b),
            "removed": [c for c in draft if c not in scenario], "added": [c for c in scenario if c not in draft],
            "requirement_changes": changes, "target_credits": s.target_credits,
            "target_quarter": s.target_quarter or PLANNING_QUARTER, "has_section_times": target_has_sections(s)}
