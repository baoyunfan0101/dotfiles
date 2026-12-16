source "$WORKFLOW_ROOT/lib/git-workflow/pr-metadata.sh"
source "$WORKFLOW_ROOT/lib/git-workflow/rewrite.sh"

commit_with_dates() {
  local source="$1"
  shift
  if [[ -z "$source" ]]; then
    git commit "$@"
    return
  fi

  local dates author_date committer_date
  dates="$(git show -s --no-show-signature --no-notes --format='%aI %cI' "$source")" || return 1
  read -r author_date committer_date <<< "$dates"
  GIT_COMMITTER_DATE="$committer_date" git commit --date="$author_date" "$@"
}

restore_failed_amend_index() {
  local original_index_tree="$1"

  git read-tree "$original_index_tree" || fail "amend failed and index recovery failed"
  fail "amend failed; original index was restored"
}

require_working_branch() {
  local branch="$1"

  BASE_BRANCHES_JSON="$(setting workflow.branch.bases)"
  if is_base_branch "$branch"; then
    fail "cannot $CURRENT_ACTION on a configured base branch: $branch"
  fi
}

resolve_configured_base() {
  local requested="$1"
  local resolved

  if ! resolved="$(python3 - "$BASE_BRANCHES_JSON" "$requested" <<'PY'
import json
import sys

bases = json.loads(sys.argv[1])
requested = sys.argv[2]
if not bases:
    print("no configured base branches in workflow.branch.bases")
    sys.exit(1)
if requested and requested not in bases:
    print("base is not configured in workflow.branch.bases: " + requested)
    sys.exit(1)
if not requested and len(bases) != 1:
    print("ambiguous base; specify --base BRANCH")
    sys.exit(1)
print(requested or bases[0])
PY
)"; then
    fail "$resolved"
  fi
  printf '%s\n' "$resolved"
}

push_working_branch() {
  local branch="$1"
  local remote
  local previous_remote_sha

  BASE_BRANCHES_JSON="$(setting workflow.branch.bases)" || return 1
  if is_base_branch "$branch"; then
    PR_SYNC_STATUS=none
    push_branch "$branch"
    return
  fi
  remote="$(remote_for_branch "$branch")" || return 1
  previous_remote_sha="$(remote_branch_sha "$remote" "$branch")" || return 1
  push_branch "$branch" || return 1
  sync_pr_after_push "$branch" "$remote" "$previous_remote_sha"
}
