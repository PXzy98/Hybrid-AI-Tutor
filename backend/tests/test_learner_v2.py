"""API v2 learner endpoints (api-v2.md 3.5, 3.6; course-structure.md 4.4, 4.5; task S9): what a student does
in a course, and what the instructor may see. Rule 9: what must not be seen is not returned."""
import os

import pytest
from sqlmodel import Session

from app.core.schemas import KcState
from app.learner.preference import PreferenceSignal
from app.platform.course_scope import CourseScopes
from app.storage.models import CourseMember
from tests.conftest import csrf_client
from tests.test_ask_v2 import OPTIONS, V2, World, _login, rows

Q1 = {"item_id": "C.1-q1", "choice": "A"}  # the correct choice


def set_mode(world, mode: str) -> None:
    current = world.prof.get(f"{world.url}/settings").json()
    r = world.prof.put(f"{world.url}/settings", json={"values": {"visibility_mode": mode},
                                                     "version": current["version"]})
    assert r.status_code == 200, r.text


@pytest.fixture
def world(make_client):
    with make_client() as client:
        w = World(client)
        w.consent("alice")
        w.sid = w.students["alice"].student_id
        yield w


def test_check_answers_and_profile_belong_to_the_course(world):
    alice = _login(world.app, "alice")
    r = alice.post(f"{world.url}/check", json=Q1)
    assert r.status_code == 200 and r.json()["correct"] is True and r.json()["kc_id"] == "C.1"
    assert {e["course_id"] for e in rows("evidence_log")} == {world.course}
    # the demo course does not know this item, and its own profile is untouched
    demo = f"{V2}/courses/{world.demo}"
    assert alice.post(f"{demo}/check", json=Q1).status_code == 404
    profile = alice.get(f"{world.url}/me/profile").json()
    assert profile["personalized"] and [m["code"] for m in profile["modules"]] == ["circuits"]
    assert profile["modules"][0]["module_id"] == world.module
    assert profile["modules"][0]["kcs"][0]["kc_id"] == "C.1"
    assert "p_mastery" not in str(profile)  # bands only
    assert profile["visibility"] == {"mode": "A", "acknowledged": False, "opted_out": False,
                                     "visible_to_instructor": False, "visible_since": None}
    demo_codes = {k["kc_id"] for m in alice.get(f"{demo}/me/profile").json()["modules"] for k in m["kcs"]}
    assert "C.1" not in demo_codes and demo_codes


def add_diagnostic_kc(world, module_id, code, name=None):
    kc = world.prof.post(f"{world.url}/kcs", json={
        "module_id": module_id, "code": code, "name": name or code, "difficulty": "basic"})
    assert kc.status_code == 201, kc.text
    item = world.prof.post(f"{world.url}/check-items", json={
        "kc_id": kc.json()["id"], "code": f"{code}-q1", "level": "basic", "stem": "Choose a unit.",
        "options": OPTIONS, "answer": "A", "status": "active"})
    assert item.status_code == 201, item.text
    return kc.json()["id"]


@pytest.fixture
def signals(world):
    module = world.prof.post(f"{world.url}/modules", json={"code": "signals", "title": "Signals"})
    assert module.status_code == 201, module.text
    module_id = module.json()["id"]
    add_diagnostic_kc(world, module_id, "S.1", "Sampling")
    return module_id


