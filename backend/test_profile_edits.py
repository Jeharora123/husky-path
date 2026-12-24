"""Course updates from the chat (profile_edits.py). Run with:  pytest -q   (from the backend/ folder)"""
import pytest
from fastapi.testclient import TestClient

import app as app_module
import profile_edits as pe

client = TestClient(app_module.app)


def ex(m):
    return pe.extract(m)


@pytest.mark.parametrize("msg,completed,now", [
    ("I finished MATH 124 with a 3.7 and I'm taking CSE 123 now", {"MATH 124": 3.7}, ["CSE 123"]),
    ("i took math 124, cse 122 and chem 142", {"MATH 124": None, "CSE 122": None, "CHEM 142": None}, []),
    ("I took MATH 124, 125 and 126", {"MATH 124": None, "MATH 125": None, "MATH 126": None}, []),
    ("I got a 3.5 in MATH 125", {"MATH 125": 3.5}, []),
    ("MATH 124 3.6, CSE 122 3.8", {"MATH 124": 3.6, "CSE 122": 3.8}, []),
    ("I'm currently taking MATH 125 and PHYS 121", {}, ["MATH 125", "PHYS 121"]),
    ("Im in ee215 and math 126 this quarter", {}, ["E E 215", "MATH 126"]),
    ("I did ENGL 131 and GEN ST 199 in autumn", {"ENGL 131": None, "GEN ST 199": None}, []),
    ("I took CSE 122 with a 3.8 and CSE 123 with 3.5", {"CSE 122": 3.8, "CSE 123": 3.5}, []),
    ("I have AP credit for MATH 124 and 125", {"MATH 124": None, "MATH 125": None}, []),
])
def test_updates(msg, completed, now):
    e = ex(msg)
    assert e["completed"] == completed and e["in_progress"] == now and not e["remove"] and not e["plan_add"]


@pytest.mark.parametrize("msg", [
    "can I take CSE 311 next quarter?", "What if I took MATH 126 and MATH 127 in spring?",
    "should I be taking CSE 123 now", "I want to take CSE 311 next year", "what do I still need for my CS degree?",
    "When is CSE 332 offered", "room 101 was cold",
])
def test_questions_change_nothing(msg):
    assert not pe.has_edits(ex(msg))


def test_remove_and_plan():
    assert ex("I haven't taken CSE 122 yet")["remove"] == ["CSE 122"]
    assert ex("I dropped PHYS 121")["remove"] == ["PHYS 121"]
    assert ex("add CSE 311 and CSE 332 to my plan")["plan_add"] == ["CSE 311", "CSE 332"]
    assert ex("add CSE 311 and CSE 332 to my plan")["completed"] == {}
    assert ex("add HIST 111")["completed"] == {"HIST 111": None}


def test_question_detection():
    assert ex("I took MATH 124 and CSE 122. What should I take next?")["has_question"]
    assert ex("I took CSE 122 and I need help planning spring")["has_question"]
    assert not ex("I took MATH 124 and CSE 122")["has_question"]
    assert not ex("add CSE 311 to my plan")["has_question"]


def test_apply_moves_and_keeps_grades():
    p = {"completed": "MATH 124 3.6, CSE 122", "in_progress": "MATH 125, PHYS 121"}
    new, ch = pe.apply(p, ex("I finished MATH 125 with a 3.9, dropped PHYS 121 and I am taking CSE 123 now"))
    assert new["completed"] == "MATH 124 3.6, CSE 122, MATH 125 3.9" and new["in_progress"] == "CSE 123"
    assert ch == {"completed": ["MATH 125 3.9"], "in_progress": ["CSE 123"], "removed": ["PHYS 121"]}
    same, ch = pe.apply(p, ex("I took MATH 124"))   # already there: grade kept, nothing changed
    assert same["completed"] == p["completed"] and ch == {"completed": [], "in_progress": [], "removed": []}


def test_chat_update_only_skips_ai():
    r = client.post("/chat", json={"message": "I finished MATH 124 with a 3.7 and add CSE 311 to my plan",
                                   "profile": {"program": "cs", "status": "direct", "completed": "CSE 122"}}).json()
    assert r["kind"] == "course_update"
    cu = r["course_update"]
    assert cu["completed"] == "CSE 122, MATH 124 3.7" and cu["plan_add"] == ["CSE 311"]


def test_chat_update_then_answer_uses_new_profile():
    r = client.post("/chat", json={"message": "I took MATH 124 and CSE 122. What should I take next?",
                                   "profile": {"program": "cs", "status": "direct"}}).json()
    assert r.get("kind") != "course_update" and r["course_update"]["completed"] == "MATH 124, CSE 122"
    assert all(c["code"] not in ("MATH 124", "CSE 122") for c in r["cards"])


def test_course_labels_follow_program():
    cs = client.get("/courses", params={"search": "machine learning", "program": "cs", "status": "direct"}).json()["courses"]
    labels = {c["code"]: c["label"] for c in cs}
    assert labels["CSE 446"] == "CSE core course" and "non-majors" in labels["CSE 416"]
    assert all("ECE" not in v for v in labels.values())
    assert client.get("/courses/CSE 311", params={"program": "cs", "status": "direct"}).json()["requirement"] == "CSE Fundamentals"
    assert client.get("/courses/E E 215").json()["requirement"] == "ECE Core"   # no program: ECE labels, as before
