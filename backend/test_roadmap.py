"""Roadmap tests. Run with:  pytest -q   (from the backend/ folder)"""
from fastapi.testclient import TestClient

import ai
import app as app_module
import checks
import roadmap as rm

FIRST_YEAR = {"completed": "MATH 124 3.5, CHEM 142, ENGR 101", "in_progress": "MATH 125, CSE 121, ENGL 131", "credits": 15}
client = TestClient(app_module.app)


def build(profile=FIRST_YEAR, **opts):
    s = checks.student_from_profile(profile)
    return s, rm.options_from({"start": "Spring 2027", **opts}), rm.build_roadmaps(s, rm.options_from({"start": "Spring 2027", **opts}))


def placed(plan):
    return {(x["code"] or x["id"]): rm.q_index(q["name"]) for q in plan["quarters"] for x in q["items"]}


def test_quarter_math():
    assert rm.q_name(rm.q_index("Spring 2027") + 1) == "Summer 2027"
    assert rm.q_name(rm.q_index("Autumn 2027") + 1) == "Winter 2028"
    assert rm.offered_seasons("ENGR 101") == {"Autumn"}


def test_every_plan_is_complete_and_valid():
    s, o, res = build()
    assert len(res["plans"]) >= 3
    for p in res["plans"]:
        assert not p["unplaced"], p["id"]
        assert p["summary"]["total_credits"] >= 180
        assert not [i for i in p["issues"] if i["level"] == "error"], (p["id"], p["issues"])


def test_prerequisites_come_first():
    s, o, res = build()
    for p in res["plans"]:
        when = placed(p)
        assert when["MATH 126"] < when["E E 215"]
        assert when["PHYS 122"] < when["E E 215"]
        assert when["E E 215"] <= when["E E 280"]          # E E 215 may be taken with E E 280
        assert when["CAP1"] < when["CAP2"]


def test_placement_courses_finish_first_year_and_ee_waits():
    s, o, res = build()
    autumn27 = rm.q_index("Autumn 2027")
    for p in res["plans"]:
        when = placed(p)
        assert when["MATH 126"] < autumn27 and when["PHYS 121"] < autumn27
        assert all(v >= autumn27 for k, v in when.items() if str(k).startswith("E E "))


def test_gen_eds_are_covered():
    s, o, res = build()
    ids = {x["id"] for q in res["plans"][0]["quarters"] for x in q["items"]}
    assert {"AH1", "AH2", "SS1", "SS2", "DIV1", "W1", "AHS1"} <= ids


def test_gen_ed_already_done_is_not_planned_again():
    s, o, res = build(gen_ed_done={"A&H": 10, "DIV": 5})
    ids = {x["id"] for q in res["plans"][0]["quarters"] for x in q["items"]}
    assert not any(i.startswith("AH") and not i.startswith("AHS") for i in ids)
    assert not any(i.startswith("DIV") for i in ids)


def test_plans_finish_on_time():
    s, o, res = build()
    for p in res["plans"]:
        assert rm.q_index(p["summary"]["graduation"]) <= rm.q_index("Spring 2030"), p["id"]


def test_check_finds_moved_prereq_and_wrong_quarter():
    s, o, res = build()
    quarters = [dict(q, items=list(q["items"])) for q in res["plans"][0]["quarters"]]
    # move E E 215 into the first quarter, before MATH 126/PHYS 122 and before placement
    for q in quarters:
        q["items"] = [x for x in q["items"] if x["code"] != "E E 215"]
    quarters[0]["items"].append({"id": "E E 215", "code": "E E 215", "credits": 4, "kind": "course"})
    issues = rm.check_roadmap(s, o, quarters)["issues"]
    texts = " ".join(i["text"] for i in issues)
    assert "before its prerequisite" in texts and "placement" in texts


def test_check_finds_missing_requirement():
    s, o, res = build()
    quarters = [dict(q, items=[x for x in q["items"] if x["code"] != "MATH 208"]) for q in res["plans"][0]["quarters"]]
    issues = rm.check_roadmap(s, o, quarters)["issues"]
    assert any("MATH 208" in i["text"] for i in issues)


def test_roadmap_endpoint_without_ai(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = client.post("/roadmap", json={"profile": FIRST_YEAR, "options": {"start": "Spring 2027"}})
    assert r.status_code == 200
    d = r.json()
    assert d["advice_source"] == "rules" and d["advice"]["recommended"] == d["plans"][0]["id"]


def test_roadmap_endpoint_ai_cannot_add_plans(monkeypatch):
    monkeypatch.setattr(ai, "call_model", lambda *a, **k: {
        "intro": "**Balanced** fits you.", "recommended": "made_up",
        "plans": [{"id": "balanced", "best_for": "x", "watch_out": "y"}, {"id": "fake", "best_for": "", "watch_out": ""}]})
    d = client.post("/roadmap", json={"profile": FIRST_YEAR}).json()
    assert d["advice_source"] == "ai"
    assert d["advice"]["recommended"] in {p["id"] for p in d["plans"]}
    assert all(x["id"] != "fake" for x in d["advice"]["plans"])


def test_roadmap_check_endpoint():
    d = client.post("/roadmap", json={"profile": FIRST_YEAR, "explain": False}).json()
    r = client.post("/roadmap/check", json={"profile": FIRST_YEAR, "quarters": d["plans"][0]["quarters"]})
    assert r.status_code == 200 and not [i for i in r.json()["issues"] if i["level"] == "error"]


def test_bad_quarter_is_400():
    r = client.post("/roadmap", json={"profile": FIRST_YEAR, "options": {"grad": "Someday"}, "explain": False})
    assert r.status_code == 400
