# Managing engineering artifacts in Leo

*Product walkthrough: Engineering Artifact Manager*

**How can a teammate find the right file and pick up where I left off?**

---

## 1. Who is it for?

| Who | What they do | How the system helps |
|---|---|---|
| **Engineers** | Create and save | Keep a file with the inputs that explain how they produced it. |
| **Teammates** | Find and reuse | Find an earlier version, check its inputs and continue the work. |
| **Administrators** | Unblock the team | Release a lock when the engineer who holds it is unavailable. |
| **Leo** | Find and reuse via API | Leo reads the saved files and inputs to find and reuse earlier work. |

Engineers across disciplines can use the same workflow for any file type.

---

## 2. Which problems does it solve?

- **Hard to find old work:** search by a remembered input, even if the filename is unknown. Fast search matters for Leo too.
- **Missing context:** each version can carry its prompt, parameters and a comment.
- **Unclear version:** revision labels distinguish a milestone from the latest edit.
- **Conflicting edits:** check-out reserves editing for one person. Others can still read.

---

## 3. What's in v1, and what I left out

### Included in v1

- Upload any file type.
- Preserve each version's file, prompt and parameters.
- One person edits while others can still read and download.
- Edit the artifact name and metadata.
- Use revision labels where relevant.
- Search by name or metadata and filter by user.

### What I left out and why

- **Integrations:** manual uploads let us test the workflow before building integrations.
- **Links between models:** tracking them exceeds the prototype's scope.
- **Real sign-in:** a user switcher simulates identity for the demo. Real sign-in can follow.
- **Previews, comparisons and approvals:** they need separate workflows.
- **Deletion:** stays off to preserve history.

---

## 4. What comes next

1. **File manager integrations:** connect Leo to the tools where engineers already keep files.
2. **Image and file previews:** see a file before downloading it.
3. **Category rules:** let teams define rules per type of artifact.

---

## 5. What assumptions did I make?

1. **File formats:** any file type, and engineers edit in the tools they already use.
2. **Collaboration:** one editor at a time is enough for a team.
3. **Version content:** a version holds both the output file and its inputs (prompt, parameters).
4. **Context:** engineers will enter useful inputs until Leo can capture them.
5. **Identity:** a user switcher is enough for a trusted local demo.

---

## 6. How would I know it helps?

### One-week pilot

- Invite 3 to 5 engineers from different disciplines.
- Compare a real handoff in Leo with their usual workflow.
- Ask what helped and what they skipped after a week.

### What I would measure

- Baseline: time to find the right version today.
- Time to find the correct version, and wrong files downloaded.
- Blocked edits, lost changes and successful handoffs.
- Whether engineers return to reuse work without a reminder.

**Success means finding the right version faster without adding work for the author.**