def test_onboarding_with_module_id_keeps_the_module_diagnostic(world, signals):
    alice = _login(world.app, "alice")
    info = alice.get(f"{world.url}/onboarding", params={"module_id": world.module}).json()
    assert info["module_id"] == world.module and info["consent_given"] is True
    assert [i["id"] for i in info["diagnostic"]] == ["C.1-q1"]
    assert "answer" not in info["diagnostic"][0]
    r = alice.post(f"{world.url}/onboarding", json={"module_id": world.module, "answers": [Q1]})
    assert r.status_code == 200
    module_kcs = alice.get(f"{world.url}/me/profile").json()["modules"][0]["kcs"]
    assert r.json() == {"personalized": True, "assessed": {"C.1": True}, "skipped": [],
                        "kcs": module_kcs}
    assert alice.get(f"{world.url}/onboarding", params={"module_id": 999999}).status_code == 404
    bad = {"module_id": world.module, "answers": [{"item_id": "HBP.1-q1", "choice": "A"}]}
    assert alice.post(f"{world.url}/onboarding", json=bad).status_code == 422  # another course's item
    bad["answers"][0]["item_id"] = "S.1-q1"
    assert alice.post(f"{world.url}/onboarding", json=bad).status_code == 422  # another module's item


def test_course_diagnostic_is_balanced_and_capped(world):
    for code in ("C.2", "C.3"):
        add_diagnostic_kc(world, world.module, code)
    for i in range(1, 7):
        module = world.prof.post(f"{world.url}/modules", json={"code": f"m{i}", "title": f"Module {i}"})
        assert module.status_code == 201, module.text
        for j in (1, 2):
            add_diagnostic_kc(world, module.json()["id"], f"M{i}.{j}")
    alice = _login(world.app, "alice")
    url = f"{world.url}/onboarding"
    r = alice.get(url)
    assert r.status_code == 200, r.text
    info = r.json()
    assert info["module_id"] is None
    assert len(info["diagnostic"]) == 12
    kc_ids = [item["kc_id"] for item in info["diagnostic"]]
    assert set(kc_ids[:7]) == {"C.1", *(f"M{i}.1" for i in range(1, 7))}
    assert all(code.endswith(".2") for code in kc_ids[7:])
    assert all("answer" not in item for item in info["diagnostic"])
    assert alice.get(url).json()["diagnostic"] == info["diagnostic"]


def test_course_onboarding_applies_answers_to_both_modules(world, signals):
    alice = _login(world.app, "alice")
    url = f"{world.url}/onboarding"
    wrong = {"item_id": "S.1-q1", "choice": "B"}
    bad = {"item_id": "HBP.1-q1", "choice": "A"}
    assert alice.post(url, json={"answers": [Q1, bad]}).status_code == 422
    assert rows("evidence_log") == []

    r = alice.post(url, json={"preferences": {"detail": "detailed"}, "answers": [Q1, wrong]})
    assert r.status_code == 200, r.text
    result = r.json()
    assert result["personalized"] and result["assessed"] == {"C.1": True, "S.1": False}
    assert result["skipped"] == []
    assert {k["kc_id"] for k in result["kcs"]} == {"C.1", "S.1"}
    assert {m["module_id"]: (m["title"], [k["kc_id"] for k in m["kcs"]]) for m in result["modules"]} == {
        world.module: ("Circuits", ["C.1"]), signals: ("Signals", ["S.1"])}
    assert {(r["course_id"], r["kc_id"], r["kind"]) for r in rows("evidence_log")} == {
        (world.course, "C.1", "diagnostic"), (world.course, "S.1", "diagnostic")}
    assert alice.get(f"{V2}/me/preferences").json()["detail"] == "detailed"


def test_course_onboarding_and_summary_without_consent(world):
    world.enrol("bob")
    bob = _login(world.app, "bob")
    r = bob.post(f"{world.url}/onboarding", json={"preferences": {"detail": "detailed"}, "answers": [Q1]})
    assert r.status_code == 200
    assert r.json() == {"personalized": False, "assessed": {}, "skipped": [], "kcs": []}
    assert rows("evidence_log") == rows("learner_kc_state") == rows("learner_preference") == []
    assert bob.get(f"{V2}/me/consent").json()["given"] is None
    profile = bob.get(f"{world.url}/me/profile").json()
    assert not profile["personalized"] and profile["modules"] == [] and profile["preferences"] is None
    assert "course_summary" not in profile


