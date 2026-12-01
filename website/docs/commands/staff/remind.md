---
icon: lucide/bell
---

# `scele remind`

Staff: message everyone who has not submitted an assignment yet (id or cmid).

Finds the participants whose work is not submitted and sends each a private message. Placeholders: `{name}`, `{assignment}` and `{due}`.

## Usage

``` bash
scele remind <ref> --text <text> [--no-drafts] [--dry-run] [--yes]
```

## Arguments

| Argument | Required |
| --- | --- |
| `ref` | yes |

## Options

| Flag | Type | Description |
| --- | --- | --- |
| `--text` | value | Message body; {name}, {assignment} and {due} are filled in per student. |
| `--no-drafts` | flag | Skip students who only saved a draft. |
| `--dry-run` | flag | Show recipients and the rendered text; send nothing. |
| `--yes` | flag | Skip the confirmation prompt. |

## Example

``` bash
scele remind 226007 --text 'Hi {name}, {assignment} is due {due}' --dry-run
```

## Output

Returns:

``` text
ActionResult & {sent: integer, failed: {user_id, error}[]}; with --dry-run: ActionResult & {dry_run: true, assignment, due, recipients: {npm, name, status, text}[]}
```

## Notes

- The recipients are everyone with status `not submitted` or `draft`; `--no-drafts` leaves out students who saved a draft.
- Always run `--dry-run` first: it lists the recipients and shows the first rendered message. When everyone has submitted nothing is sent.
- There is no default text; `--text` is required so nothing goes out unintentionally.
- Unknown placeholders are left as written rather than failing.
- Messages go out in batches of 50 and failures are reported per student.

!!! warning "Teaching staff only"

    This command needs a teacher or assistant role in the course. SCELE decides what an
    account may do, so a student account gets an error from SCELE, not from the CLI.

## See also

[`submissions`](submissions.md) · [`message`](message.md)
