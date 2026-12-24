"""Multi-year roadmaps: every remaining requirement placed quarter by quarter, until graduation.

No AI here. Plans are built and checked by code (prerequisites, usual quarters, credit loads,
requirement coverage), so every plan the app shows is valid on paper. The AI only compares and
explains the plans this file builds.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import checks
from checks import COURSES, REQUIREMENTS, PLAN_ORDER, Student, credits_of

TOTAL_CREDITS = int(REQUIREMENTS.get("total_credits", 180))
NSC_TARGET = 45
ELECTIVE_CREDITS = 39
DEFAULT_GRAD = "Spring 2030"

# ---------------------------------------------------------------- quarters

SEASONS = ["Winter", "Spring", "Summer", "Autumn"]           # calendar order inside one year
LETTER = {"Autumn": "A", "Winter": "W", "Spring": "Sp", "Summer": "S"}


def q_index(name: str) -> int:
    m = re.match(r"^\s*(Winter|Spring|Summer|Autumn|Fall)\s+(\d{4})\s*$", str(name), re.I)
    if not m:
        raise ValueError(f"Not a quarter: {name!r}")
    season = m.group(1).capitalize().replace("Fall", "Autumn")
    return int(m.group(2)) * 4 + SEASONS.index(season)


def q_name(i: int) -> str:
    return f"{SEASONS[i % 4]} {i // 4}"


def q_season(i: int) -> str:
    return SEASONS[i % 4]


def offered_seasons(code: str) -> set[str] | None:
    """{'Autumn', 'Winter', ...} from the catalog's 'AWSpS', or None when we don't know."""
    raw = (COURSES.get(code) or {}).get("offered")
    if not raw:
        return None
    out = set()
    for tok in re.findall(r"Sp|A|W|S", raw):
        out.add({"A": "Autumn", "W": "Winter", "Sp": "Spring", "S": "Summer"}[tok])
    return out or None


# ---------------------------------------------------------------- what to schedule

@dataclass
class Item:
    id: str
    title: str
    credits: int
    kind: str                     # course | gen_ed | nsc | elective | prof | capstone | free
    requirement: str
    code: str | None = None       # real UW course code, None for a placeholder slot
    after: list[str] = field(default_factory=list)   # item ids that must come in an earlier quarter
    seasons: set[str] | None = None                  # None = any regular quarter
    major_only: bool = False      # needs placement into ECE first
    depth: int = 0                # longest chain of later required courses (bigger = schedule sooner)
    order: int = 99               # position in the official sample plan
    priority: int = 1             # 0 = needed for placement, 1 = normal, 2 = only recommended
    notes: list[str] = field(default_factory=list)

    @property
    def technical(self) -> bool:
        return self.kind in ("course", "elective", "prof", "capstone")

    def out(self) -> dict:
        return {"id": self.id, "code": self.code, "title": self.title, "credits": self.credits, "kind": self.kind,
                "requirement": self.requirement, "notes": list(self.notes)}


@dataclass
class Options:
    start: str = checks.PLANNING_QUARTER
    grad: str = DEFAULT_GRAD
    summers: bool = False
    gen_ed_done: dict = field(default_factory=dict)   # {"A&H": 5, "SSc": 0, "DIV": 5, "W": 0, "NSc": 0}
    extra_credits: int = 0                             # AP/transfer/other credits not in the course list


def options_from(raw: dict | None) -> Options:
    raw = raw or {}
    o = Options()
    if raw.get("start"):
        o.start = q_name(q_index(raw["start"]))
    if raw.get("grad"):
        o.grad = q_name(q_index(raw["grad"]))
    o.summers = bool(raw.get("summers"))
    ged = raw.get("gen_ed_done") or {}
    o.gen_ed_done = {k: max(0, int(float(ged.get(k) or 0))) for k in ("A&H", "SSc", "A&H or SSc", "DIV", "W", "NSc")}
    try:
        o.extra_credits = max(0, int(float(raw.get("extra_credits") or 0)))
    except (TypeError, ValueError):
        o.extra_credits = 0
    return o


def _done(s: Student) -> set[str]:
    """Completed plus in progress (in-progress courses finish before the roadmap starts)."""
    return set(s.completed) | set(s.in_progress)


def _pick_one_of(item: dict, have: set[str]) -> str | None:
    """Course to plan for a 'one of' requirement, or None when one is already done/planned."""
    if any(c in have for c in item["courses"]):
        return None
    return next((c for c in item["courses"] if c in COURSES or c in checks.EXTRA_CREDITS), item["courses"][0])


def _slots(total: int, size: int = 5) -> list[int]:
    """Split credits into course-sized slots as evenly as possible: 38 -> 5,5,5,5,5,5,4,4."""
    if total <= 0:
        return []
    n = -(-total // size)
    base, extra = divmod(total, n)
    return [base + 1] * extra + [base] * (n - extra)


def build_items(s: Student, o: Options) -> tuple[list[Item], dict]:
    """Everything still needed for the degree, as schedulable items. Also returns a credit summary."""
    have = _done(s)
    items: list[Item] = []
    by_code: dict[str, Item] = {}
    english_done = s.english_comp_done or "ENGL 131" in s.in_progress

    def add_course(code: str, requirement: str):
        if code in have or code in by_code:
            return
        c = COURSES.get(code)
        it = Item(id=code, code=code, title=c["title"] if c else code, credits=credits_of(code) or 1,
                  kind="course", requirement=requirement, seasons=offered_seasons(code),
                  order=PLAN_ORDER.get(code, 99))
        if c and not c.get("offered"):
            it.notes.append("Usual quarters aren't in our data; check MyPlan.")
        if code.startswith("E E ") or checks._level(code) >= 300:
            it.major_only = not s.in_major
        items.append(it)
        by_code[code] = it

    # 1) named courses: placement first, then graduation groups (skip electives/capstone, handled below)
    planned = set(have)
    groups = [("ECE placement", i) for i in REQUIREMENTS["placement"]["items"]]
    groups += [(g["group"].split(" (")[0], i) for g in REQUIREMENTS["graduation"] for i in g["items"]]
    for label, item in groups:
        if label in ("Advanced ECE Electives", "Capstone") or item["type"] not in ("one_of", "all", "sequence"):
            continue
        if item["type"] == "one_of":
            pick = _pick_one_of(item, planned)
            todo = [pick] if pick else []
        elif item["type"] == "all":
            todo = [c for c in item["courses"] if c not in planned]
        else:
            opt = max(item["options"], key=lambda op: sum(c in planned for c in op))
            todo = [c for c in opt if c not in planned]
        for code in todo:
            add_course(code, f"{label}: {item['label']}")
            planned.add(code)

    if not s.in_major:
        for it in items:
            if it.requirement.startswith("ECE placement"):
                it.priority = 0

    # recommended preparation the catalog names (e.g. CSE 122 before CSE 123), counted as free-elective credit
    for it in list(items):
        rec = (COURSES.get(it.code or "") or {}).get("recommended")
        if rec and rec in COURSES and rec not in planned:
            add_course(rec, f"Recommended before {it.code} (counts as elective credit)")
            it.after.append(rec)
            planned.add(rec)

    # 2) prerequisite links between planned courses; a group none of whose options is in the plan is "outside"
    for it in [i for i in items if i.code in COURSES]:
        for grp in COURSES[it.code]["prereq"]:
            options = [o_ if isinstance(o_, list) else [o_] for o_ in grp["any_of"]]
            if any(all(c in have for c in op) for op in options):
                continue
            inplan = [op for op in options if all(c in planned for c in op)]
            if not inplan:
                need = " or ".join(" + ".join(op) for op in options)
                alt = f" (or {grp['alt']})" if grp.get("alt") else ""
                it.notes.append(f"Needs {need}{alt}, which isn't in this plan; check placement or credit.")
                continue
            op = min(inplan, key=lambda op: len([c for c in op if c not in have]))
            for c in op:
                if c in by_code and c != it.code:
                    tag = c + ("~" if grp["concurrent_ok"] else "")   # ~ = same quarter allowed
                    it.after.append(tag)

    # 3) gen-ed and category requirements as placeholder slots
    def slots(prefix, label, total, kind="gen_ed", title=None):
        for n, cr in enumerate(_slots(total), 1):
            iid = f"{prefix}{n}"
            items.append(Item(id=iid, title=title or label, credits=cr, kind=kind, requirement=label,
                              order=40 + n))
    if not english_done and not any(i.code == "ENGL 131" for i in items):
        items.append(Item(id="COMP", title="English Composition (e.g. ENGL 131)", credits=5, kind="gen_ed",
                          requirement="English Composition (placement and graduation)", order=2,
                          priority=0 if not s.in_major else 1))
    ged = o.gen_ed_done
    slots("AH", "Arts & Humanities (A&H)", max(0, 10 - ged.get("A&H", 0)))
    slots("SS", "Social Sciences (SSc)", max(0, 10 - ged.get("SSc", 0)))
    slots("AHS", "Additional A&H or SSc", max(0, 4 - ged.get("A&H or SSc", 0)))
    slots("DIV", "Diversity (DIV)", max(0, 5 - ged.get("DIV", 0)))
    slots("W", "Additional writing (W)", max(0, 3 - ged.get("W", 0)))
    for i in items:
        if i.id.startswith("DIV") or i.id.startswith("W"):
            i.notes.append("A course can often count for this and A&H/SSc at once; check DARS.")

    # natural sciences to 45 credits
    def nsc(code):
        return credits_of(code) if "NSc" in ((COURSES.get(code) or {}).get("areas") or []) else 0
    nsc_have = sum(nsc(c) for c in have) + sum(nsc(i.code) for i in items if i.code) + ged.get("NSc", 0)
    if nsc_have < NSC_TARGET:
        for n, cr in enumerate(_slots(NSC_TARGET - nsc_have), 1):
            items.append(Item(id=f"NSC{n}", title="Approved natural science (NSc)", credits=cr, kind="nsc",
                              requirement="Natural sciences to 45 credits (approved list)", order=60 + n,
                              notes=["Pick from ECE's approved NSc list with an adviser."]))

    # 4) advanced electives, professional issues, capstone (placeholders, chosen with an adviser)
    core = [c for c in ("E E 215", "E E 242", "E E 271") if c in by_code]
    prof_done = any(c in have for c in ("E E 397", "E E 398", "E E 406", "E E 418"))
    elec_left = ELECTIVE_CREDITS - (0 if prof_done else 1)
    elec_done = sum(credits_of(c) for c in have if c.startswith("E E ") and checks._level(c) >= 300
                    and c not in ("E E 393",))
    elec_left = max(0, elec_left - elec_done)
    if not prof_done:
        items.append(Item(id="PROF", title="Professional issues (E E 397/398/406/418)", credits=1, kind="prof",
                          requirement="Advanced ECE Electives: Professional Issues", major_only=not s.in_major,
                          after=[c for c in ("E E 215",) if c in by_code], order=80))
    for n, cr in enumerate(_slots(elec_left), 1):
        items.append(Item(id=f"ELEC{n}", title="Advanced ECE elective (300/400-level E E)", credits=cr,
                          kind="elective", requirement="Advanced ECE Electives (39 cr, 20 at 400-level)",
                          major_only=not s.in_major, after=list(core), order=80 + n))
    cap_done = any(all(c in have for c in op) for op in
                   next(i for g in REQUIREMENTS["graduation"] for i in g["items"] if i["id"] == "capstone")["options"])
    if not cap_done:
        pre = core + [c for c in ("E E 280",) if c in by_code] + [f"ELEC{n}" for n in (1, 2, 3)
                                                                   if any(i.id == f"ELEC{n}" for i in items)]
        items.append(Item(id="CAP1", title="Capstone, part 1 (choose with an adviser)", credits=4, kind="capstone",
                          requirement="Capstone", major_only=not s.in_major, after=pre, order=95,
                          seasons={"Winter", "Autumn"}))
        items.append(Item(id="CAP2", title="Capstone, part 2", credits=4, kind="capstone", requirement="Capstone",
                          major_only=not s.in_major, after=["CAP1"], order=96, seasons={"Winter", "Spring"}))

    # 5) depth = longest chain of items that wait on this one
    ids = {i.id: i for i in items}
    children: dict[str, list[str]] = {i.id: [] for i in items}
    for i in items:
        for a in i.after:
            a = a.rstrip("~")
            if a in children:
                children[a].append(i.id)
    memo: dict[str, int] = {}

    def depth(iid, seen=()):
        if iid in memo:
            return memo[iid]
        d = 0 if iid in seen else max((1 + depth(c, seen + (iid,)) for c in children[iid]), default=0)
        memo[iid] = d
        return d
    for i in items:
        i.depth = depth(i.id)

    done_credits = sum(credits_of(c) for c in have) + o.extra_credits
    planned_credits = sum(i.credits for i in items)
    free = max(0, TOTAL_CREDITS - done_credits - planned_credits)
    for n, cr in enumerate(_slots(free), 1):
        items.append(Item(id=f"FREE{n}", title="Free elective (any course)", credits=cr, kind="free",
                          requirement=f"Total of {TOTAL_CREDITS} credits", order=120 + n))
    summary = {"done_credits": done_credits, "planned_credits": planned_credits + free,
               "total_required": TOTAL_CREDITS, "free_elective_credits": free}
    return [ids.get(i.id, i) for i in items], summary


# ---------------------------------------------------------------- scheduling

STRATEGIES = {
    "balanced": {"name": "Balanced", "tech_cap": 11, "load": 0, "summers": False,
                 "about": "Steady 15-credit quarters with major courses and gen-eds mixed every quarter."},
    "tech_first": {"name": "Major courses first", "tech_cap": 99, "load": 0, "summers": False,
                   "about": "Takes required ECE courses as early as prerequisites allow; gen-eds fill in later."},
    "lighter": {"name": "Lighter quarters + summers", "tech_cap": 10, "load": -3, "summers": True,
                "about": "About 12-13 credits in regular quarters, with summer quarters used for gen-eds and electives."},
    "early": {"name": "Graduate early", "tech_cap": 13, "load": 3, "summers": True,
              "about": "Heavier 17-18 credit quarters plus summers to finish as early as the rules allow."},
}


def _earliest_major(s: Student, start: int) -> int:
    """Not yet placed into ECE: E E courses start the Autumn after placement (decided in July after the
    first year). We assume the roadmap starts during the first year, so that is the next Autumn after it."""
    if s.in_major:
        return start
    i = start + 1
    while q_season(i) != "Autumn":
        i += 1
    return i


def _capacity(o: Options, use_summers: bool) -> tuple[int, int]:
    """(regular quarters, summer quarters) from the start quarter through the target graduation quarter."""
    reg = summ = 0
    for i in range(q_index(o.start), q_index(o.grad) + 1):
        if q_season(i) == "Summer":
            summ += use_summers
        else:
            reg += 1
    return reg, summ


SUMMER_CAP = 10


def schedule(items: list[Item], s: Student, o: Options, strategy: str, target: int,
             tech_extra: int = 0, load_extra: int = 0) -> dict:
    st = dict(STRATEGIES[strategy])
    st["tech_cap"] += tech_extra
    st["load"] += load_extra
    start, grad = q_index(o.start), q_index(o.grad)
    use_summers = o.summers or st["summers"]
    remaining = sum(i.credits for i in items)
    reg, summ = _capacity(o, use_summers)
    needed = -(-max(0, remaining - SUMMER_CAP * summ) // max(1, reg))   # credits per regular quarter to finish on time
    load = max(10, min(20, target + st["load"]))
    if strategy != "early":
        load = max(load, min(18, needed + load_extra))   # stretch a little rather than graduate late
    major_from = _earliest_major(s, start)
    mix = strategy in ("balanced", "lighter")
    placed: dict[str, int] = {}
    quarters: list[dict] = []
    left = sorted(items, key=lambda i: (i.priority, -i.depth, i.order, i.id))
    q = start
    limit = grad + 8   # never loop forever: at most two extra years
    while left and q <= limit:
        season = q_season(q)
        is_summer = season == "Summer"
        if is_summer and not use_summers:
            q += 1
            continue
        cap = SUMMER_CAP if is_summer else load
        chosen: list[Item] = []
        credits = tech = 0

        def ready(it: Item) -> bool:
            if it.major_only and q < major_from:
                return False
            if it.code:
                seasons = it.seasons or {"Autumn", "Winter", "Spring"}
            else:
                seasons = it.seasons or {"Autumn", "Winter", "Spring", "Summer"}   # placeholders: any course works
            if season not in seasons:
                return False
            if is_summer and it.technical and strategy != "early":
                return False   # summers are for gen-eds and electives unless graduating early
            for a in it.after:
                same_ok = a.endswith("~")
                a = a.rstrip("~")
                if a in placed and placed[a] < q:
                    continue
                if same_ok and any(c.id == a for c in chosen):
                    continue
                return False
            return True

        def take(it: Item):
            nonlocal credits, tech
            chosen.append(it)
            left.remove(it)
            credits += it.credits
            tech += it.credits if it.technical else 0

        # 1) major courses up to the strategy's cap, most-blocking first
        gen_left = mix and any(not x.technical and x.kind != "free" for x in left)
        room = cap - (4 if gen_left else 0)          # when mixing, keep room for one gen-ed course
        for it in [x for x in left if x.technical or x.priority == 0]:
            limit_ = cap if it.priority == 0 else room
            if credits + it.credits > limit_ + (1 if credits else 0) or len(chosen) >= 5:
                continue
            if tech + it.credits > st["tech_cap"] and tech > 0 and it.priority > 0:
                continue
            if ready(it):
                take(it)
        # 2) fill the rest: gen-eds first when mixing, then anything that fits; free electives last
        rest = sorted(left, key=lambda x: (x.priority > 0, (x.technical if mix else False), x.kind == "free",
                                           -x.depth, x.order))
        for it in rest:
            if credits >= cap or len(chosen) >= 5:
                break
            if credits + it.credits > cap + (1 if credits >= cap - 3 else 0):
                continue
            if ready(it):
                take(it)
        for it in chosen:
            placed[it.id] = q
        if chosen:
            quarters.append({"name": q_name(q), "credits": credits,
                             "items": [it.out() for it in sorted(chosen, key=lambda x: (not x.technical, x.order))]})
        q += 1
    return {"quarters": quarters, "unplaced": [i.out() for i in left], "load": load}


def schedule_on_time(items: list[Item], s: Student, o: Options, strategy: str, target: int) -> dict:
    """Try the strategy as written; if it runs past the target graduation, allow a bit more major
    coursework per quarter, then a slightly heavier load, until it fits (or keep the best attempt)."""
    grad = q_index(o.grad)
    best = None
    for load_extra in (0, 1, 2, 3):
        for tech_extra in (0, 2, 4, 6, 8):
            plan = schedule(items, s, o, strategy, target, tech_extra, load_extra)
            end = q_index(plan["quarters"][-1]["name"]) if plan["quarters"] else 0
            if not plan["unplaced"] and end <= grad:
                return plan
            if best is None or (len(plan["unplaced"]), end) < best[0]:
                best = ((len(plan["unplaced"]), end), plan)
    return best[1]


def _placement_ready(quarters: list[dict], s: Student) -> str | None:
    """Quarter by which every placement requirement is planned (None = all done before the roadmap)."""
    when = {}
    for qd in quarters:
        for x in qd["items"]:
            when.setdefault(x["code"] or x["id"], q_index(qd["name"]))
    have = _done(s)
    if s.in_major:
        return None
    last = None
    for item in REQUIREMENTS["placement"]["items"]:
        if item["type"] == "category":
            if s.english_comp_done or "ENGL 131" in have:
                continue
            opts = [when.get("COMP"), when.get("ENGL 131")]
        else:
            if any(c in have for c in item["courses"]):
                continue
            opts = [when.get(c) for c in item["courses"]]
        opts = [x for x in opts if x is not None]
        if not opts:
            return "not planned"
        last = max(last or 0, min(opts))
    return q_name(last) if last else None


def summarize(plan: dict, s: Student, o: Options, base: dict) -> dict:
    qs = plan["quarters"]
    loads = [q["credits"] for q in qs if not q["name"].startswith("Summer")]
    grad_q = qs[-1]["name"] if qs else o.start
    total = base["done_credits"] + sum(q["credits"] for q in qs)
    return {"graduation": grad_q, "on_time": q_index(grad_q) <= q_index(o.grad) and not plan["unplaced"],
            "quarters": len(qs), "summers": sum(q["name"].startswith("Summer") for q in qs),
            "max_load": max(loads, default=0), "min_load": min(loads, default=0),
            "avg_load": round(sum(loads) / len(loads), 1) if loads else 0,
            "total_credits": total, "placement_courses_done_by": _placement_ready(qs, s),
            "unplaced": len(plan["unplaced"])}


def build_roadmaps(s: Student, o: Options) -> dict:
    items, base = build_items(s, o)
    plans = []
    for key in ("balanced", "tech_first", "lighter", "early"):
        plan = schedule_on_time(items, s, o, key, s.target_credits)
        summ = summarize(plan, s, o, base)
        plans.append({"id": key, "name": STRATEGIES[key]["name"], "about": STRATEGIES[key]["about"],
                      **plan, "summary": summ, "issues": check_roadmap(s, o, plan["quarters"])["issues"]})
    # "Graduate early" is only worth showing if it actually finishes earlier
    bal = q_index(plans[0]["summary"]["graduation"])
    plans = [p for p in plans if p["id"] != "early" or q_index(p["summary"]["graduation"]) < bal]
    return {"start": o.start, "grad_target": o.grad, "credits": base, "plans": plans,
            "disclaimer": "Draft roadmap from the UW catalog and usual quarters offered. Placeholder slots "
                          "(gen-eds, electives, capstone) are chosen with an adviser. Confirm in DARS and MyPlan."}


# ---------------------------------------------------------------- checking an edited roadmap

PLACEMENT_CODES = {c for i in REQUIREMENTS["placement"]["items"] for c in i.get("courses", [])
                   if i["id"] != "pick"}


def check_roadmap(s: Student, o: Options, quarters: list[dict]) -> dict:
    """Problems in a (possibly hand-edited) roadmap: order, quarters offered, loads, missing requirements."""
    issues: list[dict] = []
    have = _done(s)
    when: dict[str, int] = {}
    for qd in quarters:
        qi = q_index(qd["name"])
        for x in qd.get("items", []):
            when[x.get("code") or x["id"]] = qi
    start = q_index(o.start)
    major_from = _earliest_major(s, start)

    for qd in quarters:
        qi, season = q_index(qd["name"]), q_season(q_index(qd["name"]))
        credits = sum(int(x.get("credits") or 0) for x in qd.get("items", []))
        if credits > 20:
            issues.append({"quarter": qd["name"], "level": "warn",
                           "text": f"{credits} credits is a very heavy load (UW needs approval above 20)."})
        if season != "Summer" and 0 < credits < 12:
            issues.append({"quarter": qd["name"], "level": "info",
                           "text": f"{credits} credits is below full-time (12); check financial aid rules."})
        for x in qd.get("items", []):
            code = x.get("code")
            if not code:
                continue
            seasons = offered_seasons(code)
            if seasons and season not in seasons:
                issues.append({"quarter": qd["name"], "code": code, "level": "error",
                               "text": f"{code} isn't usually offered in {season} (usually: "
                                       f"{', '.join(sorted(seasons))})."})
            if not s.in_major and qi >= major_from and code in PLACEMENT_CODES:
                issues.append({"quarter": qd["name"], "code": code, "level": "warn",
                               "text": f"{code} counts for ECE placement, which is decided after "
                                       f"{q_name(major_from - 2)}. Planning it later may delay placement."})
            if not s.in_major and qi < major_from and (code.startswith("E E ") or checks._level(code) >= 300):
                issues.append({"quarter": qd["name"], "code": code, "level": "error",
                               "text": f"{code} needs placement into ECE first (from {q_name(major_from)})."})
            c = COURSES.get(code)
            for grp in (c or {}).get("prereq", []):
                options = [op if isinstance(op, list) else [op] for op in grp["any_of"]]

                def ok(op):
                    return all(cc in have or (cc in when and (when[cc] < qi or (grp["concurrent_ok"] and when[cc] == qi)))
                               for cc in op)
                if any(ok(op) for op in options):
                    continue
                inplan = [op for op in options if all(cc in have or cc in when for cc in op)]
                if inplan:
                    need = " or ".join(" + ".join(op) for op in options)
                    issues.append({"quarter": qd["name"], "code": code, "level": "error",
                                   "text": f"{code} comes before its prerequisite ({need})."})

    # requirement coverage: every named course requirement still has a course somewhere
    planned = have | set(when)
    groups = [("ECE placement", i) for i in REQUIREMENTS["placement"]["items"]]
    groups += [(g["group"].split(" (")[0], i) for g in REQUIREMENTS["graduation"] for i in g["items"]]
    kinds_present = {x.get("kind") for qd in quarters for x in qd.get("items", [])}
    for label, item in groups:
        if label in ("Advanced ECE Electives", "Capstone") and (kinds_present & {"prof", "elective", "capstone"}):
            continue   # planned as placeholder slots, chosen with an adviser
        if item["type"] == "one_of" and not any(c in planned for c in item["courses"]):
            issues.append({"level": "error", "text": f"Missing {label}: {item['label']}."})
        elif item["type"] == "all":
            for c in item["courses"]:
                if c not in planned:
                    issues.append({"level": "error", "text": f"Missing {label}: {c}."})
        elif item["type"] == "sequence":
            if not any(all(c in planned for c in op) for op in item["options"]):
                issues.append({"level": "error", "text": f"Missing {label}: {item['label']}."})
    total = sum(credits_of(c) for c in have) + o.extra_credits + sum(
        int(x.get("credits") or 0) for qd in quarters for x in qd.get("items", []))
    if total < TOTAL_CREDITS:
        issues.append({"level": "error", "text": f"Only {total} of {TOTAL_CREDITS} credits are planned."})
    kinds = {}
    for qd in quarters:
        for x in qd.get("items", []):
            kinds[x.get("kind")] = kinds.get(x.get("kind"), 0) + int(x.get("credits") or 0)
    if kinds.get("elective", 0) + kinds.get("prof", 0) and kinds.get("elective", 0) + kinds.get("prof", 0) < 30:
        issues.append({"level": "warn", "text": "Fewer advanced ECE elective credits than the 39 required."})
    return {"issues": issues, "total_credits": total,
            "graduation": quarters[-1]["name"] if quarters else None}
