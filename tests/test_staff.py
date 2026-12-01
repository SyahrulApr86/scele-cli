"""Teaching-staff commands: lookups, grading, extensions, locks, messages, moderation.

A FakeSession returns canned JSON per wsfunction, so nothing touches the network.
"""

import csv
import json

import pytest
from click.testing import CliRunner

from scele import api, mcp, staff
from scele.cli import main
from scele.session import RequestFailedError

DUE = 1_800_000_000


class Fake:
    base = "https://scele.example"
    token = "T"

    def __init__(self, responses):
        self.responses, self.calls = responses, []

    def ws(self, fn, **params):
        self.calls.append((fn, params))
        if fn not in self.responses:
            raise AssertionError(f"unexpected ws call: {fn}")
        v = self.responses[fn]
        return v(params) if callable(v) else v

    def userid(self):
        return 1

    def pluginfile_url(self, u):
        return u + "?token=T"

    def wrote(self, fn):
        return [p for f, p in self.calls if f == fn]


USERS = [
    {"id": 11, "idnumber": "2406000001", "fullname": "Ani Putri", "roles": [], "groups": []},
    {"id": 12, "idnumber": "2406000002", "fullname": "Budi Santoso", "roles": [], "groups": []},
    {"id": 13, "idnumber": "2406000003", "fullname": "Budi Hartono", "roles": [], "groups": []},
]


def assign_responses(**extra):
    r = {
        "core_course_get_course_module": {"cm": {"modname": "assign", "course": 7, "instance": 90}},
        "mod_assign_get_assignments": {"courses": [{"assignments": [
            {"id": 90, "cmid": 5, "name": "Assignment X", "duedate": DUE, "grade": 100}]}]},
        "core_enrol_get_enrolled_users": USERS,
        "mod_assign_list_participants": [
            {**u, "suspended": False} for u in USERS],
        "mod_assign_get_submissions": {"assignments": [{"submissions": [
            {"userid": 11, "status": "submitted", "timemodified": DUE - 60, "attemptnumber": 0,
             "plugins": [{"type": "file", "fileareas": [{"files": [
                 {"filename": "a.zip", "filesize": 3, "timemodified": DUE - 60,
                  "fileurl": "https://scele.example/pluginfile.php/1/a.zip"}]}]}]},
            {"userid": 12, "status": "submitted", "timemodified": DUE + 3600, "attemptnumber": 0,
             "plugins": []},
            {"userid": 13, "status": "new", "attemptnumber": 0, "plugins": []},
        ]}]},
        "mod_assign_get_grades": {"assignments": [], "warnings": [{"message": "No grades found"}]},
        "mod_assign_get_user_flags": {"assignments": [], "warnings": [{"message": "none"}]},
    }
    r.update(extra)
    return r


# ---------------------------------------------------------------- resolving

def test_resolve_user_by_npm_id_and_name():
    assert staff.resolve_user(USERS, "2406000001")["id"] == 11
    assert staff.resolve_user(USERS, "12")["id"] == 12
    assert staff.resolve_user(USERS, "ani")["id"] == 11


def test_resolve_user_rejects_ambiguous_and_missing():
    with pytest.raises(RequestFailedError, match="matches 2"):
        staff.resolve_user(USERS, "budi")
    with pytest.raises(RequestFailedError, match="no enrolled user"):
        staff.resolve_user(USERS, "nobody")


def test_resolve_assignment_accepts_cmid_or_instance():
    s = Fake(assign_responses())
    assert staff.resolve_assignment(s, "5")["course"] == 7
    with pytest.raises(RequestFailedError):
        staff.resolve_assignment(s, "abc")


# ---------------------------------------------------------------- file names (Windows/macOS safe)

@pytest.mark.parametrize("raw,expected", [
    ("../../etc/passwd", "passwd"),
    ("..\\..\\evil.zip", "evil.zip"),
    ("CON.txt", "_CON.txt"),
    ('a:b*c?.zip', "a_b_c_.zip"),
    ("trailing. ", "trailing"),
    ("C:evil.zip", "C_evil.zip"),
    ("", "file"),
])
def test_safe_name(raw, expected):
    assert staff.safe_name(raw) == expected


def test_safe_name_truncates_but_keeps_extension():
    n = staff.safe_name("x" * 400 + ".zip")
    assert len(n) <= 120 and n.endswith(".zip")


# ---------------------------------------------------------------- submissions table

