import json
import shutil
import unittest

from workflow_helpers import WorkflowTestCase


class WorkflowCommitTests(WorkflowTestCase):
    def test_direct_commit_mode_only_allows_ordinary_commits_on_base(self):
        self.change()
        before = self.git_snapshot()
        result = self.run_cli("commit", "--message", "Direct", "--", "tracked", ok=False)
        self.assertIn("configured base branch", result.stderr)
        self.assertEqual(self.git_snapshot(), before)

        self.git("restore", "tracked")
        self.save_settings(branch={"mode": "directCommit"})
        self.change()
        self.assertIn("pushed=true", self.commit().stdout)
        self.assertEqual(self.git("rev-parse", "main"), self.git("rev-parse", "origin/main"))
        self.assertIn("configured base branch",
                      self.run_cli("commit", "--amend", "--all", ok=False).stderr)

    def test_atomic_paths_and_auto_commit_and_push(self):
        self.prepare()
        self.change()
        self.change("other")
        self.git("add", "other")
        result = self.commit()
        self.assertIn("pushed=true", result.stdout)
        self.assertEqual(self.git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD"), "tracked")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "other")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "origin/feat/test"))

    def test_successive_logical_subtasks_create_separate_commits(self):
        self.prepare()
        self.change()
        self.commit("tracked")
        (self.repo / "other").write_text("second subtask\n")

        second = self.run_cli("commit", "--message", "Second subtask", "--", "other")

        self.assertIn("pushed=true", second.stdout)
        self.assertEqual(self.git("rev-list", "--count", "main..HEAD"), "2")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "origin/feat/test"))

    def test_amend_selected_paths_and_message(self):
        self.prepare()
        self.env.update(GIT_AUTHOR_DATE="2024-01-02T03:04:05+05:30",
                        GIT_COMMITTER_DATE="2024-02-03T04:05:06-07:00")
        (self.repo / "other").write_text("original other\n")
        self.run_cli("commit", "--message", "Original", "--", "other")
        old_head = self.git("rev-parse", "HEAD")
        dates = self.git("show", "-s", "--format=%aI %cI", old_head)
        self.env["GIT_COMMITTER_DATE"] = "2024-03-04T05:06:07+00:00"
        (self.repo / "tracked").write_text("amended tracked\n")
        (self.repo / "other").write_text("unselected other\n")

        result = self.run_cli("commit", "--amend", "--", "tracked")
        self.assertIn("pushed=true", result.stdout)
        self.assertNotEqual(self.git("rev-parse", "HEAD"), old_head)
        self.assertEqual(self.git("show", "-s", "--format=%aI %cI", "HEAD"), dates)
        self.assertEqual(self.git("log", "-1", "--format=%s"), "Original")
        self.assertEqual(self.git("show", "HEAD:tracked"), "amended tracked")
        self.assertEqual(self.git("show", "HEAD:other"), "original other")
        self.assertEqual((self.repo / "other").read_text(), "unselected other\n")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "origin/feat/test"))

    def test_rebuilt_commit_reuses_both_dates_and_amend_can_refresh_committer_date(self):
        self.prepare()
        author_date = "2024-01-02T03:04:05+05:30"
        committer_date = "2024-02-03T04:05:06-07:00"
        self.env.update(GIT_AUTHOR_DATE=author_date, GIT_COMMITTER_DATE=committer_date)
        self.change()
        self.commit()
        original = self.git("rev-parse", "HEAD")
        new_date = "2024-03-04T05:06:07+01:00"
        self.env.update(GIT_AUTHOR_DATE=new_date, GIT_COMMITTER_DATE=new_date)
        self.change("rebuilt")
        before = self.git_snapshot()
        result = self.run_cli("commit", "--reuse-dates-from", "missing", "--message", "Rebuild",
                              "--", "rebuilt", ok=False)
        self.assertIn("cannot resolve --reuse-dates-from", result.stderr)
        self.assertEqual(self.git_snapshot(), before)

        self.run_cli("commit", "--reuse-dates-from", original, "--message", "Rebuild", "--", "rebuilt")
        self.assertEqual(self.git("show", "-s", "--format=%aI %cI", "HEAD"),
                         f"{author_date} {committer_date}")
        self.run_cli("commit", "--amend", "--refresh-committer-date", "--all")
        self.assertEqual(self.git("show", "-s", "--format=%aI %cI", "HEAD"), f"{author_date} {new_date}")

    def test_amend_all_replaces_message_and_blocks_base(self):
        before = self.git_snapshot()
        self.assertIn("configured base branch",
                      self.run_cli("commit", "--amend", "--all", ok=False).stderr)
        self.assertEqual(self.git_snapshot(), before)
        self.prepare()
        self.change()
        (self.repo / "other").write_text("new other\n")
        self.commit()
        old_head = self.git("rev-parse", "HEAD")
        self.change("other")
        self.run_cli("commit", "--amend", "--message", "Revised", "--all")
        self.assertNotEqual(self.git("rev-parse", "HEAD"), old_head)
        self.assertEqual(self.git("log", "-1", "--format=%s"), "Revised")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_unpublished_amend_uses_normal_push(self):
        self.prepare()
        self.change()
        self.git("add", "tracked")
        self.git("commit", "-qm", "Unpublished")
        (self.repo / "tracked").write_text("amended\n")
        log = self.root / "push.log"
        git_executable = shutil.which("git")
        git_stub = self.bin / "git"
        git_stub.write_text('#!/usr/bin/env bash\n'
                            f'if [[ "$1" == push ]]; then printf "%s\\n" "$*" >> "{log}"; fi\n'
                            f'exec "{git_executable}" "$@"\n')
        git_stub.chmod(0o755)
        self.run_cli("commit", "--amend", "--all")
        self.assertNotIn("--force", log.read_text())
        self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "origin/feat/test"))

    def test_published_amend_uses_lease_and_rejects_race(self):
        self.prepare()
        self.change()
        self.commit()
        old_head = self.git("rev-parse", "HEAD")
        self.change("other")
        log = self.root / "push.log"
        git_executable = shutil.which("git")
        git_stub = self.bin / "git"
        git_stub.write_text('#!/usr/bin/env bash\n'
                            f'if [[ "$1" == push ]]; then printf "%s\\n" "$*" >> "{log}"; fi\n'
                            f'exec "{git_executable}" "$@"\n')
        git_stub.chmod(0o755)
        self.run_cli("commit", "--amend", "--all")
        self.assertNotEqual(self.git("rev-parse", "HEAD"), old_head)
        self.assertIn("--force-with-lease=", log.read_text())
        self.assertNotIn(" --force ", f" {log.read_text()} ")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "origin/feat/test"))

        old_remote = self.git("rev-parse", "HEAD")
        remote_advance = self.git("--git-dir", str(self.remote), "commit-tree",
                                  f"{old_remote}^{{tree}}", "-p", old_remote,
                                  "-m", "Concurrent remote update")
        (self.repo / "tracked").write_text("second amendment\n")
        git_stub.write_text('#!/usr/bin/env bash\n'
                            'if [[ "$1" == push && "$*" == *--force-with-lease* ]]; then\n'
                            f'  "{git_executable}" --git-dir "{self.remote}" update-ref refs/heads/feat/test {remote_advance}\n'
                            'fi\n'
                            f'exec "{git_executable}" "$@"\n')
        result = self.run_cli("commit", "--amend", "--all", ok=False)
        self.assertIn("lease-safe push failed", result.stderr)
        self.assertEqual(self.git("ls-remote", "--heads", "origin", "feat/test").split()[0],
                         remote_advance)
        self.assertEqual(self.git("branch", "--show-current"), "feat/test")

    def test_failed_amend_restores_original_index(self):
        self.prepare()
        self.change()
        self.commit()
        original_head = self.git("rev-parse", "HEAD")
        (self.repo / "staged").write_text("preexisting staged\n")
        self.git("add", "staged")
        (self.repo / "tracked").write_text("candidate amendment\n")
        original_status = self.git("status", "--porcelain")
        hook = self.repo / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)

        result = self.run_cli("commit", "--amend", "--all", ok=False)
        self.assertIn("original index was restored", result.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), original_head)
        self.assertEqual(self.git("status", "--porcelain"), original_status)
        self.assertEqual(self.git("rev-parse", "origin/feat/test"), original_head)

    def test_all_and_invalid_commit(self):
        self.prepare()
        self.change()
        self.change("other")
        self.run_cli("commit", "--message", "All", "--all")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIn("no changes", self.run_cli("commit", "--message", "Empty", "--all", ok=False).stderr)
        self.run_cli("commit", "--message", "Invalid", "--all", "--", "tracked", ok=False)
        self.run_cli("commit", "--all", ok=False)

    def test_manual_commit_and_push(self):
        self.save_settings(commit={"mode": "manual"})
        self.git("push", "-q", "origin", "main")
        self.prepare()
        self.change()
        before = self.git_snapshot()
        self.assertIn("skip reason=manual", self.commit().stdout)
        self.assertEqual(self.git_snapshot(), before)
        self.assertIn("pushed=false", self.run_cli("commit", "--override-manual",
                      "--message", "Manual", "--", "tracked").stdout)
        self.assertEqual(self.git("ls-remote", "--heads", "origin", "feat/test"), "")
        (self.repo / "tracked").write_text("manual amended\n")
        amended = self.run_cli("commit", "--amend", "--override-manual", "--all")
        self.assertIn("pushed=false", amended.stdout)
        self.assertEqual(self.git("ls-remote", "--heads", "origin", "feat/test"), "")
        self.git("push", "-u", "origin", "feat/test")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "origin/feat/test"))


if __name__ == "__main__":
    unittest.main()