def test_course_profile_summarizes_both_modules(world, signals):
    add_diagnostic_kc(world, world.module, "C.2", "Power")
    kc_id = add_diagnostic_kc(world, signals, "S.2", "Quantization")
    mc = world.prof.post(f"{world.url}/misconceptions", json={
        "kc_id": kc_id, "code": "S.M1", "statement": "Quantization sets the sampling rate.",
        "correction": "Quantization maps values to discrete levels.", "status": "active"})
    assert mc.status_code == 201, mc.text
    learner = CourseScopes(world.services).get(world.course).learner
    for code in ("C.2", "C.1"):  # equal estimates, saved in reverse ID order
        learner.repo.save_state(world.sid, KcState(kc_id=code, p_mastery=0.97, level="advanced", n_obs=3))
    learner.repo.save_state(world.sid, KcState(kc_id="S.2", p_mastery=0.12, level="basic", n_obs=1))
    assert learner.misconception_stated(world.sid, "S.M1") == "suspected"

    profile = _login(world.app, "alice").get(f"{world.url}/me/profile").json()
    assert profile["course_summary"] == {
        "overall_band": "intermediate", "open_misconceptions": 1, "assessed_kcs": 3, "total_kcs": 4,
        "strongest": [{"kc_id": "C.1", "name": "Ohm's law", "band": "mastered"},
                      {"kc_id": "C.2", "name": "Power", "band": "mastered"}],
        "weakest": [{"kc_id": "S.2", "name": "Quantization", "band": "basic"}],
    }
    assert [m["code"] for m in profile["modules"]] == ["circuits", "signals"]
    assert "p_mastery" not in str(profile)
    # m-10: the topic with no evidence is not shown as "basic"
    assert {k["kc_id"]: k["band"] for m in profile["modules"] for k in m["kcs"]}["S.1"] == "not_assessed"


def test_a_small_profile_does_not_list_one_band_as_strongest_and_weakest(world, signals):
    """m-10: two assessed topics of the same band are neither strongest nor weakest."""
    add_diagnostic_kc(world, signals, "S.2", "Quantization")
    learner = CourseScopes(world.services).get(world.course).learner
    learner.repo.save_state(world.sid, KcState(kc_id="C.1", p_mastery=0.2, level="basic", n_obs=2))
    learner.repo.save_state(world.sid, KcState(kc_id="S.2", p_mastery=0.1, level="basic", n_obs=1))
    alice = _login(world.app, "alice")
    summary = alice.get(f"{world.url}/me/profile").json()["course_summary"]
    assert summary["assessed_kcs"] == 2 and summary["strongest"] == [] and summary["weakest"] == []

    learner.repo.save_state(world.sid, KcState(kc_id="C.1", p_mastery=0.6, level="intermediate", n_obs=3))
    summary = alice.get(f"{world.url}/me/profile").json()["course_summary"]
    assert [k["kc_id"] for k in summary["strongest"]] == ["C.1"]
    assert [k["kc_id"] for k in summary["weakest"]] == ["S.2"]


def test_without_consent_nothing_is_stored(world):
    alice = _login(world.app, "alice")
    alice.put(f"{V2}/me/consent", json={"given": False})
    r = alice.post(f"{world.url}/check", json=Q1)
    assert r.status_code == 200 and r.json()["kc_level"] is None
    assert rows("evidence_log") == []
    assert alice.get(f"{world.url}/me/profile").json()["personalized"] is False