def test_submission_rows_status_late_and_filters():
    s = Fake(assign_responses())
    data = staff.submission_rows(s, "5")
    by = {r["npm"]: r for r in data["rows"]}
    assert by["2406000001"]["status"] == "submitted" and by["2406000001"]["late"] == ""
    assert by["2406000002"]["late"] == "1h"
    assert by["2406000003"]["status"] == "not submitted"
    assert [r["npm"] for r in staff.submission_rows(s, "5", "missing")["rows"]] == ["2406000003"]
    assert len(staff.submission_rows(s, "5", "late")["rows"]) == 1


def test_extension_removes_lateness_and_grades_are_read():
    s = Fake(assign_responses(
        mod_assign_get_user_flags={"assignments": [{"userflags": [
            {"userid": 12, "extensionduedate": DUE + 7200, "locked": 1}]}]},
        mod_assign_get_grades={"assignments": [{"grades": [
            {"userid": 11, "grade": "90.00000", "attemptnumber": 0},
            {"userid": 12, "grade": "-1.00000", "attemptnumber": 0}]}]}))
    by = {r["npm"]: r for r in staff.submission_rows(s, "5")["rows"]}
    assert by["2406000002"]["late"] == "" and by["2406000002"]["locked"] is True
    assert by["2406000001"]["score"] == "90" and by["2406000001"]["graded"] is True
    assert by["2406000002"]["graded"] is False


def test_suspended_participants_are_skipped():
    r = assign_responses()
    r["mod_assign_list_participants"] = [{**USERS[0], "suspended": True}, {**USERS[1]}]
    assert [x["npm"] for x in staff.submission_rows(Fake(r), "5")["rows"]] == ["2406000002"]


def test_csv_sheet_is_utf8_bom_for_excel(tmp_path):
    rows = [{"npm": "1", "name": "Zoë", "status": "submitted", "submitted": "", "late": "", "score": ""}]
    p = tmp_path / "s.csv"
    staff.write_submissions_csv(p, rows)
    assert p.read_bytes().startswith(b"\xef\xbb\xbf")
    assert staff.read_grade_sheet(p)[0]["who"] == "1"


# ---------------------------------------------------------------- fetching

class FakeResp:
    def __init__(self, data):
        self.data = data

    def iter_content(self, n):
        yield self.data

    def close(self):
        pass


def test_fetch_is_incremental_and_never_clobbers(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "_get_same_origin", lambda s, url: FakeResp(b"zip"))
    s = Fake(assign_responses())
    r1 = staff.fetch_submissions(s, "5", tmp_path)
    assert (r1["new"], r1["students"]) == (1, 1)
    assert (tmp_path / "2406000001" / "a.zip").read_bytes() == b"zip"
    r2 = staff.fetch_submissions(s, "5", tmp_path)
    assert (r2["new"], r2["unchanged"]) == (0, 1)
    (tmp_path / staff.MANIFEST).unlink()
    (tmp_path / "2406000001" / "a.zip").write_bytes(b"mine")
    r3 = staff.fetch_submissions(s, "5", tmp_path)
    assert r3["exists"] == 1 and (tmp_path / "2406000001" / "a.zip").read_bytes() == b"mine"
    r4 = staff.fetch_submissions(s, "5", tmp_path, force=True)
    assert r4["new"] == 1 and (tmp_path / "2406000001" / "a.zip").read_bytes() == b"zip"


def test_fetch_dry_run_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "_get_same_origin", lambda s, url: pytest.fail("downloaded"))
    out = tmp_path / "x"
    r = staff.fetch_submissions(Fake(assign_responses()), "5", out, dry_run=True)
    assert r["new"] == 1 and not out.exists()


def test_fetch_survives_a_failing_file(tmp_path, monkeypatch):
    def boom(s, url):
        raise RuntimeError("net")
    monkeypatch.setattr(api, "_get_same_origin", boom)
    r = staff.fetch_submissions(Fake(assign_responses()), "5", tmp_path)
    assert r["errors"] == 1 and r["new"] == 0


# ---------------------------------------------------------------- grading

