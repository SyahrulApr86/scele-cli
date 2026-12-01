---
icon: lucide/message-square
---

# `scele message`

Staff: send a private message to one or more students in a course.

Sends a private message through SCELE messaging to the listed students. `{name}` in the text becomes the student's full name.

## Usage

``` bash
scele message <course-id> <students>... --text <text> [--dry-run] [--yes]
```

## Arguments

| Argument | Required |
| --- | --- |
| `course-id` | yes |
| `students` | yes |

## Options

| Flag | Type | Description |
| --- | --- | --- |
| `--text` | value | Message body; {name} becomes the student's name. |
| `--dry-run` | flag | Show recipients and the rendered text; send nothing. |
| `--yes` | flag | Skip the confirmation prompt. |

## Example

``` bash
scele message 4247 2406123456 --text 'Hi {name}' --dry-run
```

## Output

Returns:

``` text
ActionResult & {sent: integer, failed: {user_id, error}[]}; with --dry-run: ActionResult & {dry_run: true, recipients: {npm, name, text}[]}
```

## Notes

- Always check with `--dry-run` first: it prints each recipient and the exact text they would receive.
- A message cannot be recalled. Without `--yes` the command shows the recipients and the first rendered message, then asks.
- SCELE may refuse a message (for example when the student restricts who can write to them). Those recipients are listed under `failed`, and `ok` is false.
- Students may be given as NPM, user id or a unique name fragment; a name matching several people is refused.

!!! warning "Teaching staff only"

    This command needs a teacher or assistant role in the course. SCELE decides what an
    account may do, so a student account gets an error from SCELE, not from the CLI.

## See also

[`remind`](remind.md)