def test_the_instructor_sees_a_student_only_in_mode_b_after_the_acknowledgement(world):
    alice = _login(world.app, "alice")
    overview, plan_url = (f"{world.url}/students/{world.sid}/overview",
                          f"{world.url}/students/{world.sid}/plan")
    plan = {"focus_kcs": ["C.1"], "goal": "intermediate", "notes": "Review the basics."}
    alice.post(f"{world.url}/check", json=Q1)  # before any visibility: never shown later

    def hidden():
        assert world.prof.get(overview).status_code == 404
        assert world.prof.put(plan_url, json=plan).status_code == 404
        assert world.prof.get(plan_url).status_code == 404

    hidden()  # mode A
    assert alice.post(f"{world.url}/me/visibility", json={"action": "acknowledge"}).status_code == 409
    set_mode(world, "B")
    hidden()  # mode B, not acknowledged yet
    seen = alice.post(f"{world.url}/me/visibility", json={"action": "acknowledge"}).json()
    assert seen["visible_to_instructor"] and seen["acknowledged"] and seen["visible_since"]

    body = world.prof.get(overview).json()
    assert body["kcs"] == [] and body["checks_answered"] == 0  # the earlier answer stays hidden
    alice.post(f"{world.url}/check", json=Q1)
    body = world.prof.get(overview).json()
    assert [k["kc_code"] for k in body["kcs"]] == ["C.1"] and body["checks_answered"] == 1
    views = [a for a in rows("audit_log") if a["action"] == "learner.overview.view"]
    assert len(views) == 2 and views[0]["details"] == {"student_id": world.sid}

    saved = world.prof.put(plan_url, json=plan)
    assert saved.status_code == 200 and saved.json()["focus_kcs"] == ["C.1"]
    assert world.prof.get(plan_url).json()["goal"] == "intermediate"
    assert alice.get(f"{world.url}/me/profile").json()["plan"]["notes"] == "Review the basics."
    assert world.prof.put(plan_url, json={**plan, "focus_kcs": ["HBP.1"]}).status_code == 422

    out = alice.post(f"{world.url}/me/visibility", json={"action": "opt_out"}).json()
    assert out["opted_out"] and not out["visible_to_instructor"]
    hidden()
    assert alice.get(f"{world.url}/me/profile").json()["plan"] is None
    alice.post(f"{world.url}/me/visibility", json={"action": "opt_in"})
    body = world.prof.get(overview).json()  # a new start: nothing from before the opt-in
    assert body["kcs"] == [] and world.prof.get(plan_url).status_code == 404

    set_mode(world, "A")  # back to A: nobody is visible, and B needs a new acknowledgement
    hidden()
    set_mode(world, "B")
    hidden()
    assert alice.get(f"{world.url}/me/profile").json()["visibility"]["acknowledged"] is False


def test_mastery_for_the_instructor_uses_only_answers_since_the_acknowledgement(world):
    world.enrol("bob")
    world.consent("bob")
    bob_sid = world.students["bob"].student_id
    alice, bob = _login(world.app, "alice"), _login(world.app, "bob")
    for _ in range(3):  # hidden wrong answers: they must not lower what the instructor sees later
        alice.post(f"{world.url}/check", json={**Q1, "choice": "B"})
    set_mode(world, "B")
    for student in (alice, bob):
        student.post(f"{world.url}/me/visibility", json={"action": "acknowledge"})
        student.post(f"{world.url}/check", json=Q1)
    seen = {sid: world.prof.get(f"{world.url}/students/{sid}/overview").json()["kcs"]
            for sid in (world.sid, bob_sid)}
    assert seen[world.sid] == seen[bob_sid] and seen[world.sid][0]["kc_code"] == "C.1"


def test_instructor_plan_reads_are_audited(world):
    alice = _login(world.app, "alice")
    set_mode(world, "B")
    alice.post(f"{world.url}/me/visibility", json={"action": "acknowledge"})
    plan_url = f"{world.url}/students/{world.sid}/plan"
    world.prof.put(plan_url, json={"focus_kcs": ["C.1"], "goal": "basic", "notes": ""})
    for _ in range(2):
        assert world.prof.get(plan_url).status_code == 200
    alice.get(f"{world.url}/me/profile")  # the student's own read is not an instructor view
    views = [a for a in rows("audit_log") if a["action"] == "learner.plan.view"]
    assert len(views) == 2 and views[0]["details"] == {"student_id": world.sid}


