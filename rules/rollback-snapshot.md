# Legacy snapshot recovery

- When asked to roll back to before a commit or Codex turn, prefer the matching snapshot.
  - Match `.codex-safety/<thread-id>/<turn-id>/` to the requested Codex task or turn metadata.
  - Inspect `meta.txt`, `head.txt`, and `status.txt` first.
  - Restore tracked changes from `worktree.patch` and `index.patch`.
  - Restore untracked files from `untracked.tar` when present.

Without Git history, do not perform rollback or any attempt to recover a previous file state based on model inference.
