---
icon: lucide/award
---

# `scele grade`

Staff: give one student's submission a score (assignment id or cmid; student NPM, id or name).

Saves a point grade, and optionally a feedback comment, for one student. The student can be given as NPM, Moodle user id or a unique part of the name; an ambiguous name is refused.

## Usage

``` bash
scele grade <ref> <student> --score <score> [--comment <comment>] [--allow-over] [--workflow-state <workflow_state>] [--dry-run] [--yes]
```

## Arguments

| Argument | Required |
| --- | --- |
| `ref` | yes |
| `student` | yes |

## Options

| Flag | Type | Description |
| --- | --- | --- |
| `--score` | value | Points to give. |
| `--comment` | value | Feedback comment shown to the student. |
| `--allow-over` | flag | Allow a score above the assignment maximum. |
| `--workflow-state` | value | Marking-workflow state (only for assignments that use it). |
| `--dry-run` | flag | Show the change and stop without saving. |
| `--yes` | flag | Skip the confirmation prompt. |

## Example

``` bash
scele grade 226007 2406123456 --score 85 --comment 'Good' --dry-run
```

## Output

Returns:

``` text
ActionResult & {npm, name, previous, score, comment_saved: bool}; with --dry-run: ActionResult & {dry_run: true, assignment, npm, name, current, new, max, comment}
```

## Notes

- Run with `--dry-run` first: it shows the current grade, the new one and the maximum, and saves nothing.
- The score must be between 0 and the assignment's maximum. `--allow-over` lifts the upper limit.
- Assignments graded on a scale, or with no grade, are refused; grade those in the SCELE web interface. When an advanced method (rubric, marking guide) is active Moodle ignores a plain score, so use the web interface there too.
- `--comment` is stored as the feedback comment. It needs the feedback-comments plugin enabled on the assignment.
- `--workflow-state` is only for assignments that use a marking workflow.
- An existing grade is overwritten; the previous value is printed.

!!! warning "Teaching staff only"

    This command needs a teacher or assistant role in the course. SCELE decides what an
    account may do, so a student account gets an error from SCELE, not from the CLI.

## See also

[`grade-import`](grade-import.md) · [`submissions`](submissions.md) · [`student-grades`](student-grades.md)
