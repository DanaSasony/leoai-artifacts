# SPEC: Engineering Artifact Manager (v1)

## 1. Goal
Engineers in any discipline can save, version, lock and find artifacts created
inside Leo. The service accepts any file type, including reports, datasets,
calculations, diagrams and simulation results.

## 2. Users
- Engineer: creates, edits and searches artifacts.
- Admin: engineer who can also force-unlock.
- Leo (AI): consumes the same API to find and read artifacts.

## 3. Scope
In: upload, versions, revisions (only for revisionable items), check-out/check-in,
read-only for non-owners, editable metadata, prompt and parameters per version,
search, history, minimal web UI.

Out: external integrations, real authentication, links between
artifacts, file preview, diff/merge, approval workflows, delete.

## 4. Data model
- User: id, name, role (engineer | admin)
- Item: id, name, type (free text), revisionable (bool), metadata (JSON, string
  keys and values), locked_by (nullable), locked_at, created_by, created_at
- Version: id, item_id, number (1, 2, 3...), revision (nullable: A, B, C...),
  filename, size, sha256, storage_path, prompt (optional), parameters (JSON,
  optional), comment, created_by, created_at
- Event: id, item_id, user_id, action, created_at

A version is the output (the file) plus its context (prompt, parameters, comment).

## 5. Rules
1. File content, prompt and parameters of a version never change.
2. Creating an item also creates version 1. The item starts unlocked.
3. Anyone can read and download. Only the lock holder can add a version or edit
   name and metadata.
4. Check-out is atomic: of two concurrent requests, exactly one succeeds.
5. Check-in creates the next version and releases the lock (keep_lock=true keeps it).
6. The holder can cancel a check-out. An admin can force-unlock; this is logged.
7. A revision is a label on an existing version, set by "release". Only for
   revisionable items. Letters advance A, B, C... A version is released at most
   once. The item must be unlocked or locked by the releasing user.
8. (item_id, number) and (item_id, revision) are unique.
9. Server generates storage paths. The user's filename is never used as a path.
10. A failed upload leaves no version record and no partial file.

## 6. API
The current user is sent in the X-User-Id header (assumption: no real auth in v1).

| Method | Path | Purpose |
|---|---|---|
| POST | /items | create item with first file (multipart) |
| GET | /items | search |
| GET | /items/{id} | details, lock state, versions |
| PATCH | /items/{id} | edit name / metadata |
| POST | /items/{id}/checkout | lock |
| DELETE | /items/{id}/lock | cancel or force-unlock |
| POST | /items/{id}/versions | check-in (multipart) |
| GET | /items/{id}/versions/{n}/file | download |
| POST | /items/{id}/versions/{n}/release | assign revision |
| GET | /items/{id}/history | events |

Errors: 400 invalid input or unknown user, 403 not allowed, 404 not found,
409 lock or state conflict (include who holds the lock).

## 7. Search
GET /items?q=&type=&created_by=&locked_by=&meta.<key>=<value>
- q: partial match on name, filename, metadata keys and values, prompt, parameters, comment.
- Filters combine with AND. Newest activity first. Paginated (limit, offset).
- Use plain SQL (LIKE) in v1.

## 8. UI
Plain HTML and JavaScript in FRONTEND/, served by the service in BACKEND/.
One page: user switcher, search box and filters, results list, item view with
versions, and buttons for upload, check-out, check-in, cancel and release.

## 9. Implementation steps
1. Skeleton, schema, seed users.
2. Create item, list, download.
3. Check-out, check-in, cancel, force-unlock, history.
4. Metadata editing and release.
5. Search.
6. UI and README.
