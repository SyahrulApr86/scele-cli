---
icon: lucide/trash
---

# `scele delete-post`

Staff: delete a forum post (a discussion's first post deletes the whole discussion).

Deletes a forum post for everyone. This cannot be undone.

## Usage

``` bash
scele delete-post <post-id> [--yes]
```

## Arguments

| Argument | Required |
| --- | --- |
| `post-id` | yes |

## Options

| Flag | Type | Description |
| --- | --- | --- |
| `--yes` | flag | Confirm the deletion without asking. |

## Example

``` bash
scele delete-post 553756 --yes
```

## Output

Returns:

``` text
ActionResult & {post: integer}
```

## Notes

- Deleting the first post of a discussion removes the discussion.
- Without `--yes` the command asks first. SCELE may refuse deletion depending on your capability and whether the post has replies.

!!! warning "Teaching staff only"

    This command needs a teacher or assistant role in the course. SCELE decides what an
    account may do, so a student account gets an error from SCELE, not from the CLI.

## See also

[`moderate`](moderate.md) · [`thread`](../forums/thread.md)
