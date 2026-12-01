# SCELE web-service map

`scele` talks to SCELE through the Moodle mobile web-service API. Every request is a
`POST https://scele.cs.ui.ac.id/webservice/rest/server.php` with `wstoken`,
`wsfunction`, `moodlewsrestformat=json`, and the function's parameters (nested values
flattened to `key[0][sub]` by `session._flatten`).

The token is minted once: `POST /login/token.php` with `username`, `password`,
`service=moodle_mobile_app` → `{ "token": "..." }`, verified with
`core_webservice_get_site_info`.

## Command → web-service function

| Command | Web-service function(s) |
|---|---|
| `login` | `POST /login/token.php`, then `core_webservice_get_site_info` |
| `whoami` | `core_webservice_get_site_info` |
| `courses` | `core_enrol_get_users_courses` |
| `course-detail` | `core_course_get_courses_by_field` + `core_enrol_get_enrolled_users` |
| `course` | `core_course_get_contents` |
| `people` | `core_enrol_get_enrolled_users` |
| `grades` | `gradereport_user_get_grade_items` |
| `course-updates` | `core_course_get_updates_since` |
| `grade-summary` | `gradereport_user_get_grade_items` (weights from `weightformatted`, computed locally) |
| `quizzes` | `mod_quiz_get_quizzes_by_courses` + per quiz `mod_quiz_get_user_attempts` and `mod_quiz_get_user_best_grade` |
| `search` | `core_course_get_contents` + `mod_assign_get_assignments` (+ `mod_forum_get_forums_by_courses` / `mod_forum_get_forum_discussions` with `--forums`); matched client-side |
| `since` | `core_course_get_updates_since` per course (+ `core_course_get_contents` for names) and `message_popup_get_popup_notifications` |
| `today` | `core_calendar_get_action_events_by_timesort`, `mod_assign_get_submission_status` per assignment deadline, `message_popup_get_popup_notifications` |
| `deadlines` | `core_calendar_get_action_events_by_timesort` |
| `calendar` | `core_calendar_get_calendar_monthly_view` (one call per month in the window, flattened) |
| `notifications` | `message_popup_get_popup_notifications` |
| `categories` | `core_course_get_categories` |
| `category` | `core_course_get_courses_by_field` (field `category`) |
| `forums` | `mod_forum_get_forums_by_courses` |
| `forum` | `mod_forum_get_forum_discussions` → `..._paginated`; a cmid is resolved to the forum instance id via `core_course_get_course_module` |
| `thread` | `mod_forum_get_discussion_posts` |
| `assignments` / `assignment-detail` | `mod_assign_get_assignments` |
| `assignment` | `core_course_get_course_module` + `mod_assign_get_submission_status` |
| `calendar --ical` | same as `calendar`; rendered to iCalendar locally |
| `submit --dry-run` | `mod_assign_get_assignments` + `core_course_get_course_module` + `mod_assign_get_submission_status` (read-only) |
| `submit --text` | `mod_assign_save_submission` (+ `mod_assign_submit_for_grading`) |
| `submit --file` | `core_files_get_unused_draft_itemid` + `POST /webservice/upload.php` + `mod_assign_save_submission` (+ `mod_assign_submit_for_grading`) |
| `submissions` | `core_course_get_course_module` (or `..._by_instance`) + `mod_assign_get_assignments` + `mod_assign_list_participants` + `mod_assign_get_submissions` + `mod_assign_get_grades` + `mod_assign_get_user_flags` |
| `fetch-submissions` | same reads as `submissions`, then `GET /webservice/pluginfile.php/<path>?token=...` per file |
| `grade` | `core_enrol_get_enrolled_users` (student lookup), `mod_assign_get_grades`, `mod_assign_save_grade` (`plugindata[assignfeedbackcomments_editor]` for the comment) |
| `grade-import` | same lookups, then `mod_assign_save_grades` in batches of 50 |
| `extend` | `core_enrol_get_enrolled_users` + `mod_assign_save_user_extensions` |
| `submission-state` | `mod_assign_lock_submissions` / `mod_assign_unlock_submissions` / `mod_assign_revert_submissions_to_draft` |
| `message` | `core_enrol_get_enrolled_users` + `core_message_send_instant_messages` |
| `remind` | the reads of `submissions`, then `core_message_send_instant_messages` |
| `student-grades` | `core_enrol_get_enrolled_users` + `gradereport_user_get_grade_items` (with the student's `userid`) |
| `moderate` | `mod_forum_get_discussion_posts` (for `forumid`) + `mod_forum_get_forum_discussions` + `mod_forum_set_pin_state` / `mod_forum_set_lock_state` |
| `delete-post` | `mod_forum_delete_post` |
| `resources` | `core_course_get_contents` (modules `resource` / `folder` / `url`) |
| `announcements` | `mod_forum_get_forums_by_courses` (course 1, type `news`) + `mod_forum_get_forum_discussions` |
| `enrol` | `enrol_self_enrol_user` |
| `subscribe` | `mod_forum_set_subscription_state` |
| `post` | `mod_forum_add_discussion` |
| `reply` | `mod_forum_add_discussion_post` |
| `sync` | `core_enrol_get_users_courses` + `core_course_get_contents` per course, then the `download` path for each new/changed file |
| `profiles`, `alias`, `doctor`, `completion`, `mcp` | local only (`doctor` also calls `core_webservice_get_site_info`; `mcp` dispatches to the other commands) |
| `download` | file URLs from the calls above → `GET /webservice/pluginfile.php/<path>?token=…&forcedownload=1` |

## ID conventions

- **course id** — from `courses` / a `course/view.php?id=<course>` URL.
- **cmid** (activity/module id) — from `course`; used by `assignment`, `download`.
- **forum id** — the activity cmid from `forums <course>` or `course <course>`; `forum`
  also accepts the forum's own instance id.
- **discussion id (d)** — from `forum <id>` → `thread <d>`.
- **post id** — from `thread <d>` → `reply <post>`.
- **assignment ref** — instance id *or* cmid from `assignments <course>`; `assignment` takes the cmid.

## Staff commands

The staff commands use the grader-side web-service functions, which Moodle exposes to the mobile
service for accounts with the matching capability (checked against SCELE's Moodle 3.11.18 via
`core_webservice_get_site_info`). Quirks verified in the Moodle 3.11 source:

- `mod_assign_get_grades` and `mod_assign_get_user_flags` return `assignments: []` plus a
  "No grades found" / "No user flags found" warning when nothing is graded or flagged. That is not an error.
- `mod_assign_list_participants` returns the NPM as `idnumber` and no `username`.
- `mod_forum_set_lock_state` takes the discussion's CURRENT lock state in `targetstate` (`0` locks,
  non-zero unlocks), unlike `mod_forum_set_pin_state` where `1` pins and `0` unpins. `moderate` reads the
  state first and passes the right value.
- `mod_assign_save_grade` ignores `grade` when an advanced grading method (rubric, marking guide) is active.

## Notes

- Timestamps arrive as epoch seconds (UTC) and are rendered `YYYY-MM-DD HH:MM WIB`.
- Message bodies / summaries / feedback arrive as HTML and are flattened to plain text.
- A `news` forum with no posts legitimately returns `[]`.
