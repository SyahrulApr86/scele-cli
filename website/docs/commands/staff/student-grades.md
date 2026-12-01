---
icon: lucide/graduation-cap
---

# `scele student-grades`

Staff: show another student's grade items in a course (NPM, id or name).

Shows the same grade items as [`grades`](../courses/grades.md), for a student you name instead of yourself.

## Usage

``` bash
scele student-grades <course-id> <student>
```

## Arguments

| Argument | Required |
| --- | --- |
| `course-id` | yes |
| `student` | yes |

## Example

``` bash
scele student-grades 4247 2406123456
```

## Output

Returns:

``` text
Grade[]
```

## Notes

- Needs permission to view other users' grades in the course.
- The student can be given as NPM, user id or a unique name fragment.

!!! warning "Teaching staff only"

    This command needs a teacher or assistant role in the course. SCELE decides what an
    account may do, so a student account gets an error from SCELE, not from the CLI.

## See also

[`grades`](../courses/grades.md) · [`submissions`](submissions.md)
