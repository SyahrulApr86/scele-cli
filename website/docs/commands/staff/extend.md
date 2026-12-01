---
icon: lucide/calendar-plus
---

# `scele extend`

Staff: give students a deadline extension on an assignment (id or cmid).

Sets an individual extension date for one or more students. Times are WIB.

## Usage

``` bash
scele extend <ref> <students>... [--until <until>] [--clear] [--dry-run] [--yes]
```

## Arguments

| Argument | Required |
| --- | --- |
| `ref` | yes |
| `students` | yes |

## Options

| Flag | Type | Description |
| --- | --- | --- |
| `--until` | value | New deadline, 'YYYY-MM-DD HH:MM' in WIB. |
| `--clear` | flag | Remove the extension instead of setting one. |
| `--dry-run` | flag | Show who would get what; change nothing. |
| `--yes` | flag | Skip the confirmation prompt. |

## Example

``` bash
scele extend 226007 2406123456 --until '2026-12-20 23:55' --dry-run
```

## Output

Returns:

``` text
ActionResult & {students: integer, new_due, warnings: object[]}; with --dry-run: ActionResult & {dry_run: true, assignment, due, new_due, students: {npm, name}[]}
```

## Notes

- Pass exactly one of `--until 'YYYY-MM-DD HH:MM'` or `--clear` (removes the extension).
- The new date must be later than the assignment's due date; Moodle enforces this too, and the command checks it first.
- Students may be given as NPM, user id or a unique name fragment; the same student listed twice is applied once.
- `--dry-run` lists who would get which date and changes nothing.
- Afterwards `submissions` shows the extension, and lateness is measured against it.

!!! warning "Teaching staff only"

    This command needs a teacher or assistant role in the course. SCELE decides what an
    account may do, so a student account gets an error from SCELE, not from the CLI.

## See also

[`submissions`](submissions.md) · [`submission-state`](submission-state.md)
