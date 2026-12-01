---
icon: lucide/lock
---

# `scele submission-state`

Staff: lock, unlock, or revert-to-draft students' submissions (assignment id or cmid).

Changes whether students can edit their submission. `lock` prevents further changes, `unlock` allows them again, and `revert` turns a submitted piece of work back into a draft so the student has to submit it again.

## Usage

``` bash
scele submission-state <action> <ref> <students>... [--dry-run] [--yes]
```

## Arguments

| Argument | Required |
| --- | --- |
| `action` | yes |
| `ref` | yes |
| `students` | yes |

## Options

| Flag | Type | Description |
| --- | --- | --- |
| `--dry-run` | flag | Show who would be affected; change nothing. |
| `--yes` | flag | Skip the confirmation prompt. |

## Example

``` bash
scele submission-state lock 226007 2406123456 --dry-run
```

## Output

Returns:

``` text
ActionResult & {students: integer, warnings: object[]}; with --dry-run: ActionResult & {dry_run: true, assignment, students: {npm, name}[]}
```

## Notes

- `revert` is the one with consequences for the student: their work is no longer counted as submitted until they submit again. The confirmation prompt says so.
- `--dry-run` lists the affected students and changes nothing.
- Students may be given as NPM, user id or a unique name fragment.

!!! warning "Teaching staff only"

    This command needs a teacher or assistant role in the course. SCELE decides what an
    account may do, so a student account gets an error from SCELE, not from the CLI.

## See also

[`extend`](extend.md) · [`submissions`](submissions.md)
