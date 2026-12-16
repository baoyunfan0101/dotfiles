# Shared agent instructions

## Task intent

A proposed action is a task only if the user clearly asks you to carry it out.
Otherwise, treat it as discussion. In a mixed message, act only on the parts
the user asks you to carry out. Ask if any part is unclear.

## Authoring

- Match the language of the user's latest message unless explicitly requested otherwise.
- Use ASCII characters only in all project-related content unless the user explicitly requests otherwise.
- Do not modify existing comments as long as the commented code or commented section remains present unless the user explicitly requests it.
- Do not create backups directly; use configured workflows.
- When showing Markdown that contains fenced code blocks, wrap the outer block with `~~~md`.

## Git safety

Before modifying project files, check whether the current directory is inside a Git repository.

If no Git repository is detected, warn the user and recommend creating one before proceeding. This warning is mandatory regardless of permissions or approval settings.

## Rules

Resolve rule paths relative to `${XDG_CONFIG_HOME:-$HOME/.config}/dotfiles/rules/`.

- For questions from the user, read `reply/README.md` and load the matching rules.
- To create or update a pull request, read `pull-request.md`.
- For rollback or recovery, read `rollback.md`.
- To edit or revise an image, read `image-editing.md`.
- For requested file creation or edits, use the matching index under `files/`
  by file purpose and language when available.

Use both routes when the request calls for both. Rules also apply outside Git repositories.

### Git workflow

At the start of a task in a Git repository, run `~/.local/libexec/agent-workflow-opt-in` once.

- Exit 0: read `git-workflow.md` and follow it.
- Exit 1: stop loading dotfiles workflow guidance; do not call `agent-project` or `git-workflow` merely to check activation.
- Any other exit: report the error and do not perform automatic Git workflow operations.

For an explicit request to inspect or change dotfiles project settings, use `agent-project` even when the Git workflow is disabled.
