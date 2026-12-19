Work through the whole queue in AGENTS.md ("Queue run") in order, without waiting for Juliana. Follow "Starting or resuming" first, then "For each issue".

Use the `issue-worker` subagent (sonnet) for each issue, and opus for #6, #10, #53, #16 and #61. Wait for CI with `gh pr checks <n> --watch --fail-fast > /dev/null 2>&1; echo $?` and read details only if it fails.

Stop only to ask Juliana something or when the MVP 1 queue is done, then send her the summary of what was merged and how to test the app.