def test_preferences_show_in_the_overview_only_when_set_after_the_acknowledgement(world):
    alice = _login(world.app, "alice")
    alice.put(f"{V2}/me/preferences", json={"detail": "detailed"})  # before: stays hidden
    set_mode(world, "B")
    alice.post(f"{world.url}/me/visibility", json={"action": "acknowledge"})
    overview = f"{world.url}/students/{world.sid}/overview"
    assert world.prof.get(overview).json()["preferences"] is None
    alice.put(f"{V2}/me/preferences", json={"sequencing": "concept_first"})
    prefs = world.prof.get(overview).json()["preferences"]
    assert prefs == {"sequencing": "concept_first", "detail": "detailed", "source": "feedback"}


def test_implicit_hints_do_not_reveal_preferences_set_before_the_acknowledgement(world):
    alice = _login(world.app, "alice")
    alice.put(f"{V2}/me/preferences", json={"detail": "detailed"})  # before: stays hidden
    set_mode(world, "B")
    alice.post(f"{world.url}/me/visibility", json={"action": "acknowledge"})
    # a hint below the streak threshold only updates the counters, not the preferences
    world.services.learner.update_preferences(world.sid, PreferenceSignal(
        dimension="detail", value="detailed", explicit=False, source="implicit"))
    assert world.prof.get(f"{world.url}/students/{world.sid}/overview").json()["preferences"] is None


def test_other_people_cannot_use_the_learner_endpoints(world):
    world.accounts = world.services.accounts
    world.accounts.create_instructor("other", "correct-horse-battery", must_change=False)
    other, bob, alice = _login(world.app, "other"), _login(world.app, "bob"), _login(world.app, "alice")
    set_mode(world, "B")
    alice.post(f"{world.url}/me/visibility", json={"action": "acknowledge"})
    for outsider in (other, bob):  # another course's instructor, a student outside the course
        assert outsider.get(f"{world.url}/students/{world.sid}/overview").status_code == 404
        summary = outsider.get(f"{world.url}/class-summary", params={"module_id": world.module})
        assert summary.status_code == 404
        assert outsider.get(f"{world.url}/me/profile").status_code == 404
        assert outsider.get(f"{world.url}/onboarding").status_code == 404
        assert outsider.post(f"{world.url}/onboarding", json={}).status_code == 404
        assert outsider.post(f"{world.url}/check", json=Q1).status_code == 404
    anon = csrf_client(world.app)
    assert anon.get(f"{world.url}/me/profile").status_code == 401
    assert anon.get(f"{world.url}/onboarding").status_code == 401
    assert anon.post(f"{world.url}/onboarding", json={}).status_code == 401
    world.enrol("bob")  # a classmate is not an instructor
    assert bob.get(f"{world.url}/students/{world.sid}/overview").status_code == 404
    assert bob.get(f"{world.url}/students/{world.sid}/plan").status_code == 404
    assert bob.get(f"{world.url}/class-summary", params={"module_id": world.module}).status_code == 404
    assert world.prof.get(f"{world.url}/me/profile").status_code == 404  # students only
    # an unknown student and a student of another course look the same as a hidden one
    bob_sid = world.students["bob"].student_id
    assert world.prof.get(f"{world.url}/students/nobody/overview").status_code == 404
    assert world.prof.get(f"{world.url}/students/{bob_sid}/overview").status_code == 404  # not acknowledged


