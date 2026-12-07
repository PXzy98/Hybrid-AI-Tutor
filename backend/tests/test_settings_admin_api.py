"""Task Z9d: /api/v2 settings (system and course), admin instructor accounts, and the student's preferences
and consent, with access tests: another course's instructor, a student, logged out."""
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.storage.models import CourseMember, SystemSettings
from tests.conftest import PASSWORD, csrf_client

V2 = "/api/v2"


def _login(app, username: str, password: str = PASSWORD) -> TestClient:
    c = csrf_client(app)
    r = c.post(f"{V2}/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def world(make_client):
    with make_client() as client:
        services = client.app.state.services
        accounts = services.accounts
        accounts.create_admin("root", PASSWORD, must_change=False)
        accounts.create_instructor("prof", PASSWORD, must_change=False)
        accounts.create_instructor("other", PASSWORD, must_change=False)
        alice, _ = accounts.create_student("alice", "Alice")
        accounts.set_password(alice.id, PASSWORD, must_change=False)
        app = client.app
        people = {name: _login(app, name) for name in ("root", "prof", "other", "alice")}
        course = people["prof"].post(f"{V2}/courses", json={"code": "ELG 5902", "title": "Fictional",
                                                            "course_type": "ece"}).json()["id"]
        with Session(services.engine) as db:
            db.add(CourseMember(course_id=course, account_id=alice.id, role="student", status="active"))
            db.commit()
        yield {"app": app, "services": services, "course": course, "anon": csrf_client(app), **people}


def test_system_settings_are_admin_only_versioned_and_restorable(world):
    root = world["root"]
    for who in ("prof", "alice"):
        assert world[who].get(f"{V2}/admin/settings").status_code == 403
        assert world[who].get(f"{V2}/admin/settings/apply-status").status_code == 403
    assert world["anon"].get(f"{V2}/admin/settings").status_code == 401
    current = root.get(f"{V2}/admin/settings").json()
    r = root.put(f"{V2}/admin/settings", json={"values": {"enabled_course_types": ["ece"]},
                                               "version": current["version"]})
    assert r.status_code == 200 and r.json()["values"]["enabled_course_types"] == ["ece"]
    stale = root.put(f"{V2}/admin/settings", json={"values": {}, "version": current["version"]})
    assert stale.status_code == 409 and stale.json()["code"] == "conflict"
    bad = root.put(f"{V2}/admin/settings", json={"values": {"checkers": []}, "version": r.json()["version"]})
    assert bad.status_code == 422 and "cannot be switched off" in bad.json()["detail"]
    history = root.get(f"{V2}/admin/settings/history").json()
    assert history[0]["changed"] == ["enabled_course_types"]
    first = r.json()["version"]
    root.put(f"{V2}/admin/settings", json={"values": {"enabled_course_types": ["ece", "general"]},
                                           "version": first})
    restored = root.post(f"{V2}/admin/settings/restore/{history[0]['id']}")
    assert restored.status_code == 200 and restored.json()["values"]["enabled_course_types"] == ["ece"]
    status = root.get(f"{V2}/admin/settings/apply-status").json()
    assert status["apply_state"] == "applied" and status["version"] == restored.json()["version"]
    assert all(p["kind"] in ("api", "worker") for p in status["processes"])


def test_system_settings_list_what_the_admin_page_may_offer(world):
    choices = world["root"].get(f"{V2}/admin/settings").json()["choices"]
    assert set(choices["required_checkers"]) == {"medical_safety", "pii_leak", "profile_leak"}
    assert set(choices["required_checkers"]) <= set(choices["checkers"])
    assert choices["knowledge_models"]
    assert {"ece", "general", "medical_science"} <= set(choices["course_types"])
    # the choices are not stored: a save returns them again
    current = world["root"].get(f"{V2}/admin/settings").json()
    model = choices["knowledge_models"][0]
    r = world["root"].put(f"{V2}/admin/settings", json={"values": {"knowledge_model": model},
                                                        "version": current["version"]})
    assert r.status_code == 200 and "choices" in r.json()


def test_system_settings_say_what_an_unset_value_means(world):
    """V17 W9: empty fields on the admin page show the config file's value instead of nothing."""
    from app.core.config import get_settings

    config = get_settings()
    out = world["root"].get(f"{V2}/admin/settings").json()
    assert out["values"]["level_basic_below"] is None  # nothing stored ...
    defaults = out["defaults"]  # ... so the config value applies
    assert defaults["level_basic_below"] == config.learner.levels.basic_below
    assert defaults["level_hysteresis"] == config.learner.levels.hysteresis
    assert defaults["local_llm_model"] == config.llm.local.model
    assert "ece" in defaults["enabled_course_types"] and defaults["default_local_endpoint_id"] is None
    stored = world["root"].put(f"{V2}/admin/settings", json={"values": {"level_hysteresis": 0.1},
                                                             "version": out["version"]}).json()
    assert stored["values"]["level_hysteresis"] == 0.1 and stored["defaults"] == defaults


def test_an_emptied_local_model_field_goes_back_to_the_deployment_value(world):
    """Q6: the admin page sends "" for an emptied field; it was refused (422), so the URL could not be
    reset."""
    root = world["root"]
    version = root.get(f"{V2}/admin/settings").json()["version"]
    bad = root.put(f"{V2}/admin/settings", json={"values": {"local_llm_url": "not a url"},
                                                 "version": version})
    assert bad.status_code == 422
    emptied = root.put(f"{V2}/admin/settings", json={"values": {"local_llm_url": " ", "local_llm_model": ""},
                                                     "version": version})
    assert emptied.status_code == 200
    values = emptied.json()["values"]
    assert values["local_llm_url"] is None and values["local_llm_model"] is None


def test_a_system_change_being_applied_locks_the_settings(world):
    root = world["root"]
    version = root.get(f"{V2}/admin/settings").json()["version"]
    with Session(world["services"].engine) as db:
        row = db.get(SystemSettings, 1) or SystemSettings(id=1, version=version)
        row.apply_state, row.apply_target_version = "applying", row.version
        db.add(row)
        db.commit()
    r = root.put(f"{V2}/admin/settings", json={"values": {}, "version": version})
    assert r.status_code == 423 and r.json()["code"] == "settings_applying"
    assert root.get(f"{V2}/admin/settings/apply-status").json()["apply_state"] == "applying"


def test_course_settings_belong_to_the_course_instructors(world):
    url = f"{V2}/courses/{world['course']}/settings"
    prof = world["prof"]
    for who in ("other", "alice"):
        assert world[who].get(url).status_code == 404
        assert world[who].put(url, json={"values": {}, "version": 0}).status_code == 404
        assert world[who].get(f"{url}/history").status_code == 404
    assert world["anon"].get(url).status_code == 401
    current = prof.get(url).json()
    assert current == {"values": {k: None for k in current["values"]}, "version": 0}
    assert not any(k.startswith("usage_") for k in current["values"])  # config only for now (guide 4.4)
    r = prof.put(url, json={"values": {"usage_questions_per_day": 5}, "version": 0})
    assert r.status_code == 200 and r.json()["version"] == 0  # the unknown field is ignored, nothing saved
    r = prof.put(url, json={"values": {"local_only": True, "routing_threshold": 0.7}, "version": 0})
    assert r.status_code == 200 and r.json()["values"]["local_only"] is True
    assert prof.put(url, json={"values": {}, "version": 0}).status_code == 409
    assert world["services"].effective(world["course"]).local_only is True
    entry = prof.get(f"{url}/history").json()[0]
    assert sorted(entry["changed"]) == ["local_only", "routing_threshold"]
    # an entry of another course, or of the system, is not restorable here
    other_course = world["other"].post(f"{V2}/courses", json={"code": "ELG 1", "title": "O",
                                                              "course_type": "ece"}).json()["id"]
    other_url = f"{V2}/courses/{other_course}/settings"
    world["other"].put(other_url, json={"values": {"local_only": False}, "version": 0})
    foreign = world["other"].get(f"{other_url}/history").json()[0]["id"]
    assert prof.post(f"{url}/restore/{foreign}").status_code == 404
    assert world["other"].post(f"{other_url}/restore/{entry['id']}").status_code == 404
    root = world["root"]
    v = root.get(f"{V2}/admin/settings").json()["version"]
    root.put(f"{V2}/admin/settings", json={"values": {"weak_evidence": False}, "version": v})
    system_entry = root.get(f"{V2}/admin/settings/history").json()[0]["id"]
    assert prof.post(f"{url}/restore/{system_entry}").status_code == 404
    assert root.post(f"{V2}/admin/settings/restore/{entry['id']}").status_code == 404
    prof.put(url, json={"values": {}, "version": 1})
    assert prof.post(f"{url}/restore/{entry['id']}").json()["values"]["local_only"] is True


def test_admin_manages_instructor_accounts(world):
    root, app = world["root"], world["app"]
    assert world["prof"].get(f"{V2}/admin/instructors").status_code == 403
    assert world["anon"].get(f"{V2}/admin/instructors").status_code == 401
    r = root.post(f"{V2}/admin/instructors", json={"email": "New.Prof@uottawa.ca", "display_name": "Dr. New"})
    assert r.status_code == 201, r.text
    new = r.json()
    assert (new["username"], new["email"], new["role"]) == ("new.prof", "new.prof@uottawa.ca", "instructor")
    assert root.post(f"{V2}/admin/instructors", json={"email": "new.prof@uottawa.ca",
                                                      "display_name": "Again"}).status_code == 409
    me = _login(app, "new.prof@uottawa.ca", new["temporary_password"]).get(f"{V2}/auth/me").json()
    assert me["must_change_password"] is True and me["memberships"] == []  # no demo membership
    listed = {a["username"] for a in root.get(f"{V2}/admin/instructors").json()}
    assert {"root", "prof", "other", "new.prof"} <= listed and "alice" not in listed
    aid = new["account_id"]
    assert root.patch(f"{V2}/admin/instructors/{aid}", json={"active": False}).json()["active"] is False
    bad = csrf_client(app).post(f"{V2}/auth/login", json={"username": "new.prof",
                                                         "password": new["temporary_password"]})
    assert bad.status_code == 403  # the right password of a deactivated account (ACC m-26)
    promoted = root.patch(f"{V2}/admin/instructors/{aid}", json={"active": True, "role": "admin"})
    assert promoted.json()["role"] == "admin"
    temp = root.post(f"{V2}/admin/instructors/{aid}/reset-password").json()["temporary_password"]
    assert _login(app, "new.prof", temp).get(f"{V2}/admin/instructors").status_code == 403  # change first
    root_id = root.get(f"{V2}/auth/me").json()["account_id"]
    assert root.patch(f"{V2}/admin/instructors/{root_id}", json={"active": False}).status_code == 422
    assert root.patch(f"{V2}/admin/instructors/{root_id}", json={"role": "instructor"}).status_code == 422
    student_id = world["alice"].get(f"{V2}/auth/me").json()["account_id"]
    assert root.patch(f"{V2}/admin/instructors/{student_id}", json={"active": False}).status_code == 404
    assert root.post(f"{V2}/admin/instructors/{student_id}/reset-password").status_code == 404


def test_students_set_their_own_global_preferences_and_consent(world):
    alice = world["alice"]
    for who in ("prof", "root"):
        assert world[who].get(f"{V2}/me/preferences").status_code == 403
        assert world[who].put(f"{V2}/me/consent", json={"given": True}).status_code == 403
    assert world["anon"].get(f"{V2}/me/consent").status_code == 401
    assert alice.get(f"{V2}/me/consent").json() == {"given": None}
    assert alice.put(f"{V2}/me/preferences", json={"detail": "detailed"}).status_code == 409  # no consent
    assert alice.put(f"{V2}/me/consent", json={"given": True}).json() == {"given": True}
    r = alice.put(f"{V2}/me/preferences", json={"detail": "detailed", "sequencing": "concept_first"})
    assert r.status_code == 200
    assert (r.json()["detail"], r.json()["sequencing"]) == ("detailed", "concept_first")
    assert alice.get(f"{V2}/me/preferences").json()["detail"] == "detailed"
    assert alice.put(f"{V2}/me/preferences", json={"detail": "loud"}).status_code == 422
    assert alice.put(f"{V2}/me/consent", json={"given": False}).json() == {"given": False}
    assert alice.get(f"{V2}/me/preferences").json()["detail"] == "concise"  # withdrawing forgets the profile


def test_level_limits_are_explained_in_plain_words(world):
    """ACC m-24: the refusals name the levels, not internal field names, and an intermediate level narrower
    than twice the buffer is refused (0.40 / 0.42 with a buffer of 0.05 was accepted)."""
    root = world["root"]
    version = root.get(f"{V2}/admin/settings").json()["version"]

    def put(**values):
        return root.put(f"{V2}/admin/settings", json={"values": values, "version": version})

    order = put(level_basic_below=0.8, level_advanced_above=0.7)
    assert order.status_code == 422
    assert order.json()["detail"] == ("the basic level must end below the start of the advanced level, "
                                      "both between 0 and 1")
    band = put(level_basic_below=0.40, level_advanced_above=0.42, level_hysteresis=0.05)
    assert band.status_code == 422
    assert band.json()["detail"] == ("the intermediate level must be at least twice as wide as the "
                                     "level buffer")
    assert "level_" not in order.json()["detail"] + band.json()["detail"]
    ok = put(level_basic_below=0.40, level_advanced_above=0.50, level_hysteresis=0.05)
    assert ok.status_code == 200, ok.text


def test_a_deactivated_account_is_told_so_only_with_the_right_password(world):
    """ACC m-26: with the right password a deactivated account learns why it cannot log in; with a wrong one
    the answer is the generic one, so nothing is revealed to someone guessing."""
    services = world["services"]
    bob, _ = services.accounts.create_student("bob", "Bob")
    services.accounts.set_password(bob.id, PASSWORD, must_change=False)
    services.accounts.update_student(bob.id, active=False)
    anon = csrf_client(world["app"])
    right = anon.post(f"{V2}/auth/login", json={"username": "bob", "password": PASSWORD})
    assert right.status_code == 403 and "deactivated" in right.json()["detail"]
    wrong = anon.post(f"{V2}/auth/login", json={"username": "bob", "password": PASSWORD + "x"})
    assert wrong.status_code == 401 and wrong.json()["detail"] == "invalid username or password"
    unknown = anon.post(f"{V2}/auth/login", json={"username": "nobody", "password": PASSWORD})
    assert unknown.status_code == 401 and unknown.json()["detail"] == "invalid username or password"
    v1 = anon.post("/api/v1/auth/login", json={"username": "bob", "password": PASSWORD})
    assert v1.status_code == 401  # API v1 is frozen: the generic refusal
