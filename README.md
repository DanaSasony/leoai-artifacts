# Engineering Artifact Manager

Engineers in any discipline can use this workspace to manage artifacts created in Leo. Save any file type, trace changes across versions and share work with teammates. [SPEC.md](SPEC.md) lists the scope, API and business rules.

## Start the dashboard from a clean clone

Use Python 3.11 or newer with SQLite JSON support. Run these commands from the repository root on macOS or Linux. On Windows use `py -3.11 -m venv .venv` inside `backend` and activate with `.venv\Scripts\Activate.ps1` in PowerShell.

```sh
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

FastAPI serves the dashboard and API together. No separate frontend build is needed. Keep the terminal open while using the dashboard. Press Ctrl+C to stop the server.

On first startup the app creates `backend/items.db`, seeds three users and creates `backend/uploads/`. A new library starts empty. Keep the database and files together when backing up. Both are excluded from Git.

## Quick guide

With the server running, open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) in your browser. Use **Acting as** to switch users.

- **Upload a file.** Click **New artifact**, enter a name, choose a category and select a file. Optionally add metadata, a prompt, parameters or a comment. Click **Create artifact** to save version 1.
- **Find a file.** Search by name, filename or metadata, or use **Filters**. Select an artifact to view its versions and download any of them.
- **Save changes.** Click **Check out**, download the file and edit it locally. Click **Check in** to upload a new version. Earlier versions stay available.
- **Mark a milestone.** If you enabled revision labels when creating the artifact, click **Release revision** beside a version to assign the next letter (A, B, C…).

## API and tests

Open the [interactive API documentation](http://127.0.0.1:8000/docs) to try the endpoints. All item requests use the `X-User-Id` header. Alice is 1, Bob is 2 and Morgan is 3. This simulates identity for a trusted local demo. Anyone can select the admin, so keep the server on localhost.

```sh
curl -H 'X-User-Id: 1' 'http://127.0.0.1:8000/items?q=500&meta.Size=Medium'
```

Run the suite from `backend/` in the activated virtual environment.

```sh
pytest
```

Tests create temporary databases and storage directories. HTTP tests bind ephemeral localhost ports, including for simultaneous check-outs and check-ins.

## Implementation notes

- Routes parse HTTP input and services enforce ownership. A conditional SQLite update acquires a lock. Check-in verifies ownership, assigns a version number, updates the lock and records activity in one write transaction.
- Uploads stream to temporary files while computing SHA-256. The service reserves a generated name, moves the file and removes it on a failed transaction. A process crash between the move and commit can leave an orphan file.
- Search uses SQLite LIKE over all versions. It is intended for a small library. Case folding follows SQLite defaults. Category suggestions are predefined, and **Custom** accepts a free-text category.
