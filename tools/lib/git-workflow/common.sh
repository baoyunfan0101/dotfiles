CURRENT_ACTION="workflow"

usage() {
  cat <<'EOF'
Usage:
  git-workflow prepare [--base BRANCH | --from-current] --branch-name NAME
  git-workflow prepare --continue
  git-workflow commit [--override-manual] --message MESSAGE (--all | -- PATH...)
  git-workflow commit --amend [--message MESSAGE] (--all | -- PATH...)
  git-workflow deliver [--base BRANCH] [--message MESSAGE] [--stay]
                       [--title TITLE] [--body-file PATH]

Commands:
  prepare  Back up selected changes, sync, then start or continue work.
  commit   Record selected changes and publish according to workflow.commit.mode.
  deliver  Deliver according to workflow.delivery.mode.

Prepare:
  --base BRANCH       Start from a configured base. Required when the base is ambiguous.
  --from-current      Start from the current working branch in fromAnyBranch mode.
  --continue          Keep the current branch. Bases require directCommit mode.

Commit:
  --override-manual         Make an explicitly requested local commit in manual mode.
  --reuse-dates-from COMMIT Preserve both timestamps when recreating a commit.
  --refresh-committer-date  Use Git's usual committer date when amending.

Deliver:
  --base BRANCH       Select an allowed target.
  --message MESSAGE   Override the local merge message.
  --stay              Stay on the working branch after PR submission without merging.
  --title TITLE       Set the title in PR delivery modes.
  --body-file PATH    Set the description in PR delivery modes.
EOF
}

fail() {
  printf '[git] %s error reason="%s"\n' "$CURRENT_ACTION" "$*" >&2
  exit 1
}

handle_error() {
  local status="$1"

  trap - ERR
  printf '[git] %s error status=%s\n' "$CURRENT_ACTION" "$status" >&2
  exit "$status"
}

require_command() {
  local command_name="$1"

  if ! command -v "$command_name" >/dev/null 2>&1; then
    fail "required command not found: $command_name"
  fi
}

trap 'handle_error "$?"' ERR
