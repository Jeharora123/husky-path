"""Course updates from the chat: "I finished MATH 124 with a 3.7 and I'm taking CSE 123 now".

Rule-based on purpose: a wrong update to someone's courses is worse than a missed one, so a sentence only
changes the profile when it clearly says what happened. Questions and hypotheticals ("can I take CSE 311?",
"what if I took MATH 126?") never change anything.

extract(message) -> {"completed": {code: grade|None}, "in_progress": [codes], "remove": [codes],
                     "plan_add": [codes], "has_question": bool}
apply(profile, edits) -> (new_profile, summary)   # summary lists what actually changed
"""
from __future__ import annotations

import re

import checks

# Departments we recognise even when typed in lower case ("math 124"). Anything typed in CAPITALS is also
# accepted, so courses outside our data (HIST 111, PSYCH 101) can still be added from a transcript-style message.
_MULTI = ["E E", "GEN ST", "IND E", "CHEM E", "POL S", "ATM S", "Q SCI", "B H", "B BIO", "T BIOL", "A A", "M E"]
_KNOWN = {c.rsplit(" ", 1)[0] for c in checks.COURSES} | set(_MULTI) | {
    "ENGL", "HIST", "PSYCH", "ECON", "PHIL", "COM", "ART", "MUSIC", "SOC", "ANTH", "INFO", "LING", "ASTR", "ESS",
    "OCEAN", "GEOG", "SPAN", "FRENCH", "GERMAN", "JAPAN", "CHIN", "KOREAN", "ARCH", "DRAMA", "CLAS", "GWSS", "AES",
    "AFRAM", "LSJ", "CHID", "ENVIR", "BIOEN", "HCDE", "DESIGN", "DXARTS", "ARTH", "NUTR", "CEE", "MSE", "ME", "AA",
    "BIOST", "NURS", "EDUC", "JSIS", "CMS", "ENTRE", "ACCTG", "FIN", "MKTG", "MGMT", "OPMGT", "STAT", "AMATH"}
_STOP = {"IN", "A", "AN", "THE", "AND", "OR", "OF", "GOT", "TO", "FOR", "ME", "MY", "IS", "WAS", "IT", "AT", "ON",
         "WITH", "ALSO", "PLUS", "THAN", "NOW", "I", "IM", "AM", "ARE", "BE", "TOOK", "TAKE", "TAKING", "ROOM", "UNTIL",
         "BY", "FROM", "ABOUT", "AROUND", "LIKE", "ONLY", "JUST", "OUT", "OFF", "UP", "SO", "BUT", "YES", "NO"}
_SPACED = {d.replace(" ", ""): d for d in _MULTI}

_DEPT = r"(?:" + "|".join(re.escape(d).replace(r"\ ", r"\s?") for d in _MULTI) + r"|[A-Za-z&]{2,6})"
_CODE = re.compile(r"\b(" + _DEPT + r")\s?(\d{3})(?![\d.])")
_CONT = re.compile(r"\s*(?:,|/|&|\band\b|\bor\b)\s*(\d{3})(?![\d.])")   # "MATH 124, 125 and 126"
_GRADE_AFTER = re.compile(r"\s*(?:\(|\bwith\s+(?:an?\s+)?|:|-|\bgot\s+(?:an?\s+)?)?\s*([0-4]\.\d{1,2})(?!\d)\)?")
_GRADE_BEFORE = re.compile(r"\b([0-4]\.\d{1,2})\s+(?:in|for|on)\s*$")

_QUESTION_START = re.compile(r"^\s*(?:and\s+|so\s+|also\s+|but\s+)?(?:what|which|when|where|why|how|who|can|could|should|"
                             r"would|will|do|does|did|is|are|am|was|were|may|might|shall|any|tell me|help|suggest|"
                             r"recommend|give me|show me|plan my|find)\b", re.I)
_HYPOTHETICAL = re.compile(r"\b(?:if|what if|suppose|assuming|plan(?:ning)? to|want to|wanna|going to|gonna|hope to|"
                           r"thinking (?:about|of)|might|maybe|should i|can i|could i|would i|will i|next quarter|"
                           r"next year|in the future)\b", re.I)
