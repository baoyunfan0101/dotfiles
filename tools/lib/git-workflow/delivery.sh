INTEGRATION_MERGE_METHOD=""
DELETE_AFTER_INTEGRATION=false
INTEGRATION_MESSAGE=""
PR_TITLE=""
PR_REQUESTED_TITLE=""
PR_BODY_FILE=""
INTEGRATION_BRANCH_DELETED=false
DELIVERY_BASE=""
PR_STAY=false

source "$WORKFLOW_ROOT/lib/git-workflow/branch.sh"
source "$WORKFLOW_ROOT/lib/git-workflow/mutation.sh"

parse_delivery_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --base)
        [[ $# -ge 2 && -n "$2" ]] || fail "missing value for --base"
        DELIVERY_BASE="$2"
        shift 2
        ;;
      --base=*)
        DELIVERY_BASE="${1#*=}"
        [[ -n "$DELIVERY_BASE" ]] || fail "missing value for --base"
        shift
        ;;
      --stay)
        PR_STAY=true
        shift
        ;;
      --title)
        [[ $# -ge 2 && -n "$2" ]] || fail "missing value for --title"
        PR_REQUESTED_TITLE="$2"
        shift 2
        ;;
      --body-file)
        [[ $# -ge 2 && -n "$2" ]] || fail "missing value for --body-file"
        PR_BODY_FILE="$2"
        shift 2
        ;;
      --message)
        [[ $# -ge 2 ]] || fail "missing value for --message"
        INTEGRATION_MESSAGE="$2"
        shift 2
        ;;
      --message=*)
        INTEGRATION_MESSAGE="${1#*=}"
        shift
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        fail "unknown option: $1"
        ;;
    esac
  done
}

delete_delivered_branch() {
  local working_branch="$1"
  local base_branch="$2"
  local remote
  local remote_sha
  local remote_deleted=false

  remote="$(remote_for_branch "$working_branch" "$base_branch")"

  remote_sha="$(branch_remote_sha "$remote" "$working_branch")"
  if [[ -n "$remote_sha" ]]; then
    [[ "$remote_sha" == "$(git rev-parse "$working_branch")" ]] ||
      fail "remote working branch changed after integration: $remote/$working_branch"
    branch_delete_remote "$remote" "$working_branch" "$remote_sha" ||
      fail "remote branch deletion failed: $remote/$working_branch"
    remote_deleted=true
  fi

  if [[ "$INTEGRATION_MERGE_METHOD" == "squash" ]]; then
    branch_delete_local "$working_branch" true
  else
    branch_delete_local "$working_branch"
  fi

  if [[ "$remote_deleted" == true ]]; then
    INTEGRATION_BRANCH_DELETED="local-and-remote"
  else
    INTEGRATION_BRANCH_DELETED="local"
  fi
}

branch_summary() {
  local working_branch="$1"
  local base_branch="$2"
  local subject
  local description

  if [[ "$(git rev-list --count "$base_branch..$working_branch")" == 1 ]]; then
    subject="$(git log -1 --format=%s "$base_branch..$working_branch")"
    if [[ -n "$subject" ]]; then
      printf '%s\n' "$subject"
      return 0
    fi
  fi

  if [[ "$working_branch" =~ ^([[:alnum:]_]+)/([[:alnum:]_]+)-(.+)$ ]]; then
    description="${BASH_REMATCH[3]//-/ }"
    printf '%s(%s): %s\n' "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}" "$description"
  else
    printf '%s\n' "$working_branch"
  fi
}

integrate_local_branch() {
  local working_branch="$1"
  local base_branch="$2"
  local base_original_sha
  local delivery_sha
  local merge_needed=true

  base_original_sha="$(git rev-parse "$base_branch^{commit}")"

  if [[ "$INTEGRATION_MERGE_METHOD" == "squash" && -z "$INTEGRATION_MESSAGE" ]]; then
    INTEGRATION_MESSAGE="$(branch_summary "$working_branch" "$base_branch")"
  fi

  git checkout -q "$base_branch"
  if ! sync_current_branch "$base_branch"; then
    git checkout -q "$working_branch" || fail "base sync failed and working branch checkout failed"
    fail "base sync failed; current branch and commits were preserved"
  fi

  case "$INTEGRATION_MERGE_METHOD" in
    mergeCommit)
      if git merge-base --is-ancestor "$working_branch" HEAD; then
        merge_needed=false
      fi

      if [[ "$merge_needed" == true ]]; then
        if [[ -n "$INTEGRATION_MESSAGE" ]]; then
          git merge --quiet --no-ff -m "$INTEGRATION_MESSAGE" "$working_branch" || restore_failed_integration "$working_branch" "$base_original_sha"
        else
          git merge --quiet --no-ff --no-edit "$working_branch" || restore_failed_integration "$working_branch" "$base_original_sha"
        fi
      fi
      ;;
    squash)
      if git diff --quiet HEAD "$working_branch"; then
        merge_needed=false
      fi

      if [[ "$merge_needed" == true ]]; then
        git merge --quiet --squash "$working_branch" || restore_failed_integration "$working_branch" "$base_original_sha"
        git commit --quiet -m "$INTEGRATION_MESSAGE" || restore_failed_integration "$working_branch" "$base_original_sha"
      fi
      ;;
    *)
      fail "unsupported git.integration.mergeMethod: $INTEGRATION_MERGE_METHOD"
      ;;
  esac

  delivery_sha="$(git rev-parse HEAD)"

  if ! push_branch "$base_branch"; then
    git checkout "$working_branch" >/dev/null 2>&1 || true
    fail "integration completed locally but push failed; commits and branches were preserved"
  fi

  if [[ "$DELETE_AFTER_INTEGRATION" == true ]]; then
    delete_delivered_branch "$working_branch" "$base_branch"
  fi

  printf '[git] deliver ok mode=localMerge target=%s method=%s sha=%s deleted=%s\n' \
    "$base_branch" \
    "$INTEGRATION_MERGE_METHOD" \
    "${delivery_sha:0:7}" \
    "$INTEGRATION_BRANCH_DELETED"
}

