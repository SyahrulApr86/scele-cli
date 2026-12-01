---
icon: lucide/users
---

# `scele submissions`

Staff: list every participant's submission status, lateness and grade (id or cmid).

Lists every active participant of an assignment with their submission status (`submitted`, `draft`, `not submitted`), submission time, how late it was, whether it has a grade, any extension and whether it is locked. Students are identified by NPM, which SCELE stores as the user's `idnumber`.

Lateness is measured against the due date, or against the student's extension when there is one. `--csv` writes a grading sheet you can fill in and feed to [`grade-import`](grade-import.md).

## Usage

``` bash
scele submissions <ref> [--only <only>] [--csv <csv_path>]
```

## Arguments

| Argument | Required |
| --- | --- |
| `ref` | yes |

## Options

| Flag | Type | Description |
| --- | --- | --- |
| `--only` | value | Keep only participants in this state. |
| `--csv` | value | Write a grading sheet (npm, name, status, ..., score, comment) for `grade-import`. |

## Example

``` bash
scele submissions 226007 --only missing   # or --csv sheet.csv
```

## Output

Returns:

``` text
{npm, name, status, submitted, late, files: integer, score, extension, locked: bool}[]; with --csv PATH: ActionResult & {path, rows}
```

## Notes

- Needs a teacher or assistant role in the course; a student account is refused by SCELE.
- Suspended enrolments are left out. Team submissions and group grading are not specially handled.
- `--only` keeps one state: `submitted`, `draft`, `missing` (anything not submitted), `late`, `ungraded` (submitted but no grade yet) or `graded`.
- `--csv` writes UTF-8 with a byte-order mark so Excel opens it correctly. Columns: `npm, name, status, submitted, late, score, comment`; `score` holds the current grade and `comment` starts empty.
- SCELE returns no grade rows until something is graded, so `score` is blank rather than an error.
- The output lists students by name and NPM. Treat it as private; an MCP client that calls this tool sends that data to its model provider.

!!! warning "Teaching staff only"

    This command needs a teacher or assistant role in the course. SCELE decides what an
    account may do, so a student account gets an error from SCELE, not from the CLI.

## See also

[`fetch-submissions`](fetch-submissions.md) · [`grade-import`](grade-import.md) · [`remind`](remind.md)
