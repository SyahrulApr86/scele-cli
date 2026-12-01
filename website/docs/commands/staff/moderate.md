---
icon: lucide/shield
---

# `scele moderate`

Staff: pin/unpin or lock/unlock a forum discussion.

Pins a discussion to the top of its forum, and/or locks it so nobody can reply.

## Usage

``` bash
scele moderate <discussion-id> [--pin / --unpin] [--lock / --unlock] [--yes]
```

## Arguments

| Argument | Required |
| --- | --- |
| `discussion-id` | yes |

## Options

| Flag | Type | Description |
| --- | --- | --- |
| `--pin / --unpin` | flag | Pin or unpin the discussion. |
| `--lock / --unlock` | flag | Lock (no new replies) or unlock it. |
| `--yes` | flag | Skip the confirmation prompt. |

## Example

``` bash
scele moderate 62493 --pin --lock
```

## Output

Returns:

``` text
ActionResult & {discussion: integer, forum: integer, pinned?: bool, locked?: bool}
```

## Notes

- Pass `--pin` or `--unpin`, and/or `--lock` or `--unlock`.
- It only acts when the state actually changes, so repeating a command is safe. After a lock change the result is checked against what SCELE reports.
- Needs the capability to pin or manage the forum; SCELE refuses it otherwise.

!!! warning "Teaching staff only"

    This command needs a teacher or assistant role in the course. SCELE decides what an
    account may do, so a student account gets an error from SCELE, not from the CLI.

## See also

[`forum`](../forums/forum.md) · [`thread`](../forums/thread.md) · [`delete-post`](delete-post.md)