restore_failed_integration() {
  local working_branch="$1"
  local base_original_sha="$2"

  git merge --abort >/dev/null 2>&1 || true
  git reset --hard --quiet "$base_original_sha" || fail "integration failed and base recovery failed"
  git checkout -q "$working_branch" || fail "integration failed and working branch checkout failed"
  fail "local integration failed; base and working branch were restored"
}

initialize_delivery() {
  preflight_core
  require_repository

  if ! project_workflow_enabled; then
    printf '[git] %s skip reason=workflow-disabled\n' "$CURRENT_ACTION"
    exit 0
  fi

  load_delivery_settings

  if [[ "$PR_STAY" == true && "$INTEGRATION_MODE" != pullRequest ]]; then
    fail "--stay applies only to pullRequest delivery"
  fi
  if [[ -n "$INTEGRATION_MESSAGE" && "$INTEGRATION_MODE" != localMerge ]]; then
    fail "--message applies only to localMerge delivery"
  fi
  if [[ "$INTEGRATION_MODE" == localMerge &&
        ( -n "$PR_REQUESTED_TITLE" || -n "$PR_BODY_FILE" ) ]]; then
    fail "--title and --body-file apply only to PR delivery"
  fi
  if [[ -n "$PR_BODY_FILE" && ( ! -f "$PR_BODY_FILE" || ! -r "$PR_BODY_FILE" || ! -s "$PR_BODY_FILE" ) ]]; then
    fail "--body-file requires a readable, non-empty file"
  fi

  working_branch="$(current_branch)"
  if is_base_branch "$working_branch"; then
    fail "cannot deliver from a configured base branch: $working_branch"
  fi
  if [[ -n "$DELIVERY_BASE" ]] && ! is_base_branch "$DELIVERY_BASE"; then
    fail "base is not configured in workflow.branch.bases: $DELIVERY_BASE"
  fi

  if has_local_changes; then
    fail "working tree must be clean before $CURRENT_ACTION"
  fi

  preflight_delivery
}

resolve_delivery_base() {
  local open_prs='[]'
  local resolved
  if [[ "$INTEGRATION_MODE" != localMerge ]]; then
    open_prs="$(gh pr list --state open --head "$working_branch" --limit 1000 \
      --json url,baseRefName,isCrossRepository)" || fail "cannot check existing pull requests"
  fi
  if ! resolved="$(python3 - "$BASE_BRANCHES_JSON" "$DELIVERY_BASE" "$open_prs" <<'PY'
import json
import sys

bases = json.loads(sys.argv[1])
explicit = sys.argv[2]
prs = [pr for pr in json.loads(sys.argv[3]) if not pr.get("isCrossRepository")]

def fail(message):
    print(message)
    sys.exit(1)

if explicit:
    prs = [pr for pr in prs if pr["baseRefName"] == explicit]
if len(prs) > 1:
    fail("ambiguous open PRs; specify --base <branch>")
if prs:
    base = prs[0]["baseRefName"]
    if base not in bases:
        fail("PR base is not configured in workflow.branch.bases: " + base)
    url = prs[0]["url"]
else:
    if explicit:
        base = explicit
    elif len(bases) == 1:
        base = bases[0]
    else:
        fail("ambiguous delivery base; specify --base <branch>")
    url = ""
print(base + "\t" + url)
PY
)"; then
    fail "$resolved"
  fi
  IFS=$'\t' read -r base_branch pr_url <<< "$resolved"
}

