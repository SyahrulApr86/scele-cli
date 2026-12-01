---
icon: lucide/download
---

# `scele fetch-submissions`

Staff: download all students' submissions of an assignment (id or cmid).

Downloads every submitted file (and online-text submission, saved as `onlinetext.html`) into one folder per student, named by NPM. A manifest (`.scele-submissions.json`) records each file's size and modification time, so running it again only fetches new or resubmitted work.

## Usage

``` bash
scele fetch-submissions <ref> --out <out_dir> [--drafts] [--force] [--dry-run]
```

## Arguments

| Argument | Required |
| --- | --- |
| `ref` | yes |

## Options

| Flag | Type | Description |
| --- | --- | --- |
| `-o / --out` | value | Folder to write to; one sub-folder per student, named by NPM. |
| `--drafts` | flag | Also fetch drafts (default: submitted work only). |
| `--force` | flag | Replace files already on disk that this tool did not write. |
| `--dry-run` | flag | List what would be downloaded; write nothing. |

## Example

``` bash
scele fetch-submissions 226007 -o ./submissions --dry-run
```

## Output

Returns:

``` text
ActionResult & {assignment, dest, dry_run: bool, students: integer, new, updated, unchanged, exists, errors: integer, files: {npm, file, size, status}[]}
```

## Notes

- By default only `submitted` work is fetched; `--drafts` adds drafts.
- A file already on disk that the manifest does not know about is never replaced (`status: exists`); pass `--force` to replace it.
- `--dry-run` lists what would be downloaded and writes nothing, not even the folder.
- File names are chosen by the student. They are cleaned so they stay inside the student's folder and are valid on Linux, macOS and Windows (path separators, reserved names such as `CON`, trailing dots, case-only duplicates and very long names are handled).
- Files are written to a temporary `.part` file and moved into place, so an interrupted run leaves no half-written submission.
- A failing file is reported as `error: ...` and the rest still download.
- The folder contains student identities. Keep it out of shared or synced locations unless that is intended.

!!! warning "Teaching staff only"

    This command needs a teacher or assistant role in the course. SCELE decides what an
    account may do, so a student account gets an error from SCELE, not from the CLI.

## See also

[`submissions`](submissions.md) · [`grade-import`](grade-import.md)
