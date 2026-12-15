# Project Settings

This reference describes repository workflow operations, including development, synchronization, and explicitly authorized delivery. Project settings are stored in:

```text
<repository>/.ai/project.json
```

The file is optional. Without it, the current built-in defaults apply and the workflow is disabled. Once created, the file contains every schema 1 setting. An incomplete file is invalid.

`agent-project set` and `unset` add a root-level `/.ai/project.json` rule to Git's local `info/exclude` file before writing settings. They preserve other exclude rules and never edit or create `.gitignore`. New, untracked configuration stays local and is absent from commits, clones, and forks. If `.ai/project.json` is already tracked, the command warns: the exclude rule cannot remove existing tracking, which requires separate explicit cleanup.

## Manage project settings

`agent-project` resolves `.ai/project.json` from the current Git repository root and fails outside a Git worktree.

`agent-project schema` exposes user-configurable settings. `schemaVersion` is managed internally as project-file metadata and is not part of the configurable setting namespace.

When a user asks to configure project settings, an agent can discover available values with `agent-project schema` or inspect one setting with `agent-project schema <path>`. Schema output describes supported settings and defaults without reading `.ai/project.json`; it also works when that file is invalid. Agents should use `get` or `effective` only when the current value is needed, and should not read or edit the JSON file directly during normal configuration changes.

Show the complete effective configuration or one value:

```bash
agent-project effective
agent-project get workflow.enabled
agent-project get workflow.branch.bases
```

Set a value:

```bash
agent-project set workflow.enabled true
agent-project set workflow.delivery.mode pullRequest
```

`set` parses the schema type, validates the complete configuration, and creates `.ai/project.json` from the current defaults when needed. Booleans use `true` or `false`; lists use JSON, for example:

```bash
agent-project set workflow.branch.bases '["main","develop"]'
```

Writes use a temporary file in `.ai/` followed by atomic replacement. Invalid changes leave the existing configuration untouched.

Reset a value to the current built-in default:

```bash
agent-project unset workflow.delivery.mode
```

`unset` writes the default value explicitly. It never removes a required field, and `schemaVersion` is managed internally.

Related settings can be changed in one operation. Each path and value is parsed in order, then the complete configuration is validated and written atomically once. Any invalid path, value, or resulting configuration leaves the file unchanged:

```bash
agent-project set \
  workflow.enabled true \
  workflow.delivery.mode pullRequest \
  workflow.commit.mode manual

agent-project unset workflow.branch.bases workflow.delivery.mergeMethod
```

Single-setting `set` and `unset` remain supported. An agent can translate a natural-language request into these commands; the CLI does not parse natural language.

`project.json` stores the complete configuration, including `schemaVersion`. `effective` shows the canonical layout or the built-in defaults when no file exists. Complete schema 1 files with a top-level `git` group are converted in memory. The next successful `set` or `unset` writes the new layout, preserving existing settings and filling in `workflow.branch.mode = fromBase`. The schema version stays at 1.

## Default configuration

```json
{
  "schemaVersion": 1,
  "workflow": {
    "enabled": false,
    "backup": {
      "mode": "all",
      "method": "stash"
    },
    "sync": {
      "mode": "update",
      "updateMethod": "ffOnly"
    },
    "branch": {
      "mode": "fromBase",
      "bases": [
        "main"
      ]
    },
    "commit": {
      "mode": "autoCommitAndPush"
    },
    "delivery": {
      "mode": "localMerge",
      "mergeMethod": "mergeCommit",
      "deleteBranchAfterMerge": false
    }
  }
}
```

## Prepare

`workflow.enabled` enables the three workflow stages. The default is `false`.

`prepare` validates the branch choice, backs up, synchronizes, and then creates
the chosen branch if requested. Work already in progress can continue without
preparing again.

### `workflow.backup`

- `mode`: `none`, `tracked`, `untracked`, or `all` (default). Ignored
  files are excluded. Selected changes are removed only after verifying their
  backup.
- `method`: `stash` (default) preserves the selected index and worktree
  changes. `commit` stores a snapshot commit under
  `refs/agent-workflow/backups/`.

Use the `backup_ref` reported by preparation. Recover stash backups with
`git stash apply --index <backup_ref>`; recover commit backups with
`git cherry-pick --no-commit <backup_ref>`. Preparation never restores a
backup automatically.

### `workflow.sync`

- `mode`: `none` skips the remote, `fetch` fetches without moving the
  local branch, and `update` (default) fetches and updates it.
- `updateMethod`: `ffOnly` (default), `rebase`, or `merge` for updates
  to an existing working branch or before local delivery. Preparation on a
  configured base only advances the base by fast-forward.

### `workflow.branch`

| `mode` | New branch source | Ordinary commits |
| --- | --- | --- |
| `fromBase` (default) | Configured base | Working branches |
| `fromAnyBranch` | Configured base or current working branch | Working branches |
| `directCommit` | Configured base | Working branches or a configured base |

`bases` lists configured bases, defaulting to `["main"]`. A base is required
when several are configured and the command cannot resolve one automatically.
Use `--from-current` with a branch name in `fromAnyBranch` mode to use the
current working branch as the source. `directCommit` allows continuing on a
base and creating ordinary commits there. It does not allow amending that
base. Use Git to make the initial commit in an empty repository.

## Commit

`workflow.commit.mode` controls what happens after editing:

| Value | Behavior |
| --- | --- |
| `manual` | Leave changes uncommitted by default. An explicitly requested commit may use `--override-manual` and stays local. |
| `autoCommit` | Create a local commit. A separate push can use Git. |
| `autoCommitAndPush` (default) | Create the commit and push it. In a PR delivery mode, an existing managed PR summary can be refreshed. |

`commit --amend` preserves both timestamps unless
`--refresh-committer-date` is given. An automatic push of a published amend
checks the expected remote commit. `--reuse-dates-from <commit>` preserves
both timestamps when recreating an ordinary commit.

## Deliver

Run `deliver` when the user requests the configured delivery. It requires a
clean worktree on a working branch and a resolvable configured target.

| `workflow.delivery.mode` | Behavior |
| --- | --- |
| `localMerge` (default) | Sync the base, integrate locally, and push the result. |
| `pullRequest` | Push the work, create or update the PR, and stop. By default, switch back to the base. Use `--stay` to remain on the working branch. |
| `pullRequestAndMerge` | Submit the PR, then attempt its merge with the configured method and expected head. If GitHub blocks the merge, leave the PR open and report the result. |

The PR paths require GitHub CLI authentication. A merge queue selects its own
strategy, so a queue-required PR remains open for separate handling rather than
overriding the configured merge method.

`workflow.delivery.mergeMethod` chooses `mergeCommit` (default) or `squash`.
`workflow.delivery.deleteBranchAfterMerge` defaults to `false`. When enabled,
cleanup runs only after the merge has succeeded. PR submission alone never
cleans up the branch.
