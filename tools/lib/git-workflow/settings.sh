WORKFLOW_ENABLED=""
COMMIT_MODE=""
INTEGRATION_MODE=""
BASE_BRANCHES_JSON="[]"
BRANCH_MODE=""

is_base_branch() {
  local branch="$1"

  require_command python3

  python3 - "$branch" "$BASE_BRANCHES_JSON" <<'PY'
import json
import sys

branch = sys.argv[1]
base_branches = json.loads(sys.argv[2])
raise SystemExit(0 if branch in base_branches else 1)
PY
}

setting() {
  "$AGENT_PROJECT_COMMAND" get "$1"
}

load_prepare_settings() {
  load_backup_settings
  BRANCH_MODE="$(setting workflow.branch.mode)"
  SYNC_MODE="$(setting workflow.sync.mode)"
  SYNC_UPDATE_METHOD="$(setting workflow.sync.updateMethod)"
  BASE_BRANCHES_JSON="$(setting workflow.branch.bases)"
}

load_backup_settings() {
  BACKUP_MODE="$(setting workflow.backup.mode)"
  BACKUP_METHOD="$(setting workflow.backup.method)"
}

load_commit_settings() {
  COMMIT_MODE="$(setting workflow.commit.mode)"
}

load_delivery_settings() {
  BASE_BRANCHES_JSON="$(setting workflow.branch.bases)"
  SYNC_MODE="$(setting workflow.sync.mode)"
  SYNC_UPDATE_METHOD="$(setting workflow.sync.updateMethod)"
  INTEGRATION_MODE="$(setting workflow.delivery.mode)"
  INTEGRATION_MERGE_METHOD="$(setting workflow.delivery.mergeMethod)"
  DELETE_AFTER_INTEGRATION="$(setting workflow.delivery.deleteBranchAfterMerge)"
}
