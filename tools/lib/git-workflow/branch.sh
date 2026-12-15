BRANCH_NAME=""
ORIGINAL_BRANCH=""
WORKING_BRANCH=""
BRANCH_CREATED=false

validate_branch_name() {
  local branch_name="$1"
  local branch_type

  if [[ -z "$branch_name" ]]; then
    fail "--branch-name is required"
  fi

  if ! git check-ref-format --branch "$branch_name" >/dev/null 2>&1; then
    fail "invalid branch name: $branch_name"
  fi

  if [[ "$branch_name" != */* ]]; then
    fail "branch name must use <type>/<description>: $branch_name"
  fi

  branch_type="${branch_name%%/*}"
  case "$branch_type" in
    feat|fix|chore|docs|refactor|test|ci|build|perf|style|revert|hotfix)
      ;;
    *)
      fail "invalid branch type: $branch_type"
      ;;
  esac
}

validate_new_branch() {
  local branch_name="$1"

  validate_branch_name "$branch_name"
  if branch_exists_local "$branch_name"; then
    fail "branch already exists: $branch_name"
  fi
}

branch_exists_local() {
  git show-ref --verify --quiet "refs/heads/$1"
}

branch_remote_sha() {
  local remote="$1"
  local branch_name="$2"
  local result

  result="$(git ls-remote --heads "$remote" "refs/heads/$branch_name")" ||
    fail "cannot inspect remote branch: $remote/$branch_name"
  printf '%s\n' "${result%%$'\t'*}"
}

branch_checkout_new() {
  git checkout -q -b "$1"
}

branch_delete_local() {
  local branch_name="$1"
  local force="${2:-false}"

  if [[ "$force" == true ]]; then
    git branch -D -- "$branch_name" >/dev/null || fail "local branch deletion failed: $branch_name"
  else
    git branch -d -- "$branch_name" >/dev/null || fail "branch is not fully merged or local deletion failed: $branch_name"
  fi
}

branch_delete_remote() {
  local remote="$1"
  local branch_name="$2"
  local expected_sha="$3"

  git push --quiet "--force-with-lease=refs/heads/$branch_name:$expected_sha" \
    "$remote" ":refs/heads/$branch_name"
}
