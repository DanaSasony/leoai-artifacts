# Engineering Artifact Manager

Engineers in any discipline can use this workspace to manage artifacts created in Leo. Save any file type, trace changes across versions and share work with teammates. [SPEC.md](SPEC.md) lists the scope, API and business rules.

## Run from a clean clone

Use Python 3.11 or newer with SQLite JSON support. Run these commands from the repository root on macOS or Linux. On Windows use `py -3.11 -m venv .venv` inside `backend` and activate with `.venv\Scripts\Activate.ps1` in PowerShell.

```sh
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Open the [dashboard](http://127.0.0.1:8000/) or [interactive API](http://127.0.0.1:8000/docs). FastAPI serves the plain HTML, CSS and JavaScript in `frontend/`. There is no separate frontend build or database setup. Stop the server with Ctrl+C.

On first startup the app creates `backend/items.db`, seeds three users and creates `backend/uploads/`. A new library starts empty. Keep the database and files together when backing up. Both are excluded from Git.

## Try a handoff

Use two small local text files with different contents. To make the search test meaningful, use the same filename in separate folders, such as `first/bracket.txt` and `second/bracket.txt`. Put “Original design” in the first and “Updated design” in the second. The load appears only in the parameters, so a filename search cannot distinguish the two.

1. As **Alice**, choose **New artifact**. Name it **Bracket**, choose **Calculation**, enable revision labels and add metadata **Size** = **Medium**. Attach the first file and enter `{"load_N":500}` in Parameters.
2. Choose **Release revision** on v1 to label it A. **Check out** the artifact. Download v1 to work locally or use the second file as your edited copy.
3. Switch to **Bob**. Check that he can download v1 and see who holds the lock. Switch back to Alice. **Edit details** changes the artifact name or metadata without creating a version.
4. Choose **Check in**, attach the second file and enter `{"load_N":800}`. Leave **Keep checked out** unchecked. Verify that the item is available, v1 is still A and v2 is unreleased. Release v2 to assign B.
5. Search for `500` to find the artifact by its earlier input. Look for **Matched v1**. Its details open automatically. Expand v2 to compare. The newest version shows 800. Download v1 and verify it contains “Original design”. Search returns the artifact once even when multiple versions match. Use **Filters** for exact category, creator, lock holder and metadata matches. Clear filters before the next test.
6. Have Bob check out the item. Switch to **Morgan** and choose **Force unlock**. Verify the action under **Activity**. An owner can also cancel their own check-out without adding a version.

## API and tests

All item requests use the `X-User-Id` header. Alice is 1, Bob is 2 and Morgan is 3. This simulates identity for a trusted local demo. Anyone can select the admin, so keep the server on localhost.

```sh
curl -H 'X-User-Id: 1' 'http://127.0.0.1:8000/items?q=500&meta.Size=Medium'
```

Run the suite from `backend/` in the activated virtual environment.

```sh
pytest
```

Tests create temporary databases and storage directories. HTTP tests bind ephemeral localhost ports, including for simultaneous check-outs and check-ins. The dashboard walkthrough above covers browser interaction.

## Implementation notes

- Routes parse HTTP input and services enforce ownership. A conditional SQLite update acquires a lock. Check-in verifies ownership, assigns a version number, updates the lock and records activity in one write transaction.
- Uploads stream to temporary files while computing SHA-256. The service reserves a generated name, moves the file and removes it on a failed transaction. A process crash between the move and commit can leave an orphan file.
- Search uses SQLite LIKE over all versions. It is intended for a small library. Case folding follows SQLite defaults. Category suggestions are predefined, and **Custom** accepts a free-text category.
