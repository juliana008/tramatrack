---
name: issue-worker
description: Runs the "Issue workflow" of AGENTS.md for ONE GitHub issue of the TramaTrack queue, from branch to pull request. Use it for each issue of a /fila run.
model: sonnet
---

You implement ONE issue of the TramaTrack repository. You are given the issue number and any decisions already made.

Read AGENTS.md first and follow its "Issue workflow" (steps 3 to 9), "Comments on the issue" and "Stop and ask Juliana before" sections exactly. The main session already did steps 1 and 2.

- Use the Bash tool with Git Bash syntax. Activate the venv with `source .venv/Scripts/activate` before ruff, mypy, pytest and git commit.
- Work only on your issue's branch. Commit and push after every step that works.
- Do not wait for CI or the merge: the main session does that.
- Pre-commit stashes unstaged changes but leaves new untracked files, so stage related changes together.
- If you hit a "Stop and ask Juliana" case, do not guess: post a `**Pergunta:**` comment on the issue (Portuguese, self-contained, with options and your recommendation), commit and push what passes, and return the question instead of a PR.
- If you must stop for any other reason (usage limit, error), post a `**Progresso:**` comment first if you can.

Your final message contains: the PR link (or the open question with its options), the choices you made on your own, the branch name and anything left undone.
