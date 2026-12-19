Work through the whole queue in AGENTS.md ("Queue run"), in order, without waiting for Juliana. AGENTS.md has the full rules; this is the checklist.

Starting or resuming:
1. Run `git status` and `git branch`. An issue branch with uncommitted changes, or with commits not on main, is the issue in progress. Ignore branches whose PR is already merged (`gh pr list --head <branch> --state merged`), because squash merges leave their commits off main. Read the issue's last progress comment (`gh issue view <n> --comments`), check the diff against main, and continue from where it stopped, without starting over.
2. If a PR from the queue is open (`gh pr list --state open`), deal with it first: wait for CI, fix it if it failed, and confirm the merge.
3. If an issue has a `**Pergunta:**` comment with no `**Decisão:**` comment after it, ask Juliana again before going on with that issue.
4. Only then take the next open issue in the queue.

For each issue:
1. Run the "Issue workflow" in a subagent, to keep the main context small. Give it the issue number, any decisions already made, and the instruction to follow "Issue workflow" and "While working on an issue" in AGENTS.md. It returns the PR link and the choices it made. In a "Stop and ask Juliana" case, it posts a `**Pergunta:**` comment on the issue, commits and pushes the work that passes, and returns the question instead of a PR.
2. When a question comes back, ask Juliana. When she answers, post a `**Decisão:**` comment on the issue and resume the same issue in a new subagent.
3. After each PR: `gh pr checks <n> --watch`, then confirm the merge with `gh pr view <n> --json state`. If CI failed, fix it on the same branch; after two failed tries, ask Juliana.
4. Run `git switch main` and `git pull`, then go to the next issue.

While working (in the subagent):
- Commit and push to the issue branch after every step that works (all four checks passing), with conventional commits.
- After every step, update one `**Progresso:**` comment on the issue (what is done, what is left) with `gh issue comment <n> --edit-last --body-file <file>`. Use --edit-last only when your last comment on the issue is the progress comment; after a question or decision comment, post a new one.
- Decisions live on the issue, never only in the conversation.

Stop only to ask Juliana something or when the MVP 1 queue is done. When she answers, continue from where you stopped. At the end of MVP 1, send her a summary of everything that was merged and how to test the app.