_REQUESTY = re.compile(r"\b(?:what|which|should|suggest|recommend|help|plan my|next|need|when|can i|could i|"
                       r"how|why|explain|compare|ready|tell me|show me)\b", re.I)

# Order matters: removal phrases contain "taken"/"take", so they are matched (and masked) first.
_KINDS = [
    ("remove", r"\b(?:remove|delete|drop(?:ped)?|take off|get rid of|didn'?t take|did not take|haven'?t taken|"
               r"have not taken|never took|not taken|withdrew(?: from)?|failed|didn'?t pass|did not pass|"
               r"didn'?t finish|did not finish|not taking|no longer taking|stopped taking|dropped out of)\b"),
    ("plan_add", r"\b(?:add|put)\b(?=[^.;]*\b(?:to|in|into|on)\s+(?:my\s+|the\s+)?(?:plan|draft|schedule|cart)\b)"),
    ("in_progress", r"\b(?:i'?m taking|i am taking|im taking|currently taking|currently in|currently enrolled in|"
                    r"enrolled in|i'?m in|i am in|taking (?:it )?(?:now|right now|this quarter)|in progress|"
                    r"this quarter|right now|currently|taking)\b"),
    ("completed", r"\b(?:took|taken|finished|completed|passed|done with|did|got|have credit for|ap credit|"
                  r"credit for|already have|already did|already took|done|aced)\b"),
    ("add", r"\b(?:add|put)\b"),
]
_TO_PLAN = re.compile(r"\b(?:to|in|into|on)\s+(?:my\s+|the\s+)?(?:plan|draft|schedule|cart)\b", re.I)
_KIND_RES = [(k, re.compile(p, re.I)) for k, p in _KINDS]


def _norm(dept: str, num: str) -> str | None:
    raw = re.sub(r"\s+", " ", dept.strip())
    up = raw.upper()
    squashed = up.replace(" ", "")
    if up in _STOP:
        return None
    if squashed in _SPACED:
        up = _SPACED[squashed]
    elif up not in _KNOWN and not raw.isupper():
        return None   # lower-case words that aren't departments: "room 101", "chapter 302"
    return checks.normalize_code(f"{up} {num}")


def _codes(clause: str) -> list[tuple[int, str, float | None]]:
    """(position, code, grade) for each course code in a clause."""
    out, pos = [], 0
    while True:
        m = _CODE.search(clause, pos)
        if not m:
            break
        code = _norm(m.group(1), m.group(2))
        end = m.end()
        if code:
            dept = code.rsplit(" ", 1)[0]
            found = [(m.start(), code, end)]
            while True:   # "MATH 124, 125 and 126"
                c = _CONT.match(clause, end)
                if not c:
                    break
                end = c.end()
                found.append((c.start(1), checks.normalize_code(f"{dept} {c.group(1)}"), end))
            for start, cd, e in found:
                g = _GRADE_AFTER.match(clause, e)
                grade = float(g.group(1)) if g and len(found) == 1 else None
                if grade is None:
                    b = _GRADE_BEFORE.search(clause[:start])
                    grade = float(b.group(1)) if b else None
                out.append((start, cd, grade))
        pos = max(end, m.start() + 1)
    return out


def _keywords(clause: str) -> list[tuple[int, str]]:
    text, out = clause, []
    for kind, rx in _KIND_RES:
        for m in rx.finditer(text):
            out.append((m.start(), kind))
            text = text[:m.start()] + " " * (m.end() - m.start()) + text[m.end():]   # mask so "taken" in "haven't taken" isn't reused
    return sorted(out)


def _split(message: str) -> list[list[str]]:
    """Sentences (split on . ! ? ; and new lines, but not inside grades like 3.7), each split into clauses."""
    sentences = re.split(r"\.(?!\d)|(?<!\d)\.|!|\?|;|\n", message)
    # a comma before a bare number continues a list ("MATH 124, 125 and 126"), so it doesn't split the clause
    return [[c for c in re.split(r",(?!\s*\d{3}\b)|\band\b(?!\s*\d{3}\b)|\bbut\b|\bthough\b|\balthough\b", s) if c.strip()]
            for s in sentences if s.strip()]


