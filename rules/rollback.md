# Rollback

- When asked to roll back to a commit, use Git history.
- Recover changes saved by `prepare` using the reported `backup_ref`.
- For an earlier worktree state, use a matching backup or snapshot if one exists. For a legacy snapshot, read [the snapshot recovery rules](rollback-snapshot.md).
- Do not reconstruct previous file states from memory.
