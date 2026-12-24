"""Computer Science (Allen School) tests. Run with:  pytest -q   (from the backend/ folder)"""
from fastapi.testclient import TestClient

import ai
import cse_data
import app as app_module
import checks
import roadmap as rm

DIRECT = {"major": "Computer Science (direct admit)", "completed": "CSE 122, MATH 124",
          "in_progress": "MATH 125, PHYS 121, CSE 123", "credits": 15}
PRE = {"major": "Pre-major, planning to apply to Computer Science", "completed": "MATH 124",
       "in_progress": "MATH 125, CSE 121", "credits": 15}
client = TestClient(app_module.app)


def plan(profile, **opts):
    s = checks.student_from_profile(profile)
    o = rm.options_from({"start": "Spring 2027", **opts})
    return s, o, rm.build_roadmaps(s, o)


def when(p):
    return {(x["code"] or x["id"]): rm.q_index(q["name"]) for q in p["quarters"] for x in q["items"]}


def test_major_detection():
    assert checks.student_from_profile({"major": "Computer Science"}).major == "cs"
    assert checks.student_from_profile({"major": "CS direct admit"}).in_major
    assert not checks.student_from_profile(PRE).in_major
    assert checks.student_from_profile({"major": "Engineering Undeclared, aiming for ECE"}).major == "ece"
    assert checks.student_from_profile({"major": "Computer Engineering"}).major == "ece"   # CompE not added yet
    assert checks.student_from_profile({}).major == "ece"


def test_cse_catalog_loaded_from_official_data():
    data = cse_data.build()
    assert len(data["courses"]) == 90
    c311 = checks.COURSES["CSE 311"]
    assert c311["prereq"][0]["any_of"] == ["CSE 123", "CSE 143"] and c311["prereq"][0]["min_grade"] == 2.0
    assert checks.COURSES["CSE 446"]["prereq"][2]["any_of"] == ["STAT 390", "STAT 391", "CSE 312"]
    assert checks.COURSES["CSE 462"]["offered"] == "Sp"           # Allen School 2026-27 teaching schedule
    assert checks.COURSES["CSE 121"]["title"] == "Introduction to Computer Programming I"   # ECE file entry kept


def test_prereqs_for_cse_majors_courses():
    s = checks.student_from_profile(DIRECT)
    assert checks.prereq_status("CSE 332", s)["status"] == "not_met"
    assert checks.prereq_status("CSE 351", s)["status"] == "met"      # CSE 123 in progress
    s2 = checks.student_from_profile({**DIRECT, "completed": "CSE 123 3.5, MATH 126 3.6, CSE 311"})
    assert checks.prereq_status("CSE 332", s2)["status"] == "met"


def test_requirement_labels():
    s = checks.student_from_profile(DIRECT)
    assert checks.requirement_label("CSE 446", s) == "CSE core course"
    assert checks.requirement_label("CSE 481", s) == "CSE capstone"
    assert checks.requirement_label("CSE 480", s) == "CSE senior elective"
    assert checks.requirement_label("CSE 373", s).startswith("For non-majors")   # non-major course


def test_cs_roadmaps_complete_and_valid():
    for prof in (DIRECT, PRE):
        s, o, res = plan(prof)
        assert res["plans"]
        for p in res["plans"]:
            assert not p["unplaced"], p["id"]
            assert p["summary"]["total_credits"] >= 180
            assert not [i for i in p["issues"] if i["level"] == "error"], (p["id"], p["issues"])
            w = when(p)
            assert w["CSE 311"] < w["CSE 312"] and w["CSE 311"] < w["CSE 332"]
            assert w["CSE 351"] < min(v for k, v in w.items() if str(k).startswith("CORE4"))
            assert "E E 215" not in w and "MATH 207" not in w          # no ECE courses for CS


def test_cs_core_and_gen_ed_slots():
    s, o, res = plan(DIRECT)
    ids = {x["id"] for q in res["plans"][0]["quarters"] for x in q["items"]}
    assert {"CORE4_1", "CORE4_2", "CORE4_3", "CORE4_4", "CORE_1", "CORE_2", "CORECAP"} <= ids
    assert sum(1 for i in ids if i.startswith("AH")) == 4 and sum(1 for i in ids if i.startswith("SS")) == 4
    assert not any(i.startswith("LANG") for i in ids)
    s, o, res = plan(DIRECT, language_done=False)
    ids = {x["id"] for q in res["plans"][0]["quarters"] for x in q["items"]}
    assert {"LANG1", "LANG2", "LANG3"} <= ids


def test_premajor_waits_for_application_courses():
    s, o, res = plan(PRE)
    for p in res["plans"]:
        w = when(p)
        apply_done = max(w[c] for c in ("MATH 126", "CSE 123", "PHYS 121", "COMP") if c in w)
        assert all(v > apply_done for k, v in w.items()
                   if str(k).startswith("CSE ") and checks.is_major_course(k, s)), p["id"]


def test_cs_check_flags_non_major_course_and_order():
    s, o, res = plan(DIRECT)
    qs = [dict(q, items=list(q["items"])) for q in res["plans"][0]["quarters"]]
    qs[0]["items"].append({"id": "CSE 373", "code": "CSE 373", "credits": 4, "kind": "course"})
    qs[0]["items"].append({"id": "CSE 421", "code": "CSE 421", "credits": 3, "kind": "course"})
    texts = " ".join(i["text"] for i in rm.check_roadmap(s, o, qs)["issues"])
    assert "non-major" in texts and "CSE 421 comes before its prerequisite" in texts


def test_cs_endpoints():
    d = client.post("/check", json={"profile": DIRECT}).json()
    assert d["major"] == "cs" and "Computer Science" in d["program"]
    assert any(g["group"].startswith("CSE Core") for g in d["graduation"])
    r = client.post("/roadmap", json={"profile": DIRECT, "explain": False}).json()
    assert r["major"] == "cs" and "Allen School" in r["disclaimer"]


def test_cs_prompt_uses_cs_rules_and_catalog():
    p = ai.STATIC_PROMPTS["cs"]
    assert "Computer Science (CS) major" in p and "ugrad-adviser@cs.washington.edu" in p
    assert "CSE 446 |" in p and "E E 215 |" not in p
    assert ai.STATIC_PROMPTS["ece"] == ai.STATIC_PROMPT and "CSE 446 |" not in ai.STATIC_PROMPT


def test_cs_chat_fallback_is_cs(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = client.post("/chat", json={"message": "hi", "profile": DIRECT}).json()
    assert "CS degree" in r["intro"] and "Allen School" in r["disclaimer"]


def test_program_picker_fields():
    """The picker's explicit program and status win over the free-text major."""
    f = checks.student_from_profile
    s = f({"program": "cs", "status": "direct", "major": "anything"})
    assert (s.major, s.in_major) == ("cs", True)
    s = f({"program": "cs", "status": "premajor", "major": "Computer Science (direct admit)"})
    assert (s.major, s.in_major) == ("cs", False)
    s = f({"program": "ece", "status": "admitted"})
    assert (s.major, s.in_major) == ("ece", True)
    s = f({"program": "ece", "status": "undeclared", "completed": "MATH 124"})
    assert (s.major, s.in_major) == ("ece", False)
    r = client.post("/check", json={"profile": {"program": "cs", "status": "direct", "completed": "MATH 124"}}).json()
    assert r["major"] == "cs" and r["in_major"] is True and "Computer Science" in r["program"]