def extract(message: str) -> dict:
    out = {"completed": {}, "in_progress": [], "remove": [], "plan_add": [], "has_question": False, "question": ""}
    asked = []
    text = str(message or "")
    if "?" in text:
        out["has_question"] = True
    for sentence in _split(text):
        inherited = None
        whole = " ".join(sentence)
        to_plan = bool(re.search(r"\b(?:add|put)\b", whole, re.I) and _TO_PLAN.search(whole))
        for clause in sentence:
            if _QUESTION_START.match(clause) or _HYPOTHETICAL.search(clause):
                out["has_question"] = True   # a question or a hypothetical: answer it, change nothing
                asked.append(clause.strip())
                inherited = None
                continue
            codes = _codes(clause)
            kws = _keywords(clause)
            if not codes:
                if _REQUESTY.search(clause):
                    out["has_question"] = True
                    asked.append(clause.strip())
                if kws:
                    inherited = kws[-1][1]
                continue
            if _REQUESTY.search(clause[codes[-1][0]:]):
                out["has_question"] = True
                asked.append(clause[codes[-1][0]:].strip())
            for pos, code, grade in codes:
                before = [k for p, k in kws if p < pos]
                after = [k for p, k in kws if p > pos]
                kind = before[-1] if before else (after[0] if after else inherited)
                if kind is None and grade is not None:
                    kind = "completed"
                if kind is None:
                    continue
                if kind in ("add", "plan_add"):
                    kind = "plan_add" if to_plan else "completed"
                if kind == "remove":
                    out["remove"].append(code)
                elif kind == "plan_add":
                    out["plan_add"].append(code)
                elif kind == "in_progress" and grade is None:
                    out["in_progress"].append(code)
                else:
                    out["completed"][code] = grade if grade is not None else out["completed"].get(code)
            if kws:
                inherited = kws[-1][1]
    out["question"] = " ".join(asked)   # the question part alone, without the course updates
    for key in ("in_progress", "remove", "plan_add"):
        out[key] = list(dict.fromkeys(out[key]))
    out["in_progress"] = [c for c in out["in_progress"] if c not in out["completed"]]
    return out


def has_edits(e: dict) -> bool:
    return bool(e["completed"] or e["in_progress"] or e["remove"] or e["plan_add"])


def _fmt(code: str, grade: float | None) -> str:
    return f"{code} {grade:g}" if grade is not None else code


def apply(profile: dict, e: dict) -> tuple[dict, dict]:
    """Returns the updated profile and what changed: {"completed": [...], "in_progress": [...], "removed": [...]}"""
    done = dict(checks._parse_course_list(profile.get("completed")))
    now = [c for c, _ in checks._parse_course_list(profile.get("in_progress"))]
    changed = {"completed": [], "in_progress": [], "removed": []}
    for code in e["remove"]:
        if code in done or code in now:
            done.pop(code, None)
            now = [c for c in now if c != code]
            changed["removed"].append(code)
    for code, grade in e["completed"].items():
        old = done.get(code, "missing")
        if old == "missing" or (grade is not None and old != grade) or code in now:
            done[code] = grade if grade is not None else (None if old == "missing" else old)
            now = [c for c in now if c != code]
            changed["completed"].append(_fmt(code, done[code]))
    for code in e["in_progress"]:
        if code not in now and code not in done:
            now.append(code)
            changed["in_progress"].append(code)
    new = dict(profile)
    new["completed"] = ", ".join(_fmt(c, g) for c, g in done.items())
    new["in_progress"] = ", ".join(now)
    return new, changed


def summary_text(changed: dict, plan_added: list[str], plan_unknown: list[str]) -> str:
    parts = []
    if changed["completed"]:
        parts.append("**Marked as completed:** " + ", ".join(changed["completed"]))
    if changed["in_progress"]:
        parts.append("**Taking now:** " + ", ".join(changed["in_progress"]))
    if changed["removed"]:
        parts.append("**Removed from your courses:** " + ", ".join(changed["removed"]))
    if plan_added:
        parts.append("**Added to your draft plan:** " + ", ".join(plan_added))
    if plan_unknown:
        parts.append("Not added to the plan (not in our UW course data): " + ", ".join(plan_unknown))
    return "\n".join(f"- {p}" for p in parts)
