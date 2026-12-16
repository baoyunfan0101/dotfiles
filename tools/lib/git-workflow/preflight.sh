preflight_error() {
  printf '[git] %s error check=%s reason="%s" required-by=%s fix="%s"\n' \
    "$CURRENT_ACTION" "$1" "$2" "$3" "$4" >&2
  exit 1
}

preflight_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    preflight_error "$1" "command not found" "$2" "$3"
  fi
}

preflight_core() {
  preflight_command git core "install git and ensure it is on PATH"
  preflight_command python3 core "install python3 and ensure it is on PATH"
  if command -v agent-project >/dev/null 2>&1; then
    AGENT_PROJECT_COMMAND=agent-project
  elif [[ -x "$WORKFLOW_ROOT/bin/agent-project" ]]; then
    AGENT_PROJECT_COMMAND="$WORKFLOW_ROOT/bin/agent-project"
  else
    preflight_error agent-project "command not found" core \
      "re-run the dotfiles AI installer"
  fi
}

project_workflow_enabled() {
  if ! WORKFLOW_ENABLED="$(setting workflow.enabled 2>/dev/null)"; then
    preflight_error project-settings "configuration invalid" core \
      "fix .ai/project.json and run agent-project effective"
  fi

  [[ "$WORKFLOW_ENABLED" == true ]]
}

preflight_delivery() {
  if [[ -z "$INTEGRATION_MODE" ]]; then
    INTEGRATION_MODE="$(setting workflow.delivery.mode)"
  fi

  if [[ "$INTEGRATION_MODE" != localMerge ]]; then
    preflight_command gh workflow.delivery.mode:pullRequest \
      "install gh and ensure it is on PATH"

    if ! gh auth status >/dev/null 2>&1; then
      preflight_error gh-auth "authentication failed" workflow.delivery.mode:pullRequest \
        "run gh auth login"
    fi
  fi
}
