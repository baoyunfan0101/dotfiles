import json
from copy import deepcopy
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile
import unittest

from sandbox import isolated_environment


WORKFLOW = Path(__file__).resolve().parents[1] / "tools"
CLI = WORKFLOW / "bin/git-workflow"
DEFAULT_SETTINGS = runpy.run_path(str(WORKFLOW / "bin/agent-project"))["DEFAULT_SETTINGS"]


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.remote = self.root / "remote.git"
        self.env = isolated_environment(self.root)
        self.git("init", "-q", "-b", "main")
        self.git("init", "-q", "--bare", str(self.remote))
        self.git("remote", "add", "origin", str(self.remote))
        (self.repo / "tracked").write_text("original\n")
        self.config = deepcopy(DEFAULT_SETTINGS)
        self.config["workflow"]["enabled"] = True
        self.config["workflow"]["branch"]["mode"] = "directCommit"
        self.config["workflow"]["sync"]["mode"] = "none"
        self.save_config()
        self.git("add", ".")
        self.git("commit", "-qm", "Initial")
        self.git("push", "-qu", "origin", "main")

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], cwd=self.repo, env=self.env, text=True,
            stderr=subprocess.PIPE,
        ).strip()

    def run_cli(self, *args, ok=True):
        result = subprocess.run([str(CLI), *args], cwd=self.repo, env=self.env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def save_config(self, commit=False):
        path = self.repo / ".ai/project.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(self.config))
        if commit:
            self.git("add", ".ai/project.json")
            if subprocess.run(["git", "diff", "--cached", "--quiet"],
                              cwd=self.repo, env=self.env).returncode != 0:
                self.git("commit", "-qm", "Configure")
                self.git("push", "-q", "origin", "main")

    def set_backup(self, method, mode="all"):
        self.config["workflow"]["backup"].update(
            method=method, mode=mode)
        self.save_config(commit=True)

    def selected_changes(self):
        (self.repo / "tracked").write_text("staged\n")
        self.git("add", "tracked")
        (self.repo / "tracked").write_text("unstaged\n")
        (self.repo / "new-file").write_text("untracked\n")

    def clean_changes(self):
        self.git("restore", "--staged", "--worktree", "tracked")
        (self.repo / "new-file").unlink(missing_ok=True)

    def create(self):
        result = self.run_cli("prepare", "--continue")
        match = re.search(r"backup_ref=([^\s]+)", result.stdout)
        self.assertIsNotNone(match, result.stdout)
        return "b-" + self.git("rev-parse", match.group(1))

    def backup_refs(self):
        refs = self.git("for-each-ref", "--format=%(refname) %(objectname) %(subject)",
                        "refs/agent-workflow/backups/").splitlines()
        stashes = self.git("stash", "list", "--format=%gd %H %gs").splitlines()
        return {"b-" + oid: ref
                for ref, oid, subject in (line.split(maxsplit=2) for line in refs + stashes)
                if "agent-workflow backup " in subject}

    def listed_ids(self):
        return list(self.backup_refs())

    def apply_backup(self, backup_id):
        ref = self.backup_refs()[backup_id]
        if ref.startswith("refs/"):
            self.git("cherry-pick", "--no-commit", ref)
        else:
            self.git("stash", "apply", "--index", ref)

    def delete_backup(self, backup_id):
        ref = self.backup_refs()[backup_id]
        if ref.startswith("refs/"):
            self.git("update-ref", "-d", ref)
        else:
            self.git("stash", "drop", ref)

    def stub_git(self, body):
        stub_dir = self.root / "stub-bin"
        stub_dir.mkdir(exist_ok=True)
        real_git = shutil.which("git")
        stub = stub_dir / "git"
        stub.write_text('#!/usr/bin/env bash\n' + body + '\n'
                        f'exec "{real_git}" "$@"\n')
        stub.chmod(0o755)
        self.env["PATH"] = f"{stub_dir}:{self.env['PATH']}"
        return stub

    def local_snapshot(self):
        return (self.git("rev-parse", "HEAD"), self.git("ls-files", "--stage"),
                self.git("status", "--porcelain"),
                {str(p.relative_to(self.repo)): p.read_bytes()
                 for p in self.repo.rglob("*") if p.is_file() and
                 ".git" not in p.relative_to(self.repo).parts})

    def clean_all_changes(self):
        self.git("restore", "--staged", "--worktree", ".")
        self.git("clean", "-fd")

    def untrack_configuration(self):
        self.git("rm", "--cached", ".ai/project.json")
        self.git("commit", "-qm", "Keep configuration local")
        (self.repo / ".git/info/exclude").write_text("/.ai/project.json\n")

    def test_ignored_configuration_is_not_backed_up_as_untracked(self):
        for method in ("stash", "commit"):
            with self.subTest(method=method):
                self.setUp()
                self.set_backup(method, "untracked")
                self.untrack_configuration()
                (self.repo / "other").write_text("save me\n")
                backup_id = self.create()
                self.assertTrue((self.repo / ".ai/project.json").exists())
                self.assertFalse((self.repo / "other").exists())
                self.apply_backup(backup_id)
                self.assertEqual((self.repo / "other").read_text(), "save me\n")
                self.delete_backup(backup_id)
                (self.repo / "other").unlink()

    def test_explicitly_unignored_configuration_follows_backup_mode(self):
        for method in ("stash", "commit"):
            for mode in ("none", "tracked", "untracked", "all"):
                with self.subTest(method=method, mode=mode):
                    self.setUp()
                    self.set_backup(method, mode)
                    self.untrack_configuration()
                    (self.repo / ".gitignore").write_text("!/.ai/project.json\n")
                    self.git("add", ".gitignore")
                    self.git("commit", "-qm", "Unignore configuration")
                    result = self.run_cli("prepare", "--continue")
                    selected = mode in ("untracked", "all")
                    self.assertEqual((self.repo / ".ai/project.json").exists(), not selected)
                    if selected:
                        backup_id = re.search(r"id=(b-[0-9a-f]{40,64})", result.stdout).group(1)
                        self.apply_backup(backup_id)
                        self.assertTrue((self.repo / ".ai/project.json").exists())
                        self.delete_backup(backup_id)
                    else:
                        self.assertIn("backup=none", result.stdout)

    def test_tracked_configuration_uses_tracked_backup_selection(self):
        for method in ("stash", "commit"):
            with self.subTest(method=method):
                self.setUp()
                self.set_backup(method, "tracked")
                path = self.repo / ".ai/project.json"
                original = path.read_text()
                path.write_text(original + "\n")
                backup_id = self.create()
                self.assertEqual(path.read_text(), original)
                self.apply_backup(backup_id)
                self.assertEqual(path.read_text(), original + "\n")
                self.delete_backup(backup_id)

    def test_manual_lifecycle_discards_then_applies(self):
        for method in ("stash", "commit"):
            with self.subTest(method=method):
                self.set_backup(method)
                self.selected_changes()
                original_index = self.git("show", ":tracked")
                head = self.git("rev-parse", "HEAD")
                backup_id = self.create()
                self.assertEqual(self.git("status", "--porcelain"), "")
                self.assertEqual(self.listed_ids(), [backup_id])
                sha = backup_id[2:]
                if method == "commit":
                    self.assertEqual(self.git("show", "-s", "--format=%P", sha), head)
                    self.assertEqual(self.git("stash", "list"), "")
                    refs = self.git("for-each-ref", "--format=%(objectname)",
                                    "refs/agent-workflow/backups/")
                    self.assertEqual(refs, sha)
                else:
                    self.assertEqual(self.git("stash", "list", "--format=%H"), sha)
                    self.assertGreaterEqual(len(self.git("show", "-s", "--format=%P", sha).split()), 2)
                self.apply_backup(backup_id)
                self.assertEqual((self.repo / "tracked").read_text(), "unstaged\n")
                self.assertEqual((self.repo / "new-file").read_text(), "untracked\n")
                self.assertEqual(self.git("show", ":tracked"),
                                 original_index if method == "stash" else "unstaged")
                self.assertEqual(self.git("rev-parse", "HEAD"), head)
                self.assertEqual(self.listed_ids(), [backup_id])
                before = self.local_snapshot()
                self.delete_backup(backup_id)
                self.assertEqual(self.local_snapshot(), before)
                self.assertEqual(self.listed_ids(), [])
                self.clean_all_changes()

    def test_selection_modes_preserve_unselected_changes(self):
        for method in ("stash", "commit"):
            for mode in ("none", "tracked", "untracked", "all"):
                with self.subTest(method=method, mode=mode):
                    self.set_backup(method, mode)
                    self.selected_changes()
                    (self.repo / "added").write_text("new staged file\n")
                    self.git("add", "added")
                    (self.repo / "space [1]").write_text("literal path\n")
                    before_index = self.git("ls-files", "--stage")
                    result = self.run_cli("prepare", "--continue")
                    if mode == "none":
                        self.assertIn("backup=none", result.stdout)
                        self.assertEqual(self.listed_ids(), [])
                    else:
                        backup_id = re.search(r"id=(b-[0-9a-f]{40,64})", result.stdout).group(1)
                        if mode in ("tracked", "all"):
                            self.assertEqual((self.repo / "tracked").read_text(), "original\n")
                            self.assertFalse((self.repo / "added").exists())
                        else:
                            self.assertEqual((self.repo / "tracked").read_text(), "unstaged\n")
                            self.assertEqual(self.git("ls-files", "--stage"), before_index)
                        self.assertEqual((self.repo / "new-file").exists(), mode == "tracked")
                        self.assertEqual((self.repo / "space [1]").exists(), mode == "tracked")
                        self.clean_all_changes()
                        self.apply_backup(backup_id)
                        self.assertEqual((self.repo / "tracked").read_text(),
                                         "original\n" if mode == "untracked" else "unstaged\n")
                        self.assertEqual((self.repo / "added").exists(), mode != "untracked")
                        self.assertEqual((self.repo / "new-file").exists(), mode != "tracked")
                        self.delete_backup(backup_id)
                    self.clean_all_changes()

    def test_prepare_discards_and_retains_all_backups(self):
        for method in ("stash", "commit"):
            with self.subTest(method=method):
                self.set_backup(method)
                (self.repo / "tracked").write_text("manual\n")
                manual = self.create()
                self.selected_changes()
                branch = f"feat/{method}"
                self.run_cli("prepare", "--base", "main", "--branch-name", branch)
                self.assertEqual(self.git("branch", "--show-current"), branch)
                self.assertEqual(self.git("status", "--porcelain"), "")
                self.assertEqual((self.repo / "tracked").read_text(), "original\n")
                ids = self.listed_ids()
                self.assertEqual(len(ids), 2)
                self.assertIn(manual, ids)
                self.assertEqual(bool(self.git("stash", "list")), method == "stash")
                self.assertEqual(self.git("ls-remote", "origin", "refs/agent-workflow/backups/*"), "")
                for backup_id in ids:
                    self.delete_backup(backup_id)
                self.git("switch", "main")

    def test_prepare_failure_retains_backup_without_applying(self):
        for method in ("stash", "commit"):
            with self.subTest(method=method):
                self.config["workflow"]["sync"]["mode"] = "update"
                self.set_backup(method)
                self.selected_changes()
                self.git("remote", "remove", "origin")
                result = self.run_cli("prepare", "--base", "main",
                                      "--branch-name", f"feat/fail-{method}", ok=False)
                self.assertIn("backup retained", result.stderr)
                self.assertEqual(self.git("status", "--porcelain"), "")
                self.assertEqual(self.git("branch", "--show-current"), "main")
                backup_id = self.listed_ids()[0]
                self.apply_backup(backup_id)
                self.assertEqual((self.repo / "tracked").read_text(), "unstaged\n")
                self.delete_backup(backup_id)
                self.clean_all_changes()
                self.git("remote", "add", "origin", str(self.remote))

    def test_stable_identity_and_delete_isolation(self):
        for method in ("stash", "commit"):
            with self.subTest(method=method):
                self.set_backup(method)
                (self.repo / "tracked").write_text("A\n")
                first = self.create()
                (self.repo / "tracked").write_text("unrelated\n")
                self.git("stash", "push", "-m", "user stash")
                unrelated = self.git("rev-parse", "refs/stash")
                (self.repo / "tracked").write_text("B\n")
                second = self.create()
                self.git("update-ref", "refs/agent-workflow/backups/unrelated", "HEAD")
                self.assertEqual(set(self.listed_ids()), {first, second})
                self.apply_backup(first)
                self.assertEqual((self.repo / "tracked").read_text(), "A\n")
                before = self.local_snapshot()
                refs = self.git("for-each-ref", "--format=%(refname) %(objectname)", "refs/heads")
                self.delete_backup(first)
                self.assertEqual(self.local_snapshot(), before)
                self.assertEqual(self.git("for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"), refs)
                self.assertEqual(self.git("rev-parse", "refs/agent-workflow/backups/unrelated"), self.git("rev-parse", "HEAD"))
                self.assertEqual(self.listed_ids(), [second])
                self.assertIn(unrelated, self.git("stash", "list", "--format=%H"))
                self.delete_backup(second)
                self.assertEqual(self.git("stash", "list", "--format=%H"), unrelated)
                self.clean_all_changes()
                self.git("stash", "drop", "stash@{0}")

    def test_apply_old_backup_keeps_new_head_and_unrelated_work(self):
        for method in ("stash", "commit"):
            with self.subTest(method=method):
                self.set_backup(method)
                (self.repo / "tracked").write_text("old useful change\n")
                backup_id = self.create()
                (self.repo / "later").write_text("later commit\n")
                self.git("add", "later")
                self.git("commit", "-qm", "Later", "--allow-empty")
                head = self.git("rev-parse", "HEAD")
                (self.repo / "later").write_text("current staged\n")
                self.git("add", "later")
                (self.repo / "later").write_text("current unstaged\n")
                self.apply_backup(backup_id)
                self.assertEqual(self.git("rev-parse", "HEAD"), head)
                self.assertEqual((self.repo / "later").read_text(), "current unstaged\n")
                self.assertEqual(self.git("show", ":later"), "current staged")
                self.assertEqual((self.repo / "tracked").read_text(), "old useful change\n")
                self.assertIn(backup_id, self.listed_ids())
                self.delete_backup(backup_id)
                self.clean_all_changes()

    def test_creation_and_verification_failure_never_discard(self):
        for method in ("stash", "commit"):
            for failure in ("construct", "store", "verify", "missing"):
                with self.subTest(method=method, failure=failure):
                    self.set_backup(method)
                    self.selected_changes()
                    before = self.local_snapshot()
                    marker = self.root / "stored"
                    marker.unlink(missing_ok=True)
                    store_condition = ('"$1" == stash && "$2" == store' if method == "stash"
                                       else '"$1" == update-ref && "$2" == refs/agent-workflow/backups/*')
                    real_git = shutil.which("git")
                    if failure == "construct":
                        body = 'if [[ "$1" == commit-tree ]]; then exit 1; fi'
                    elif failure in ("store", "missing"):
                        body = f'if [[ {store_condition} ]]; then exit {1 if failure == "store" else 0}; fi'
                    else:
                        body = (f'if [[ {store_condition} ]]; then\n'
                                f'  "{real_git}" "$@" || exit $?\n'
                                f'  touch "{marker}"; exit 0\nfi\n'
                                f'if [[ -e "{marker}" && "$1" == rev-parse && "$2" == *^* ]]; then exit 1; fi')
                    stub = self.stub_git(body)
                    self.run_cli("prepare", "--continue", ok=False)
                    self.assertEqual(self.local_snapshot(), before)
                    stub.unlink()
                    for backup_id in self.listed_ids():
                        self.delete_backup(backup_id)
                    self.clean_all_changes()

    def test_untracked_discard_is_exact_and_preserves_ignored_files(self):
        for method in ("stash", "commit"):
            with self.subTest(method=method):
                self.set_backup(method, "untracked")
                (self.repo / ".git/info/exclude").write_text("*.ignored\n")
                (self.repo / "folder").mkdir(exist_ok=True)
                (self.repo / "folder/keep.ignored").write_text("ignored\n")
                (self.repo / "folder/saved").write_text("selected\n")
                real_git = shutil.which("git")
                condition = ('"$1" == stash && "$2" == store' if method == "stash"
                             else '"$1" == update-ref && "$2" == refs/agent-workflow/backups/*')
                stub = self.stub_git(f'if [[ {condition} ]]; then\n'
                                     f'  "{real_git}" "$@" || exit $?\n'
                                     '  echo new > folder/new-file; exit 0\nfi')
                backup_id = self.create()
                self.assertFalse((self.repo / "folder/saved").exists())
                self.assertEqual((self.repo / "folder/keep.ignored").read_text(), "ignored\n")
                self.assertTrue((self.repo / "folder/new-file").exists())
                stub.unlink()
                self.apply_backup(backup_id)
                self.assertEqual((self.repo / "folder/saved").read_text(), "selected\n")
                self.delete_backup(backup_id)
                self.clean_all_changes()

    def test_deleted_binary_and_symlink_changes_round_trip(self):
        for method in ("stash", "commit"):
            with self.subTest(method=method):
                self.set_backup(method)
                (self.repo / "tracked").unlink()
                (self.repo / "binary").write_bytes(b"\x00\xffsaved\x00")
                self.git("add", "binary")
                (self.repo / "link").symlink_to("binary")
                backup_id = self.create()
                self.assertEqual(self.git("status", "--porcelain"), "")
                self.apply_backup(backup_id)
                self.assertFalse((self.repo / "tracked").exists())
                self.assertEqual((self.repo / "binary").read_bytes(), b"\x00\xffsaved\x00")
                self.assertEqual((self.repo / "link").readlink(), Path("binary"))
                self.delete_backup(backup_id)
                self.clean_all_changes()

    def test_recreated_staged_deletion_is_not_overwritten(self):
        for method in ("stash", "commit"):
            for mode in ("tracked", "all"):
                with self.subTest(method=method, mode=mode):
                    self.set_backup(method, mode)
                    self.git("rm", "tracked")
                    (self.repo / "tracked").write_text("untracked replacement\n")
                    before = self.local_snapshot()
                    self.run_cli("prepare", "--continue", ok=False)
                    self.assertEqual(self.local_snapshot(), before)
                    self.assertEqual(self.listed_ids(), [])
                    self.clean_all_changes()

    def test_files_changed_after_snapshot_are_not_discarded(self):
        for method in ("stash", "commit"):
            for mode in ("tracked", "untracked"):
                with self.subTest(method=method, mode=mode):
                    self.set_backup(method, mode)
                    path = "tracked" if mode == "tracked" else "new-file"
                    if mode == "tracked":
                        (self.repo / path).unlink()
                    else:
                        (self.repo / path).write_text("saved\n")
                    index = self.git("ls-files", "--stage")
                    real_git = shutil.which("git")
                    condition = ('"$1" == stash && "$2" == store' if method == "stash"
                                 else '"$1" == update-ref && "$2" == refs/agent-workflow/backups/*')
                    stub = self.stub_git(f'if [[ {condition} ]]; then\n'
                                         f'  "{real_git}" "$@" || exit $?\n'
                                         f'  echo later > {path}; exit 0\nfi')
                    result = self.run_cli("prepare", "--continue", ok=False)
                    self.assertIn("changed during backup", result.stderr)
                    self.assertEqual((self.repo / path).read_text(), "later\n")
                    self.assertEqual(self.git("ls-files", "--stage"), index)
                    stub.unlink()
                    ids = self.listed_ids()
                    self.assertEqual(len(ids), 1)
                    self.delete_backup(ids[0])
                    self.clean_all_changes()

    def test_continue_sync_failure_retains_backup_without_applying(self):
        for method in ("stash", "commit"):
            with self.subTest(method=method):
                self.config["workflow"]["sync"]["mode"] = "fetch"
                self.set_backup(method)
                branch = f"feat/continue-{method}"
                self.run_cli("prepare", "--base", "main", "--branch-name", branch)
                self.selected_changes()
                head = self.git("rev-parse", "HEAD")
                stub = self.stub_git('if [[ "$1" == fetch ]]; then exit 1; fi')
                result = self.run_cli("prepare", "--continue", ok=False)
                self.assertIn("backup retained", result.stderr)
                self.assertEqual(self.git("branch", "--show-current"), branch)
                self.assertEqual(self.git("rev-parse", "HEAD"), head)
                self.assertEqual(self.git("status", "--porcelain"), "")
                stub.unlink()
                ids = self.listed_ids()
                self.assertEqual(len(ids), 1)
                self.apply_backup(ids[0])
                self.assertEqual((self.repo / "tracked").read_text(), "unstaged\n")
                self.delete_backup(ids[0])
                self.clean_all_changes()
                self.git("switch", "main")

    def test_empty_selection_skips_and_identical_backups_have_unique_ids(self):
        self.assertIn("backup=none", self.run_cli("prepare", "--continue").stdout)
        for method in ("stash", "commit"):
            self.set_backup(method)
            ids = []
            for _ in range(2):
                (self.repo / "tracked").write_text("same\n")
                ids.append(self.create())
            self.assertNotEqual(*ids)
            for backup_id in ids:
                self.delete_backup(backup_id)
