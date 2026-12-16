# Git workflow

## Quick Start

Enable the workflow in a Git repository with
`agent-project set workflow.enabled true`. Use `agent-project effective` to
check project preferences. See [Project Settings](project-settings.md) and
[assistant rules](../rules/git-workflow.md).

| Command | Stage |
| --- | --- |
| `git-workflow prepare` | Validate the chosen source, back up selected changes, synchronize and create a branch when requested. |
| `git-workflow commit` | Record a logical change and apply the configured commit and push policy. |
| `git-workflow deliver` | Complete the configured delivery path after the user requests delivery. |

`prepare --branch-name <name>` starts from a configured base. If several bases
are configured, select one with `--base <branch>`. Use `--from-current` with
`--branch-name` to start from the current working branch in `fromAnyBranch`
mode. `prepare --continue` stays on the current branch, including a base in
`directCommit` mode. Continuing edits already in progress does not require
running preparation again.

For a task with several logical changes, complete, validate, and commit each
change in dependency order. In manual mode, leave the validated changes
uncommitted.

A successful backup reports `backup_ref`. To recover a stash backup, use
`git stash apply --index <backup_ref>`. For a commit backup, use
`git cherry-pick --no-commit <backup_ref>`. Inspect conflicts and keep the
backup until recovery is verified.

In `pullRequest` mode, delivery ends after creating or updating a PR. In
`pullRequestAndMerge` mode, delivery also attempts the merge and updates the
local base only after GitHub confirms it. `localMerge` delivers from the local
repository. Branch cleanup only runs after a confirmed merge.

To supply PR metadata, use `deliver --title <title> --body-file <path>`.
See the [PR format](../rules/pull-request.md). Future pushes preserve
an authored description.

Use Git for initialization, separate pushes, branch management and history
editing. Use `git-workflow --help` for arguments.
