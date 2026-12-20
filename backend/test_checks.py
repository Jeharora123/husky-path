"""Run with:  pytest -q   (from the backend/ folder)"""
import os

# The section tests use the Winter 2027 file, which has real team data. Set before importing checks.
os.environ.setdefault("PLANNING_QUARTER", "Winter 2027")
os.environ.setdefault("SECTIONS_FILE", "sections_winter2027.json")

from fastapi.testclient import TestClient  # noqa: E402

import ai  # noqa: E402
import app as app_module  # noqa: E402
import checks  # noqa: E402

FIRST_YEAR = {"completed": "MATH 124 3.5, CHEM 142, ENGR 101", "in_progress": "MATH 125, CSE 121, ENGL 131", "credits": 15}


def student(profile):
    return checks.student_from_profile(profile)


# ---------- input parsing

def test_normalize_codes():
    assert checks.normalize_code("ee215") == "E E 215"
    assert checks.normalize_code("EE 215") == "E E 215"
    assert checks.normalize_code("inde 315") == "IND E 315"
    assert checks.normalize_code("math124") == "MATH 124"
    assert checks.normalize_code("hello") is None


def test_grades_parsed():
    s = student({"completed": "MATH 124 3.5, CHEM 142"})
    assert s.completed == {"MATH 124": 3.5, "CHEM 142": None}


# ---------- prerequisites

def test_ee215_blocked_without_physics():
    s = student({"completed": "MATH 124, MATH 125, MATH 126, MATH 207"})
    r = checks.prereq_status("E E 215", s)
    assert r["status"] == "not_met"
    assert any("PHYS 122" in m for m in r["missing"])


def test_ee215_ok_with_concurrent_math207():
    # MATH 207 may be taken at the same time as E E 215
    s = student({"completed": "MATH 126, PHYS 122"})
    assert checks.prereq_status("E E 215", s, planned={"MATH 207"})["status"] == "met"
    assert checks.prereq_status("E E 215", s)["status"] == "not_met"


def test_in_progress_counts_for_next_quarter():
    s = student({"completed": "PHYS 121", "in_progress": "MATH 125"})
    assert checks.prereq_status("PHYS 122", s)["status"] == "met"


def test_minimum_grade_enforced():
    low = student({"completed": "MATH 124 1.5"})
    ok = student({"completed": "MATH 124 2.0"})
    assert checks.prereq_status("MATH 125", low)["status"] == "not_met"
    assert checks.prereq_status("MATH 125", ok)["status"] == "met"


def test_missing_grade_is_flagged_not_blocked():
    r = checks.prereq_status("MATH 125", student({"completed": "MATH 124"}))
    assert r["status"] == "met" and r["grade_check"] == [{"code": "MATH 124", "min_grade": 2.0, "why": "no grade entered"}]


def test_known_grade_needs_no_check():
    assert checks.prereq_status("MATH 125", student({"completed": "MATH 124 3.0"}))["grade_check"] == []


def test_in_progress_grade_check_says_taking_now():
    r = checks.prereq_status("MATH 126", student({"completed": "MATH 124 3.5", "in_progress": "MATH 125"}))
    assert r["status"] == "met" and r["grade_check"][0]["why"] == "you're taking it now"


def test_ap_credit_plus_retake_counts_in_current_load():
    s = student({"completed": "MATH 124, MATH 125", "in_progress": "ENGL 131, GEN ST 199, MATH 125, CSE 121, ENGR 101"})
    load = checks.current_load(s)
    assert [c["code"] for c in load["courses"]] == ["ENGL 131", "GEN ST 199", "MATH 125", "CSE 121", "ENGR 101"]
    assert load["total_credits"] == 16 and load["credits_unknown"] == []


def test_spring_target_has_no_sections():
    assert not checks.target_has_sections(student({"quarter": "Spring 2027"}))
    assert checks.target_has_sections(student({"quarter": "Winter 2027"}))


def test_unknown_course():
    assert checks.prereq_status("CSE 999", student({}))["status"] == "unknown_course"


# ---------- placement and planning

def test_placement_progress_first_year():
    p = checks.placement_progress(student(FIRST_YEAR))
    status = {i["id"]: i["status"] for i in p["items"]}
    assert status["engr101"] == "done" and status["chem"] == "done"
    assert status["calc2"] == "in_progress" and status["phys1"] == "missing"
    assert p["done"] == 3 and p["total"] == 8


def test_eligible_next_first_year_puts_placement_first():
    nxt = [e["code"] for e in checks.eligible_next(student(FIRST_YEAR))]
    assert nxt[:2] == ["MATH 126", "PHYS 121"]
    assert not any(c.startswith("E E 3") or c.startswith("E E 4") for c in nxt)


