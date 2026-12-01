"""Teaching-staff operations (asdos / teacher): roster lookups, submissions, grading,
extensions, submission locks, messages and forum moderation.

Everything goes through the same Moodle web-service API as the rest of the CLI, so the
caller needs the matching capability on SCELE (`mod/assign:grade`, `mod/forum:pindiscussions`,
...). When the account lacks it, Moodle answers with an error that is passed through.

State-changing functions come in pairs: `plan_*` / `*_preview` read what would change and
write nothing; the plain function does the write. The CLI always shows the preview first.
"""

import csv
import json
import os
import re
from pathlib import Path

from . import api
from .models import Grade
from .session import RequestFailedError, SceleSession
from .textutil import clean_html, duration, parse_wib, wib

MANIFEST = ".scele-submissions.json"
_CHUNK = 50
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WIN_RESERVED = {"CON", "PRN", "AUX", "NUL",
                 *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


# ---------------------------------------------------------------- resolving things

def resolve_assignment(s: SceleSession, ref: str) -> dict:
    """Find an assignment by cmid (preferred) or instance id.

    Returns the `mod_assign_get_assignments` entry plus a `course` key.
    """
    if not str(ref).isdigit():
        raise RequestFailedError(f"assignment reference must be a number, got {ref!r}")
    n = int(ref)
    course = instance = None
    for call in (
        lambda: s.ws("core_course_get_course_module", cmid=n),
        lambda: s.ws("core_course_get_course_module_by_instance", module="assign", instance=n),
    ):
        try:
            cm = (call() or {}).get("cm") or {}
        except RequestFailedError:
            continue
        if cm.get("modname") == "assign":
            course, instance = int(cm["course"]), int(cm["instance"])
            break
    if course is None:
        raise RequestFailedError(f"assignment {ref} not found (use the cmid or instance id)")
    data = s.ws("mod_assign_get_assignments", courseids=[course]) or {}
    for c in data.get("courses") or []:
        for a in c.get("assignments") or []:
            if a.get("id") == instance:
                return {**a, "course": course}
    raise RequestFailedError(f"assignment {ref} is not visible to this account")


def enrolled_users(s: SceleSession, course_id) -> list[dict]:
    return s.ws("core_enrol_get_enrolled_users", courseid=int(course_id)) or []


def resolve_user(users: list[dict], ref: str) -> dict:
    """Match a student by NPM (idnumber), Moodle user id, or a unique name fragment."""
    ref = str(ref).strip()
    if not ref:
        raise RequestFailedError("empty student reference")
    if ref.isdigit():
        hit = [u for u in users if str(u.get("idnumber") or "") == ref]
        if not hit:
            hit = [u for u in users if str(u.get("id")) == ref]
    else:
        hit = [u for u in users if ref.casefold() in (u.get("fullname") or "").casefold()]
    if len(hit) == 1:
        return hit[0]
    if not hit:
        raise RequestFailedError(f"no enrolled user matches {ref!r} (NPM, user id or name)")
    shown = ", ".join(f"{u.get('idnumber') or u.get('id')}" for u in hit[:8])
    raise RequestFailedError(f"{ref!r} matches {len(hit)} people ({shown}); use the NPM")


def _npm(user: dict) -> str:
    return str(user.get("idnumber") or "") or f"id{user.get('id')}"


def safe_name(name: str, limit: int = 120) -> str:
    """A file name that is valid on Linux, macOS and Windows and cannot leave its folder."""
    # Split by hand: os.path.basename on Windows would treat "a:" as a drive and drop it.
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = _BAD_CHARS.sub("_", base).strip(" .")
    stem, ext = os.path.splitext(base)
    if stem.upper() in _WIN_RESERVED:
        stem = "_" + stem
    if len(stem) + len(ext) > limit:
        stem = stem[: max(limit - len(ext), 1)]
    return (stem + ext) or "file"


def _safe_dir(npm: str) -> str:
    return npm if re.fullmatch(r"[\w-]{1,40}", npm) else safe_name(npm, 40)


# ---------------------------------------------------------------- reading submissions

def _participants(s: SceleSession, assignid: int) -> list[dict]:
    rows = s.ws("mod_assign_list_participants", assignid=assignid, groupid=0, filter="") or []
    return [p for p in rows if not p.get("suspended")]


def _latest_grades(s: SceleSession, assignid: int) -> dict[int, dict]:
    out: dict[int, dict] = {}
    data = s.ws("mod_assign_get_grades", assignmentids=[assignid]) or {}
    for a in data.get("assignments") or []:
        for g in a.get("grades") or []:
            uid = int(g["userid"])
            if uid not in out or g.get("attemptnumber", 0) >= out[uid].get("attemptnumber", 0):
                out[uid] = g
    return out


def _flags(s: SceleSession, assignid: int) -> dict[int, dict]:
    data = s.ws("mod_assign_get_user_flags", assignmentids=[assignid]) or {}
    return {int(f["userid"]): f
            for a in data.get("assignments") or [] for f in a.get("userflags") or []}


def _raw_submissions(s: SceleSession, assignid: int) -> dict[int, dict]:
    data = s.ws("mod_assign_get_submissions", assignmentids=[assignid]) or {}
    out: dict[int, dict] = {}
    for a in data.get("assignments") or []:
        for sub in a.get("submissions") or []:
            uid = int(sub["userid"])
            if uid not in out or sub.get("attemptnumber", 0) >= out[uid].get("attemptnumber", 0):
                out[uid] = sub
    return out


def _sub_files(sub: dict) -> list[dict]:
    return [f for pl in sub.get("plugins") or [] if pl.get("type") == "file"
            for fa in pl.get("fileareas") or [] for f in fa.get("files") or []]


def _sub_text(sub: dict) -> str:
    for pl in sub.get("plugins") or []:
        if pl.get("type") == "onlinetext":
            for ef in pl.get("editorfields") or []:
                if ef.get("text"):
                    return ef["text"]
    return ""


def _score(g: dict | None) -> str:
    if not g:
        return ""
    try:
        v = float(g.get("grade"))
    except (TypeError, ValueError):
        return ""
    return "" if v < 0 else f"{v:g}"


def submission_rows(s: SceleSession, ref: str, only: str | None = None) -> dict:
    """One row per participant: status, lateness, grade, extension, lock."""
    a = resolve_assignment(s, ref)
    aid = int(a["id"])
    parts = _participants(s, aid)
    subs = _raw_submissions(s, aid)
    grades = _latest_grades(s, aid)
    flags = _flags(s, aid)
    due = a.get("duedate") or 0
    rows = []
    for p in parts:
        uid = int(p["id"])
        sub = subs.get(uid) or {}
        status = sub.get("status") or "new"
        label = {"new": "not submitted", "": "not submitted"}.get(status, status)
        fl = flags.get(uid) or {}
        ext = fl.get("extensionduedate") or 0
        eff_due = max(due, ext) if due else 0
        sent = sub.get("timemodified") if status in ("submitted", "draft", "reopened") else 0
        late = ""
        if status == "submitted" and eff_due and sent and sent > eff_due:
            late = duration(sent - eff_due) or "<1m"
        g = grades.get(uid)
        rows.append({
            "npm": str(p.get("idnumber") or ""),
            "user_id": str(uid),
            "name": clean_html(p.get("fullname")),
            "groups": [x.get("name") for x in p.get("groups") or [] if x.get("name")],
            "status": label,
            "submitted": wib(sent),
            "late": late,
            "files": len(_sub_files(sub)),
            "graded": g is not None and _score(g) != "",
            "score": _score(g),
            "extension": wib(ext),
            "locked": bool(fl.get("locked")),
        })
    pick = {
        None: lambda r: True,
        "submitted": lambda r: r["status"] == "submitted",
        "draft": lambda r: r["status"] == "draft",
        "missing": lambda r: r["status"] != "submitted",
        "late": lambda r: bool(r["late"]),
        "ungraded": lambda r: r["status"] == "submitted" and not r["graded"],
        "graded": lambda r: r["graded"],
    }[only]
    rows = sorted((r for r in rows if pick(r)), key=lambda r: (r["npm"], r["name"]))
    return {"assignment": clean_html(a.get("name")), "id": str(aid), "cmid": str(a.get("cmid")),
            "course_id": str(a["course"]), "due": wib(due), "max_score": a.get("grade"),
            "participants": len(parts), "rows": rows}


def write_submissions_csv(path: Path, rows: list[dict]) -> int:
    """Grading sheet: fill `score` / `comment`, then feed it to `grade-import`."""
    cols = ["npm", "name", "status", "submitted", "late", "score", "comment"]
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({**r, "comment": ""})
    return len(rows)


# ---------------------------------------------------------------- fetching submissions

def _load_manifest(dest: Path) -> dict:
    try:
        return json.loads((dest / MANIFEST).read_text(encoding="utf-8")).get("files", {})
    except (OSError, ValueError):
        return {}


def _save_manifest(dest: Path, assignid: int, files: dict) -> None:
    tmp = dest / (MANIFEST + ".part")
    tmp.write_text(json.dumps({"assignment": assignid, "files": files}, indent=1), encoding="utf-8")
    os.replace(tmp, dest / MANIFEST)


def _fetch_file(s: SceleSession, fileurl: str, target: Path) -> None:
    resp = api._get_same_origin(s, s.pluginfile_url(fileurl))
    part = target.with_name(target.name + ".part")
    try:
        with open(part, "wb") as fh:
            for chunk in resp.iter_content(8192):
                if chunk:
                    fh.write(chunk)
        os.replace(part, target)
    finally:
        resp.close()
        part.unlink(missing_ok=True)


def fetch_submissions(s: SceleSession, ref: str, dest: Path, include_drafts: bool = False,
                      dry_run: bool = False, force: bool = False,
                      progress=None) -> dict:
    """Download every student's submission into `<dest>/<NPM>/`.

    A manifest records size and modification time, so a re-run only fetches new or
    resubmitted files. Files already on disk that the manifest does not know are left
    alone unless `force` is set.
    """
    a = resolve_assignment(s, ref)
    aid = int(a["id"])
    users = {int(p["id"]): p for p in _participants(s, aid)}
    subs = _raw_submissions(s, aid)
    manifest = _load_manifest(dest)
    results, new_manifest = [], dict(manifest)
    counts = {"new": 0, "updated": 0, "unchanged": 0, "exists": 0, "errors": 0}
    students = 0
    for uid, sub in sorted(subs.items(), key=lambda kv: _npm(users.get(kv[0], {"id": kv[0]}))):
        if uid not in users:
            continue
        st = sub.get("status")
        if st != "submitted" and not (include_drafts and st == "draft"):
            continue
        files = [(safe_name(f.get("filename")), f.get("filesize"), f.get("timemodified"),
                  f.get("fileurl")) for f in _sub_files(sub)]
        text = _sub_text(sub)
        if not files and not text:
            continue
        students += 1
        npm = _npm(users[uid])
        folder = dest / _safe_dir(npm)
        items = list(files)
        if text:
            items.append(("onlinetext.html", len(text.encode("utf-8")), sub.get("timemodified"), None))
        seen: set[str] = set()
        for name, size, mod, url in items:
            while name.casefold() in seen:
                name = "dup_" + name
            seen.add(name.casefold())
            key = f"{folder.name}/{name}"
            target = folder / name
            known = manifest.get(key)
            if known and known == {"size": size, "modified": mod} and target.exists():
                status = "unchanged"
            elif target.exists() and not known and not force:
                status = "exists"
            else:
                status = "updated" if known else "new"
            counts[status] += 1
            results.append({"npm": npm, "file": name, "size": size, "status": status})
            if dry_run or status in ("unchanged", "exists"):
                continue
            try:
                folder.mkdir(parents=True, exist_ok=True)
                if url:
                    _fetch_file(s, url, target)
                else:
                    target.write_text(text, encoding="utf-8")
                new_manifest[key] = {"size": size, "modified": mod}
                if progress:
                    progress(key)
            except Exception as e:  # noqa: BLE001 - one bad file must not stop the batch
                counts["errors"] += 1
                counts[status] -= 1
                results[-1]["status"] = f"error: {type(e).__name__}"
    if not dry_run and new_manifest != manifest:
        dest.mkdir(parents=True, exist_ok=True)
        _save_manifest(dest, aid, new_manifest)
    return {"ok": True, "action": "fetch-submissions", "assignment": clean_html(a.get("name")),
            "dest": str(dest), "dry_run": dry_run, "students": students, **counts, "files": results}


# ---------------------------------------------------------------- grading

def _max_points(a: dict) -> float:
    g = a.get("grade")
    if not isinstance(g, (int, float)) or g <= 0:
        raise RequestFailedError(
            "this assignment does not use a point grade (scale or no grade); "
            "grade it in the SCELE web interface")
    return float(g)


def _parse_score(text, maximum: float, allow_over: bool) -> float:
    try:
        v = float(str(text).replace(",", "."))
    except ValueError:
        raise RequestFailedError(f"score {text!r} is not a number") from None
    if v < 0 or (v > maximum and not allow_over):
        raise RequestFailedError(f"score {v:g} is outside 0..{maximum:g} (use --allow-over to exceed)")
    return v


def _feedback(comment: str | None) -> dict:
    if not comment:
        return {}
    return {"plugindata": {"assignfeedbackcomments_editor": {"text": comment, "format": 1}}}


def grade_preview(s: SceleSession, ref: str, student: str, score, comment: str | None = None,
                  allow_over: bool = False) -> dict:
    a = resolve_assignment(s, ref)
    maximum = _max_points(a)
    user = resolve_user(enrolled_users(s, a["course"]), student)
    new = _parse_score(score, maximum, allow_over)
    cur = _score(_latest_grades(s, int(a["id"])).get(int(user["id"])))
    return {"assignment": clean_html(a.get("name")), "assignment_id": int(a["id"]),
            "npm": _npm(user), "name": clean_html(user.get("fullname")), "user_id": int(user["id"]),
            "current": cur, "new": f"{new:g}", "max": f"{maximum:g}", "comment": comment or "",
            "markingworkflow": bool(a.get("markingworkflow"))}


def grade(s: SceleSession, ref: str, student: str, score, comment: str | None = None,
          allow_over: bool = False, workflow_state: str = "") -> dict:
    p = grade_preview(s, ref, student, score, comment, allow_over)
    resp = s.ws("mod_assign_save_grade", assignmentid=p["assignment_id"], userid=p["user_id"],
                grade=float(p["new"]), attemptnumber=-1, addattempt=0,
                workflowstate=workflow_state, applytoall=1, **_feedback(comment))
    if resp:
        raise RequestFailedError(f"grade rejected: {resp}")
    return {"ok": True, "action": "grade", "npm": p["npm"], "name": p["name"],
            "previous": p["current"], "score": p["new"], "comment_saved": bool(comment)}


def read_grade_sheet(path: Path) -> list[dict]:
    """Rows of a grading CSV. Columns: npm (or user/id), score (or grade), optional comment."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        heads = {(h or "").strip().lower(): h for h in reader.fieldnames or []}
        who = next((heads[k] for k in ("npm", "user", "id", "idnumber") if k in heads), None)
        sc = next((heads[k] for k in ("score", "grade", "nilai") if k in heads), None)
        cm = heads.get("comment") or heads.get("feedback")
        if not who or not sc:
            raise RequestFailedError("CSV needs a student column (npm) and a score column")
        return [{"who": (r.get(who) or "").strip(), "score": (r.get(sc) or "").strip(),
                 "comment": (r.get(cm) or "").strip() if cm else ""}
                for r in reader if (r.get(who) or "").strip()]


def plan_grade_import(s: SceleSession, ref: str, path: Path, allow_over: bool = False) -> dict:
    """Validate a grading CSV against SCELE and list what would change. Writes nothing."""
    a = resolve_assignment(s, ref)
    maximum = _max_points(a)
    users = enrolled_users(s, a["course"])
    current = _latest_grades(s, int(a["id"]))
    changes, unchanged, blank, problems = [], 0, 0, []
    for n, row in enumerate(read_grade_sheet(path), start=2):
        if not row["score"]:
            blank += 1
            continue
        try:
            user = resolve_user(users, row["who"])
            new = _parse_score(row["score"], maximum, allow_over)
        except RequestFailedError as e:
            problems.append({"line": n, "student": row["who"], "problem": str(e)})
            continue
        cur = _score(current.get(int(user["id"])))
        if cur and float(cur) == new and not row["comment"]:
            unchanged += 1
            continue
        changes.append({"npm": _npm(user), "name": clean_html(user.get("fullname")),
                        "user_id": int(user["id"]), "current": cur, "new": f"{new:g}",
                        "comment": row["comment"]})
    return {"assignment": clean_html(a.get("name")), "assignment_id": int(a["id"]),
            "max": f"{maximum:g}", "changes": changes, "unchanged": unchanged,
            "blank": blank, "problems": problems}


def grade_import(s: SceleSession, plan: dict) -> dict:
    if plan["problems"]:
        raise RequestFailedError(f"{len(plan['problems'])} CSV row(s) have problems; nothing was saved")
    warnings: list = []
    for i in range(0, len(plan["changes"]), _CHUNK):
        batch = [{"userid": c["user_id"], "grade": float(c["new"]), "attemptnumber": -1,
                  "addattempt": 0, "workflowstate": "", **_feedback(c["comment"])}
                 for c in plan["changes"][i:i + _CHUNK]]
        resp = s.ws("mod_assign_save_grades", assignmentid=plan["assignment_id"],
                    applytoall=1, grades=batch)
        warnings += resp or []
    return {"ok": True, "action": "grade-import", "saved": len(plan["changes"]) - len(warnings),
            "unchanged": plan["unchanged"], "warnings": warnings}


# ---------------------------------------------------------------- extensions, locks

def _targets(s: SceleSession, a: dict, students: list[str]) -> list[dict]:
    users = enrolled_users(s, a["course"])
    out, seen = [], set()
    for ref in students:
        u = resolve_user(users, ref)
        if u["id"] not in seen:
            seen.add(u["id"])
            out.append(u)
    return out


def extend_preview(s: SceleSession, ref: str, students: list[str], until: str | None,
                   clear: bool) -> dict:
    a = resolve_assignment(s, ref)
    when = 0
    if not clear:
        when = parse_wib(until)
        if not when:
            raise RequestFailedError("--until must look like 'YYYY-MM-DD HH:MM' (WIB)")
        if a.get("duedate") and when <= a["duedate"]:
            raise RequestFailedError(f"extension must be later than the due date ({wib(a['duedate'])})")
    targets = _targets(s, a, students)
    return {"assignment": clean_html(a.get("name")), "assignment_id": int(a["id"]),
            "due": wib(a.get("duedate")), "new_due": wib(when) if when else "(cleared)",
            "epoch": when, "students": [{"npm": _npm(u), "name": clean_html(u.get("fullname")),
                                         "user_id": int(u["id"])} for u in targets]}


def extend(s: SceleSession, plan: dict) -> dict:
    ids = [u["user_id"] for u in plan["students"]]
    resp = s.ws("mod_assign_save_user_extensions", assignmentid=plan["assignment_id"],
                userids=ids, dates=[plan["epoch"]] * len(ids))
    return {"ok": True, "action": "extend", "students": len(ids), "new_due": plan["new_due"],
            "warnings": resp or []}


_STATE_FN = {"lock": "mod_assign_lock_submissions", "unlock": "mod_assign_unlock_submissions",
             "revert": "mod_assign_revert_submissions_to_draft"}


def state_preview(s: SceleSession, ref: str, students: list[str]) -> dict:
    a = resolve_assignment(s, ref)
    targets = _targets(s, a, students)
    return {"assignment": clean_html(a.get("name")), "assignment_id": int(a["id"]),
            "students": [{"npm": _npm(u), "name": clean_html(u.get("fullname")),
                          "user_id": int(u["id"])} for u in targets]}


def set_submission_state(s: SceleSession, plan: dict, action: str) -> dict:
    ids = [u["user_id"] for u in plan["students"]]
    resp = s.ws(_STATE_FN[action], assignmentid=plan["assignment_id"], userids=ids)
    return {"ok": True, "action": f"submission-state {action}", "students": len(ids),
            "warnings": resp or []}


# ---------------------------------------------------------------- messages

class _Safe(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def render_message(template: str, **fields) -> str:
    """Fill {name}, {assignment}, {due}; unknown placeholders are left as written."""
    return template.format_map(_Safe(fields))


def message_preview(s: SceleSession, course_id, students: list[str], text: str) -> dict:
    users = enrolled_users(s, course_id)
    targets, seen = [], set()
    for ref in students:
        u = resolve_user(users, ref)
        if u["id"] not in seen:
            seen.add(u["id"])
            targets.append(u)
    return {"course_id": str(course_id), "text": text,
            "recipients": [{"npm": _npm(u), "name": clean_html(u.get("fullname")),
                            "user_id": int(u["id"]),
                            "text": render_message(text, name=clean_html(u.get("fullname")))}
                           for u in targets]}


def remind_preview(s: SceleSession, ref: str, text: str, include_drafts: bool = True) -> dict:
    data = submission_rows(s, ref, only="missing")
    rows = [r for r in data["rows"] if include_drafts or r["status"] != "draft"]
    return {"assignment": data["assignment"], "assignment_id": int(data["id"]),
            "course_id": data["course_id"], "due": data["due"], "text": text,
            "recipients": [{"npm": r["npm"], "name": r["name"], "user_id": int(r["user_id"]),
                            "status": r["status"],
                            "text": render_message(text, name=r["name"],
                                                   assignment=data["assignment"], due=data["due"])}
                           for r in rows]}


def send_messages(s: SceleSession, plan: dict) -> dict:
    msgs = [{"touserid": r["user_id"], "text": r["text"]} for r in plan["recipients"]]
    sent, failed = 0, []
    for i in range(0, len(msgs), _CHUNK):
        resp = s.ws("core_message_send_instant_messages", messages=msgs[i:i + _CHUNK]) or []
        for m in resp:
            if m.get("msgid", -1) == -1 or m.get("errormessage"):
                failed.append({"user_id": m.get("touserid") or m.get("useridto"),
                               "error": m.get("errormessage") or "failed"})
            else:
                sent += 1
    return {"ok": not failed, "action": "message", "sent": sent, "failed": failed}


# ---------------------------------------------------------------- student grades

def student_grades(s: SceleSession, course_id, student: str) -> list[Grade]:
    user = resolve_user(enrolled_users(s, course_id), student)
    return api.grades(s, str(course_id), userid=int(user["id"]))


# ---------------------------------------------------------------- forum moderation

def moderate(s: SceleSession, discussion_id: str, pin: bool | None = None,
             lock: bool | None = None) -> dict:
    """Pin/unpin and lock/unlock a forum discussion. Idempotent: it only acts on a change."""
    did = int(discussion_id)
    posts = s.ws("mod_forum_get_discussion_posts", discussionid=did) or {}
    forumid = posts.get("forumid")
    if not forumid:
        raise RequestFailedError(f"discussion {discussion_id} not found")
    listing = s.ws("mod_forum_get_forum_discussions", forumid=int(forumid)) or {}
    cur = next((d for d in listing.get("discussions") or [] if d.get("discussion") == did), {})
    done = {}
    if pin is not None:
        if bool(cur.get("pinned")) != pin:
            s.ws("mod_forum_set_pin_state", discussionid=did, targetstate=1 if pin else 0)
        done["pinned"] = pin
    if lock is not None:
        if bool(cur.get("locked")) != lock:
            # Moodle's `targetstate` is the CURRENT lock state: non-zero unlocks, 0 locks.
            out = s.ws("mod_forum_set_lock_state", forumid=int(forumid), discussionid=did,
                       targetstate=0 if lock else 1) or {}
            if "locked" in out and bool(out["locked"]) != lock:
                raise RequestFailedError("SCELE did not apply the lock change")
        done["locked"] = lock
    return {"ok": True, "action": "moderate", "discussion": did, "forum": int(forumid), **done}


def delete_post(s: SceleSession, post_id: str) -> dict:
    resp = s.ws("mod_forum_delete_post", postid=int(post_id)) or {}
    if not resp.get("status"):
        raise RequestFailedError(f"post {post_id} was not deleted: {resp.get('warnings') or ''}")
    return {"ok": True, "action": "delete-post", "post": int(post_id)}