def test_class_summary_counts_only_the_course_and_hides_small_groups(make_client):
    with make_client({"learner": {"class_summary_min_group": 2}}) as client:
        world = World(client)
        world.enrol("bob")
        for name in ("alice", "bob"):
            world.consent(name)
            _login(world.app, name).post(f"{world.url}/check", json=Q1)
        r = world.prof.get(f"{world.url}/class-summary", params={"module_id": world.module})
        assert r.status_code == 200 and r.json()["students"] == 2 and not r.json()["suppressed"]
        assert sum(v or 0 for v in r.json()["kcs"][0]["counts"].values()) == 2
        with Session(world.services.engine) as db:  # one student left: too few to show anything
            member = db.exec(CourseMember.__table__.select().where(
                CourseMember.course_id == world.course,
                CourseMember.account_id == world.students["bob"].id)).first()
            db.exec(CourseMember.__table__.delete().where(CourseMember.id == member.id))
            db.commit()
        r = world.prof.get(f"{world.url}/class-summary", params={"module_id": world.module})
        assert r.json()["suppressed"] is True and r.json()["kcs"] == []


def test_a_student_deletes_their_data_in_one_course_only(world):
    alice = _login(world.app, "alice")
    demo = f"{V2}/courses/{world.demo}"
    alice.post(f"{world.url}/check", json=Q1)
    alice.post(f"{world.url}/ask", json={"question": "What is a volt?"})
    alice.post(f"{demo}/ask", json={"question": "What is asthma?"})
    alice.put(f"{V2}/me/preferences", json={"detail": "detailed"})
    assert alice.delete(f"{world.url}/me/learning-data").status_code == 204
    assert rows("evidence_log") == [] and rows("learner_kc_state") == []
    assert {t["course_id"] for t in rows("session_turn")} == {world.demo}
    logs = {(r["course_id"], r["student_id"]) for r in rows("request_log")}
    assert logs == {(world.course, "deleted"), (world.demo, world.sid)}
    assert alice.get(f"{V2}/me/preferences").json()["detail"] == "detailed"
    assert alice.get(f"{V2}/me/consent").json()["given"] is True
    assert alice.get(f"{world.url}/conversations").json() == []
    assert alice.get(f"{world.url}/me/profile").status_code == 200  # still a member


def test_members_list_gives_the_student_id_for_the_learner_endpoints(world):
    members = world.prof.get(f"{world.url}/members").json()
    by_role = {m["role"]: m for m in members}
    assert by_role["student"]["student_id"] == world.sid and by_role["instructor"]["student_id"] is None


@pytest.mark.skipif(os.environ.get("TEST_LEARNER_KNOWLEDGE", "course") != "course",
                    reason="the prerequisite cap belongs to the course model")
def test_the_overview_shows_a_prerequisite_cap_learned_after_the_dependent_kc(world):
    """Course model (S8): answers on a prerequisite after the dependent KC change what the dependent KC shows,
    and the overview reads the final states, not each KC's value at its own last answer."""
    c1 = next(k for k in world.prof.get(f"{world.url}/kcs").json() if k["code"] == "C.1")
    c2 = world.prof.post(f"{world.url}/kcs", json={
        "module_id": world.module, "code": "C.2", "name": "Power", "difficulty": "basic",
        "prerequisite_ids": [c1["id"]]}).json()
    world.prof.post(f"{world.url}/check-items", json={
        "kc_id": c2["id"], "code": "C.2-q1", "level": "basic", "stem": "How much?", "options": OPTIONS,
        "answer": "A", "status": "active"})
    set_mode(world, "B")
    alice = _login(world.app, "alice")
    alice.post(f"{world.url}/me/visibility", json={"action": "acknowledge"})
    for _ in range(4):
        alice.post(f"{world.url}/check", json={"item_id": "C.2-q1", "choice": "A"})
    for _ in range(3):
        alice.post(f"{world.url}/check", json={"item_id": "C.1-q1", "choice": "B"})  # wrong
    kcs = {k["kc_code"]: k["p_mastery"] for k in world.prof.get(
        f"{world.url}/students/{world.sid}/overview").json()["kcs"]}
    assert kcs["C.2"] == pytest.approx(0.25 + 0.75 * kcs["C.1"], abs=1e-6)  # capped by the weak C.1