def test_check_plan_credits():
    r = checks.check_plan(student(FIRST_YEAR), ["MATH 126", "PHYS 121", "CSE 122"])
    assert r["total_credits"] == 14 and "fits" in r["workload"]


# ---------- API (with a fake AI so no key or network is needed)

client = TestClient(app_module.app)


def test_health_and_courses():
    assert client.get("/health").json()["courses"] > 100
    assert client.get("/courses/ee215").json()["code"] == "E E 215"
    assert client.get("/courses/CSE 999").status_code == 404


def test_chat_without_key_uses_rule_fallback(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = client.post("/chat", json={"message": "What should I take next quarter?", "profile": FIRST_YEAR}).json()
    assert r["source"] == "fallback"
    assert [c["code"] for c in r["cards"]][:2] == ["MATH 126", "PHYS 121"]


def test_chat_drops_invented_courses(monkeypatch):
    def fake_model(prompt):
        assert "ONLY the courses" in prompt["system"]
        return {"title": "Plan", "intro": "Try these.",
                "courses": [{"code": "PHYS 121", "reason": "Placement."}, {"code": "E E 999", "reason": "Made up."}],
                "follow": ["Next?"]}
    monkeypatch.setattr(ai, "call_model", fake_model)
    r = client.post("/chat", json={"message": "help", "profile": FIRST_YEAR}).json()
    assert r["source"] == "ai"
    assert [c["code"] for c in r["cards"]] == ["PHYS 121"]
    assert "E E 999" in r["intro"]


def test_chat_card_warns_when_prereqs_missing(monkeypatch):
    monkeypatch.setattr(ai, "call_model", lambda p: {"title": "t", "intro": "i",
                                                      "courses": [{"code": "EE 215", "reason": "r"}]})
    card = client.post("/chat", json={"message": "Can I take EE 215?", "profile": FIRST_YEAR}).json()["cards"][0]
    assert any("Prerequisites not met" in w for w in card["warns"])


# ---------- Claude call handling (httpx is faked; no network)

class _Resp:
    def __init__(self, code, payload):
        self.status_code, self._p = code, payload
        self.text = __import__("json").dumps(payload)

    def json(self):
        return self._p


def test_claude_request_shape_and_reply(monkeypatch):
    seen = {}
    good = {"stop_reason": "end_turn",
            "content": [{"type": "text", "text": '{"title":"t","intro":"i","courses":[],"follow":[]}'}]}

    def fake_post(url, headers, json, timeout):
        seen.update(url=url, headers=headers, body=json)
        return _Resp(200, good)

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(ai.httpx, "post", fake_post)
    assert ai.call_model({"system": "rules", "user": "hi"})["title"] == "t"
    assert seen["url"] == ai.CLAUDE_URL and seen["headers"]["anthropic-version"] == ai.API_VERSION
    body = seen["body"]
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "temperature" not in body   # rejected by API version 2026-10-21


def test_claude_error_is_reported(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "bad")
    monkeypatch.setattr(ai.httpx, "post", lambda *a, **k: _Resp(401, {"error": {"message": "invalid x-api-key"}}))
    try:
        ai.call_model("hi")
        assert False
    except ai.AIUnavailable as e:
        assert "401" in str(e) and "invalid" in str(e)


def test_timeout_gives_clear_message(monkeypatch):
    def slow(*a, **k):
        raise ai.httpx.ReadTimeout("slow")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(ai.httpx, "post", slow)
    try:
        ai.call_model("hi")
        assert False
    except ai.AIUnavailable as e:
        assert "longer than" in str(e)


# ---------- first-year guidance

def test_first_year_not_offered_ee_courses():
    s = student(FIRST_YEAR | {"major": "Engineering Undeclared, aiming for ECE"})
    assert not s.in_major
    assert not any(e["code"].startswith("E E") for e in checks.eligible_next(s))


def test_ece_major_gets_ee_core():
    s = student({"major": "Electrical and Computer Engineering",
                 "completed": "MATH 124, MATH 125, MATH 126, CHEM 142, PHYS 121, PHYS 122, CSE 121, CSE 122, MATH 207"})
    assert s.in_major
    assert any(e["code"].startswith("E E") for e in checks.eligible_next(s))


def test_card_warns_first_year_about_ee271_and_credit_total(monkeypatch):
    monkeypatch.setattr(ai, "call_model", lambda p: {"title": "t", "intro": "i", "courses": [
        {"code": "MATH 126", "reason": "r"}, {"code": "PHYS 121", "reason": "r"},
        {"code": "E E 271", "reason": "r"}, {"code": "MATH 207", "reason": "r"}]})
    r = client.post("/chat", json={"message": "plan", "profile": FIRST_YEAR | {"major": "Engineering Undeclared"}}).json()
    ee = next(c for c in r["cards"] if c["code"] == "E E 271")
    assert "year 3" in ee["warns"][0]
    assert r["total_credits"] == 19 and "workload_warning" in r


# ---------- review fixes (2026-11-17)

ALMOST_PLACED = {"major": "Engineering Undeclared, aiming for ECE",
                 "completed": "MATH 124 3.5, MATH 125 3.2, CHEM 142, ENGR 101, ENGL 131",
                 "in_progress": "MATH 126, PHYS 121, CSE 121", "credits": 15}
ML_STUDENT = {"major": "Electrical and Computer Engineering",
              "completed": "MATH 124, MATH 125, MATH 126, MATH 207, MATH 208, CHEM 142, PHYS 121, PHYS 122, "
                           "CSE 121, CSE 122, CSE 123, E E 215, E E 241",
              "in_progress": "E E 242, E E 271", "credits": 15}


def test_placement_summary_counts_cse121_as_enough():
    sm = checks.placement_summary(student(ALMOST_PLACED))
    assert sm["still_needed"] == []
    assert "will be complete once the in-progress courses finish" in sm["verdict"]


def test_in_progress_cards_flagged_and_not_counted(monkeypatch):
    monkeypatch.setattr(ai, "call_model", lambda p: {"title": "t", "intro": "i", "courses": [
        {"code": "MATH 126", "reason": "r"}, {"code": "PHYS 121", "reason": "r"},
        {"code": "CSE 121", "reason": "r"}, {"code": "PHYS 122", "reason": "r"}]})
    r = client.post("/chat", json={"message": "status", "profile": ALMOST_PLACED}).json()
    assert "You're taking this now." in r["cards"][0]["warns"]
    assert r["total_credits"] == 5 and "workload_warning" not in r


def test_ml_student_sees_ml_electives_now():
    codes = [e["code"] for e in checks.eligible_electives(student(ML_STUDENT))]
    assert "E E 344" in codes and "E E 345" in codes


def test_label_for_in_major_student_is_not_placement():
    s = student(ML_STUDENT)
    assert checks.requirement_label("PHYS 123", s) == "Sciences"
    assert checks.requirement_label("PHYS 123", student(FIRST_YEAR)) == "ECE placement"


# ---------- Winter 2027 sections (team data)

def test_section_times_parsed():
    ee201 = {s["section"]: s for s in checks.sections_for("E E 201")}
    assert ee201["A"]["days"] == ["W"] and checks.clock(ee201["A"]["start"]) == "1:30" and ee201["A"]["end"] == 16 * 60 + 20
    m126a = checks.sections_for("MATH 126")[0]
    assert m126a["start"] == 8 * 60 + 30 and m126a["days"] == ["M", "W", "F"]


def test_pick_sections_avoids_overlap():
    # MATH 126 B and PHYS 121 A are both MWF 10:30, so the picker must not choose both
    got = checks.pick_sections(["MATH 126", "PHYS 121"])["assignment"]
    assert not checks._overlap(got["MATH 126"], got["PHYS 121"])


def test_no_friday_reported_honestly():
    r = checks.pick_sections(["MATH 126", "E E 393"], avoid_friday=True)
    assert r["friday_ok"] is False          # MATH 126 only meets MWF
    assert checks.wants_no_friday(["No Friday classes"]) and not checks.wants_no_friday(["Mornings preferred"])


def test_card_shows_winter_sections_or_says_missing(monkeypatch):
    monkeypatch.setattr(ai, "call_model", lambda p: {"title": "t", "intro": "i", "courses": [
        {"code": "MATH 126", "reason": "r"}, {"code": "E E 344", "reason": "r"}]})
    r = client.post("/chat", json={"message": "plan", "profile": ML_STUDENT | {"quarter": "Winter 2027"}}).json()
    m126 = next(c for c in r["cards"] if c["code"] == "MATH 126")
    ee344 = next(c for c in r["cards"] if c["code"] == "E E 344")
    assert len(m126["sections"]) == 2 and any("Winter 2027: A · MWF 8:30" in f for f in m126["fits"])
    assert ee344["sections"] == [] and any("Not in our Winter 2027 section list" in w for w in ee344["warns"])
    assert "sections_plan" in r


def test_check_plan_includes_sections():
    r = checks.check_plan(student(FIRST_YEAR), ["MATH 126", "PHYS 121"])
    assert r["sections"]["time_conflict"] is False and set(r["sections"]["suggested"]) == {"MATH 126", "PHYS 121"}


# ---------- public launch: per-visitor limit

def test_chat_limit_per_visitor(monkeypatch):
    monkeypatch.setattr(app_module, "CHAT_LIMIT", 2)
    app_module._recent.clear()
    monkeypatch.setattr(ai, "call_model", lambda p: {"title": "t", "intro": "i", "courses": []})
    h = {"x-forwarded-for": "203.0.113.7"}
    assert client.post("/chat", json={"message": "hi"}, headers=h).status_code == 200
    assert client.post("/chat", json={"message": "hi"}, headers=h).status_code == 200
    r = client.post("/chat", json={"message": "hi"}, headers=h)
    assert r.status_code == 429 and "wait" in r.json()["detail"]
    # a different visitor is unaffected
    assert client.post("/chat", json={"message": "hi"}, headers={"x-forwarded-for": "198.51.100.9"}).status_code == 200
    app_module._recent.clear()


def test_recommended_note_hidden_when_already_taking_it():
    assert not any("Recommended first" in n for n in checks.prereq_status("CSE 122", student(FIRST_YEAR))["notes"])
    assert any("Recommended first: CSE 121" in n for n in checks.prereq_status("CSE 122", student({}))["notes"])


# ---- alternatives and what-if planning
def test_alternatives_follow_requirement_rules():
    s = student({"completed": "MATH 124 3.5, MATH 125 3.2, CHEM 142, CSE 122"})
    alts = {a["code"]: a for a in checks.requirement_alternatives("PHYS 121", s)["alternatives"]}
    assert set(alts) == {"PHYS 141"} and alts["PHYS 141"]["kind"] == "same_requirement"
    # MATH 208 is never an alternative to MATH 207 (different requirement groups)
    codes = [a["code"] for a in checks.requirement_alternatives("MATH 207", s)["alternatives"]]
    assert "MATH 208" not in codes and "AMATH 351" in codes


def test_alternative_with_unmet_prereqs_is_future_option():
    s = student({"completed": "MATH 124 3.5, MATH 125 3.2"})
    alts = {a["code"]: a for a in checks.requirement_alternatives("MATH 126", s)["alternatives"]}
    assert alts["MATH 136"]["kind"] == "future" and alts["MATH 136"]["prereq"] == "future"


def test_done_requirement_offers_no_alternatives():
    s = student({"completed": "CSE 122"})
    codes = [a["code"] for a in checks.requirement_alternatives("CSE 123", s)["alternatives"]]
    assert "CSE 121" not in codes


def test_compare_207_vs_208_uses_separate_groups():
    s = student({"completed": "MATH 124 3.5, MATH 125 3.2, CHEM 142"})
    c = checks.compare_plans(s, ["MATH 126", "PHYS 121", "MATH 207"], ["MATH 126", "PHYS 121", "MATH 208"])
    ch = {x["label"]: x["change"] for x in c["requirement_changes"]}
    assert ch == {"MATH 208 or AMATH 352": "advanced", "MATH 207 or AMATH 351": "no_longer_advanced"}
    assert c["removed"] == ["MATH 207"] and c["added"] == ["MATH 208"]
    assert c["draft"]["total_credits"] == c["scenario"]["total_credits"] == 14


def test_unknown_grade_is_needs_verification_in_compare():
    s = student({"completed": "MATH 124, MATH 125"})
    c = checks.compare_plans(s, [], ["MATH 126"])
    assert c["scenario"]["courses"][0]["prereq"] == "needs_verification"


def test_pick_sections_avoids_draft_sections():
    fixed = {"MATH 126": next(x for x in checks.sections_for("MATH 126") if x["section"] == "B")}
    picked = checks.pick_sections(["PHYS 121"], False, fixed)
    assert not picked["conflict"]
    assert not checks._overlap(picked["assignment"]["PHYS 121"], fixed["MATH 126"])


def test_chat_suggests_switch_for_conflicting_draft(monkeypatch):
    from fastapi.testclient import TestClient
    import ai, app
    monkeypatch.setattr(ai, "call_model", lambda prompt: {"title": "t", "intro": "i",
        "courses": [{"code": "MATH 126", "reason": "r"}, {"code": "PHYS 121", "reason": "r"}], "follow": []})
    r = TestClient(app.app).post("/chat", json={"message": "fix my schedule",
        "profile": {"completed": "MATH 124 3.5, MATH 125 3.2", "quarter": "Winter 2027"},
        "plan": ["MATH 126", "PHYS 121"], "plan_sections": {"MATH 126": "B", "PHYS 121": "A"}}).json()
    letters = r["sections_plan"]["letters"]
    a = next(x for x in checks.sections_for("MATH 126") if x["section"] == letters["MATH 126"])
    b = next(x for x in checks.sections_for("PHYS 121") if x["section"] == letters["PHYS 121"])
    assert not checks._overlap(a, b) and letters != {"MATH 126": "B", "PHYS 121": "A"}
