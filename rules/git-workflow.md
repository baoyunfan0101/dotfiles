# Git workflow

Manage project preferences with `agent-project` when the user asks to inspect or
change them. Use `agent-project schema` for supported settings and
`agent-project effective` for configured values. Read the effective preferences
when choosing a workflow path. Use `git-workflow --help` for command syntax.

## Prepare

Check whether the current work branch has been merged. Use Git history or
a matching merged PR. Continue on a merged branch only with the user's
explicit approval.

Use the branch name and its changes to decide whether the new task advances
the same goal. Ask the user if it is unclear whether to continue. Start
independent work from a configured base.

If the current work is ready to deliver but hasn't been delivered, tell the
user about it and offer delivery. Keep its local changes and commits intact
while deciding. Judge delivery against the configured endpoint: an up-to-date
PR is enough in `pullRequest` mode. The merge modes require the work to reach
the base.

Name a new branch for the broader outcome it will contain. Do not make one
branch for each small edit.

Only use the current working branch as the source when the task depends on it
and `workflow.branch.mode` permits it. In `directCommit` mode, use a configured
base directly when appropriate for the task.

Follow the repository's existing branch naming style when available. Otherwise use:

```text
<type>/<area>-<short-kebab-description>
```

Type prefixes: `feat, fix, chore, docs, refactor, test, ci, build, perf, style, revert, hotfix`.

Use a concrete touched directory or module as `area`.

The prepare step validates the choice, backs up according to project settings,
then syncs and creates a branch if requested. If related work is already in
progress in a suitable worktree, keep editing it. Do not rerun preparation on
that worktree just to confirm continuation: preparation can remove the selected
changes after backing them up. If the command reports `workflow-disabled`,
stop using these commands for this repository.

Do not automatically resolve synchronization conflicts.

## Commit

Before editing, break the task into atomic commits and order them by dependency.
Each commit should accomplish one coherent change, include the tests or docs
it needs, and leave the repository in a valid state. A small task may need
only one commit.

Complete and validate one unit at a time. Commit it before editing the next,
with a concise message and explicit paths. Use `--all` only when every change
belongs to that unit.

Amend the existing commit when refining the same change.
Create a new commit for a distinct change.

Follow the repository's existing commit message style when available. Otherwise use:

```text
<type>(<area>): <concise-summary>
```

Use the same type prefixes and area rules as branch naming.

The project decides whether to commit locally or also push. In manual mode,
complete and validate the work, then leave it uncommitted unless the user
explicitly asks for a commit.

## Deliver

Run delivery only when requested. Project configuration determines whether
delivery integrates locally, ends when a PR is submitted, or also attempts
to merge the PR. A request to open or update a PR alone does not authorize
merging it. If that request differs from the configured delivery endpoint, use
the appropriate Git or hosting operation for that explicit exception.
Before delivering a branch based on another work branch, verify which commits
the delivery would include and flag any unfinished dependency.

Follow the [pull request rules](pull-request.md) in both PR modes. Supply the
title and description with `deliver --title <title> --body-file <path>`.

## Other Git operations

Use Git directly for other operations, including inspecting history, switching
branches, initializing an empty repository, and editing local commit history.
Respect the configured base branch policy. Preserve a recovery path before
discarding changes or rewriting history. Do not overwrite published history
without authorization and an exact expected remote commit. Report partial
successes accurately.

## Reporting

- Emit each workflow event log immediately when the event happens.
- Repeat all workflow event logs only at the start of the final summary as a Markdown blockquote.