submit_pull_request() {
  local remote base_ref previous_remote_sha
  local edit_args=()
  remote="$(remote_for_branch "$working_branch" "$base_branch")"
  git fetch --quiet "$remote" "refs/heads/$base_branch:refs/remotes/$remote/$base_branch"
  base_ref="refs/remotes/$remote/$base_branch"
  git rev-parse --verify "$base_ref^{commit}" >/dev/null
  [[ "$(git rev-list --count "$base_ref..$working_branch")" != 0 ]] || fail "working branch has no commits to submit"
  PR_TITLE="$PR_REQUESTED_TITLE"
  if [[ -z "$PR_TITLE" ]]; then
    PR_TITLE="$(branch_summary "$working_branch" "$base_ref")"
  fi
  [[ -n "$PR_TITLE" ]] || fail "cannot derive PR title"
  pr_temp="$(mktemp -d)" || fail "cannot prepare PR metadata"
  trap 'rm -rf -- "$pr_temp"' EXIT
  if [[ -n "$pr_url" ]]; then
    gh pr view "$pr_url" --json body > "$pr_temp/view.json" || fail "cannot read existing PR description"
    python3 "$PR_SUMMARY_HELPER" extract "$pr_temp/view.json" "$pr_temp/existing-body" ||
      fail "cannot read existing PR description"
  else
    : > "$pr_temp/existing-body"
  fi
  previous_remote_sha="$(remote_branch_sha "$remote" "$working_branch")"
  if [[ -n "$PR_BODY_FILE" ]]; then
    python3 "$PR_SUMMARY_HELPER" author "$PR_BODY_FILE" "$pr_temp/updated-body" ||
      fail "cannot read authored PR description"
  else
    render_pr_body "$pr_temp" "$base_ref" "$previous_remote_sha" "$working_branch" \
      "$pr_temp/existing-body" "$pr_temp/updated-body" || fail "cannot update PR Summary safely"
  fi
  push_branch "$working_branch" "$base_branch" || fail "PR branch push failed"
  if [[ -z "$pr_url" ]]; then
    pr_url="$(gh pr create --base "$base_branch" --head "$working_branch" \
      --title "$PR_TITLE" --body-file "$pr_temp/updated-body")" ||
      fail "PR branch was pushed but PR creation failed; working branch retained"
  else
    edit_args=("$pr_url")
    if [[ -n "$PR_REQUESTED_TITLE" ]]; then
      edit_args+=(--title "$PR_REQUESTED_TITLE")
    fi
    if ! cmp -s "$pr_temp/existing-body" "$pr_temp/updated-body"; then
      edit_args+=(--body-file "$pr_temp/updated-body")
    fi
    if (( ${#edit_args[@]} > 1 )); then
      gh pr edit "${edit_args[@]}" >/dev/null ||
        fail "PR branch was pushed but PR metadata update failed; working branch retained"
    fi
  fi
  rm -rf -- "$pr_temp"
  trap - EXIT
}

finish_pull_request_submission() {
  if [[ "$PR_STAY" != true ]]; then
    git checkout -q "$base_branch" ||
      fail "PR submitted at $pr_url but could not switch to base $base_branch"
  fi
  printf '[git] deliver ok mode=pullRequest target=%s branch=%s current=%s url=%s\n' \
    "$base_branch" "$working_branch" "$(current_branch)" "$pr_url"
}

merge_pull_request() {
  local queue_enabled merge_flag remote
  queue_enabled="$(gh api graphql \
    -f query='query($url: URI!) { resource(url: $url) { ... on PullRequest { isMergeQueueEnabled } } }' \
    -f url="$pr_url" --jq '.data.resource.isMergeQueueEnabled')"
  case "$queue_enabled" in
    false) ;;
    true) fail "PR submitted at $pr_url; the merge queue controls the merge method" ;;
    *) fail "PR submitted at $pr_url; cannot verify merge queue policy" ;;
  esac
  case "$INTEGRATION_MERGE_METHOD" in
    mergeCommit) merge_flag=--merge ;;
    squash) merge_flag=--squash ;;
    *) fail "unsupported workflow.delivery.mergeMethod: $INTEGRATION_MERGE_METHOD" ;;
  esac
  gh pr merge "$pr_url" "$merge_flag" --match-head-commit "$(git rev-parse HEAD)" ||
    fail "PR submitted at $pr_url but merge failed; check required reviews and status checks"
  [[ "$(gh pr view "$pr_url" --json state --jq '.state')" == MERGED ]] || fail "PR merge has not completed at $pr_url; local Git state was preserved"
  remote="$(remote_for_branch "$working_branch" "$base_branch")"
  git fetch --quiet "$remote" "refs/heads/$base_branch:refs/remotes/$remote/$base_branch"
  git checkout -q "$base_branch"
  if ! git merge --quiet --ff-only "refs/remotes/$remote/$base_branch"; then
    git checkout -q "$working_branch"
    fail "PR merged remotely but base sync failed; local commits and branches were preserved"
  fi
  if [[ "$DELETE_AFTER_INTEGRATION" == true ]]; then
    delete_delivered_branch "$working_branch" "$base_branch"
  fi
  printf '[git] deliver ok mode=pullRequestAndMerge target=%s method=%s deleted=%s url=%s\n' \
    "$base_branch" "$INTEGRATION_MERGE_METHOD" "$INTEGRATION_BRANCH_DELETED" "$pr_url"
}