def test_grade_validates_range_and_sends_feedback():
    s = Fake(assign_responses(mod_assign_save_grade=None))
    with pytest.raises(RequestFailedError, match="outside 0..100"):
        staff.grade(s, "5", "2406000001", "101")
    with pytest.raises(RequestFailedError, match="not a number"):
        staff.grade(s, "5", "2406000001", "x")
    res = staff.grade(s, "5", "2406000001", "85,5", comment="Good")
    sent = s.wrote("mod_assign_save_grade")[0]
    assert sent["grade"] == 85.5 and sent["userid"] == 11 and sent["attemptnumber"] == -1
    assert sent["plugindata"]["assignfeedbackcomments_editor"]["text"] == "Good"
    assert res["comment_saved"] is True


def test_grade_refuses_scale_assignments():
    r = assign_responses()
    r["mod_assign_get_assignments"] = {"courses": [{"assignments": [
        {"id": 90, "cmid": 5, "name": "S", "duedate": DUE, "grade": -3}]}]}
    with pytest.raises(RequestFailedError, match="point grade"):
        staff.grade_preview(Fake(r), "5", "2406000001", "1")


def test_grade_import_plan_and_batch(tmp_path):
    p = tmp_path / "g.csv"
    with open(p, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerows([["npm", "score", "comment"], ["2406000001", "80", "ok"],
                     ["2406000002", "", ""], ["2406000003", "70", ""]])
    s = Fake(assign_responses(mod_assign_save_grades=[]))
    plan = staff.plan_grade_import(s, "5", p)
    assert len(plan["changes"]) == 2 and plan["blank"] == 1 and not plan["problems"]
    out = staff.grade_import(s, plan)
    batch = s.wrote("mod_assign_save_grades")[0]
    assert out["saved"] == 2 and batch["applytoall"] == 1 and len(batch["grades"]) == 2


def test_grade_import_blocks_everything_when_a_row_is_bad(tmp_path):
    p = tmp_path / "g.csv"
    p.write_text("npm,score\n2406000001,80\n9999999999,70\n", encoding="utf-8")
    s = Fake(assign_responses(mod_assign_save_grades=[]))
    plan = staff.plan_grade_import(s, "5", p)
    assert len(plan["problems"]) == 1
    with pytest.raises(RequestFailedError, match="nothing was saved"):
        staff.grade_import(s, plan)
    assert not s.wrote("mod_assign_save_grades")


def test_grade_import_skips_unchanged_scores(tmp_path):
    p = tmp_path / "g.csv"
    p.write_text("npm,score\n2406000001,90\n", encoding="utf-8")
    s = Fake(assign_responses(mod_assign_get_grades={"assignments": [{"grades": [
        {"userid": 11, "grade": "90.00000", "attemptnumber": 0}]}]}))
    plan = staff.plan_grade_import(s, "5", p)
    assert plan["changes"] == [] and plan["unchanged"] == 1


# ---------------------------------------------------------------- extensions and locks

def test_extend_rules():
    s = Fake(assign_responses(mod_assign_save_user_extensions=[]))
    with pytest.raises(RequestFailedError, match="later than the due date"):
        staff.extend_preview(s, "5", ["2406000001"], "2001-01-01 10:00", False)
    with pytest.raises(RequestFailedError, match="YYYY-MM-DD"):
        staff.extend_preview(s, "5", ["2406000001"], "next week", False)
    plan = staff.extend_preview(s, "5", ["2406000001", "ani"], "2030-01-01 10:00", False)
    assert len(plan["students"]) == 1  # same person twice
    staff.extend(s, plan)
    sent = s.wrote("mod_assign_save_user_extensions")[0]
    assert sent["userids"] == [11] and sent["dates"] == [plan["epoch"]]
    clear = staff.extend_preview(s, "5", ["ani"], None, True)
    assert clear["epoch"] == 0


@pytest.mark.parametrize("action,fn", [
    ("lock", "mod_assign_lock_submissions"), ("unlock", "mod_assign_unlock_submissions"),
    ("revert", "mod_assign_revert_submissions_to_draft")])
def test_submission_state_calls_the_right_function(action, fn):
    s = Fake(assign_responses(**{fn: []}))
    staff.set_submission_state(s, staff.state_preview(s, "5", ["ani"]), action)
    assert s.wrote(fn)[0]["userids"] == [11]


# ---------------------------------------------------------------- messages

def test_remind_targets_only_non_submitters_and_fills_placeholders():
    s = Fake(assign_responses())
    plan = staff.remind_preview(s, "5", "Hi {name}: {assignment} {nope}")
    assert [r["npm"] for r in plan["recipients"]] == ["2406000003"]
    assert plan["recipients"][0]["text"] == "Hi Budi Hartono: Assignment X {nope}"


def test_send_messages_reports_failures():
    s = Fake({"core_message_send_instant_messages": [
        {"msgid": 5, "touserid": 11}, {"msgid": -1, "touserid": 12, "errormessage": "blocked"}]})
    out = staff.send_messages(s, {"recipients": [
        {"user_id": 11, "text": "a"}, {"user_id": 12, "text": "b"}]})
    assert out["sent"] == 1 and out["ok"] is False and out["failed"][0]["error"] == "blocked"


# ---------------------------------------------------------------- forum moderation

def _forum(locked, pinned=False):
    return {
        "mod_forum_get_discussion_posts": {"forumid": 3},
        "mod_forum_get_forum_discussions": {"discussions": [
            {"discussion": 9, "locked": locked, "pinned": pinned}]},
        "mod_forum_set_lock_state": {"locked": not locked},
        "mod_forum_set_pin_state": {},
    }


def test_lock_passes_the_current_state_not_the_target():
    # Moodle's set_lock_state toggles from the state it is given: 0 locks, non-zero unlocks.
    s = Fake(_forum(locked=False))
    staff.moderate(s, "9", lock=True)
    assert s.wrote("mod_forum_set_lock_state")[0]["targetstate"] == 0
    s = Fake(_forum(locked=True))
    staff.moderate(s, "9", lock=False)
    assert s.wrote("mod_forum_set_lock_state")[0]["targetstate"] == 1


def test_moderate_is_idempotent_and_verifies_the_result():
    s = Fake(_forum(locked=True, pinned=True))
    staff.moderate(s, "9", pin=True, lock=True)
    assert not s.wrote("mod_forum_set_lock_state") and not s.wrote("mod_forum_set_pin_state")
    bad = _forum(locked=False)
    bad["mod_forum_set_lock_state"] = {"locked": False}
    with pytest.raises(RequestFailedError, match="did not apply"):
        staff.moderate(Fake(bad), "9", lock=True)


def test_delete_post_reports_refusal():
    with pytest.raises(RequestFailedError, match="not deleted"):
        staff.delete_post(Fake({"mod_forum_delete_post": {"status": False}}), "1")
    assert staff.delete_post(Fake({"mod_forum_delete_post": {"status": True}}), "1")["post"] == 1


# ---------------------------------------------------------------- CLI safety

@pytest.fixture
def cli(monkeypatch):
    s = Fake({**assign_responses(), **_forum(False), "mod_assign_save_grade": None,
              "mod_forum_delete_post": {"status": True}})
    monkeypatch.setattr("scele.cli.SceleSession", lambda *a, **k: s)
    return s, CliRunner()


@pytest.mark.parametrize("args", [
    ["grade", "5", "2406000001", "--score", "80"],
    ["delete-post", "1"],
    ["moderate", "9", "--lock"],
])
def test_writes_need_confirmation(cli, args):
    s, runner = cli
    res = runner.invoke(main, args, input="n\n")
    assert res.exit_code != 0
    assert not s.wrote("mod_assign_save_grade") and not s.wrote("mod_forum_delete_post") \
        and not s.wrote("mod_forum_set_lock_state")


def test_dry_run_writes_nothing(cli):
    s, runner = cli
    res = runner.invoke(main, ["-c", "grade", "5", "2406000001", "--score", "80", "--dry-run"])
    assert res.exit_code == 0 and json.loads(res.stdout)["dry_run"] is True
    assert not s.wrote("mod_assign_save_grade")


def test_yes_skips_the_prompt(cli):
    s, runner = cli
    res = runner.invoke(main, ["grade", "5", "2406000001", "--score", "80", "--yes"])
    assert res.exit_code == 0 and s.wrote("mod_assign_save_grade")


def test_extend_needs_exactly_one_of_until_or_clear(cli):
    _, runner = cli
    assert runner.invoke(main, ["extend", "5", "ani"]).exit_code != 0


def test_staff_write_tools_are_hidden_from_mcp_by_default():
    names = set(mcp.tool_defs(main, allow_writes=False))
    for hidden in ("grade", "grade_import", "extend", "submission_state", "message", "remind",
                   "moderate", "delete_post", "fetch_submissions"):
        assert f"scele_{hidden}" not in names
    on = set(mcp.tool_defs(main, allow_writes=True))
    assert {"scele_grade", "scele_remind", "scele_delete_post"} <= on
    assert {"scele_submissions", "scele_student_grades"} <= names
