---
icon: lucide/table
---

# `scele grade-import`

Staff: save scores and comments from a CSV (npm, score, comment) in one batch.

Reads a grading sheet, checks every row against SCELE, shows what would change, and saves the changes in batches of 50. Start from `submissions --csv`, fill in `score` (and `comment`), and import it.

## Usage

``` bash
scele grade-import <ref> <csv-path> [--allow-over] [--dry-run] [--yes]
```

## Arguments

| Argument | Required |
| --- | --- |
| `ref` | yes |
| `csv-path` | yes |

## Options

| Flag | Type | Description |
| --- | --- | --- |
| `--allow-over` | flag | Allow scores above the assignment maximum. |
| `--dry-run` | flag | Validate the sheet and list the changes; save nothing. |
| `--yes` | flag | Skip the confirmation prompt. |

## Example

``` bash
scele grade-import 226007 sheet.csv --dry-run
```

## Output

Returns:

``` text
ActionResult & {saved, unchanged: integer, warnings: object[]}; with --dry-run (or when rows have problems, exit 1): ActionResult & {dry_run: true, assignment, max, changes: {npm, name, current, new, comment}[], unchanged, blank: integer, problems: {line, student, problem}[]}
```

## Notes

- Required columns: a student column (`npm`, `user`, `id` or `idnumber`) and a score column (`score`, `grade` or `nilai`). `comment` or `feedback` is optional. Comma-separated, UTF-8 with or without a byte-order mark.
- Rows with an empty score are skipped. Rows whose score already matches the saved grade (and have no comment) are counted as `unchanged` and not re-sent.
- If any row has a problem (unknown student, non-numeric score, score out of range) nothing is saved: the problems are listed with their line numbers and the command exits with code 1.
- `--dry-run` prints the full list of changes without saving.
- Scale and advanced-grading assignments are refused, as for [`grade`](grade.md).

!!! warning "Teaching staff only"

    This command needs a teacher or assistant role in the course. SCELE decides what an
    account may do, so a student account gets an error from SCELE, not from the CLI.

## See also

[`submissions`](submissions.md) · [`grade`](grade.md)
