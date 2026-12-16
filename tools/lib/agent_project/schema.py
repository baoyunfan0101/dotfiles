import json
from copy import deepcopy

from . import fail


SCHEMA_VERSION = 1

SETTING_SPECS = {
    "schemaVersion": {"type": int, "default": SCHEMA_VERSION,
                      "description": "Project settings schema version.", "configurable": False},
    "workflow.enabled": {"type": bool, "default": False,
                         "description": "Whether this repository uses git-workflow."},
    "workflow.backup.mode": {"type": str, "default": "all",
                             "values": {"none", "tracked", "untracked", "all"},
                             "description": "Which local changes to back up before preparation."},
    "workflow.backup.method": {"type": str, "default": "stash",
                               "values": {"stash", "commit"},
                               "description": "How selected local changes are protected."},
    "workflow.sync.mode": {"type": str, "default": "update",
                           "values": {"none", "fetch", "update"},
                           "description": "Synchronization performed before workflow operations."},
    "workflow.sync.updateMethod": {"type": str, "default": "ffOnly",
                                   "values": {"ffOnly", "rebase", "merge"},
                                   "description": "How an upstream update is applied."},
    "workflow.branch.mode": {"type": str, "default": "fromBase",
                             "values": {"fromBase", "fromAnyBranch", "directCommit"},
                             "description": "Allowed sources for new branches and targets for ordinary commits."},
    "workflow.branch.bases": {"type": list, "default": ["main"],
                              "description": "Base branches shared by preparation, commits, and delivery.",
                              "constraints": ["unique non-empty strings"]},
    "workflow.commit.mode": {"type": str, "default": "autoCommitAndPush",
                             "values": {"manual", "autoCommit", "autoCommitAndPush"},
                             "description": "Policy for ordinary workflow commits and post-commit pushes."},
    "workflow.delivery.mode": {"type": str, "default": "localMerge",
                               "values": {"localMerge", "pullRequest", "pullRequestAndMerge"},
                               "description": "Deliver by local merge, PR submission, or PR submission and merge."},
    "workflow.delivery.mergeMethod": {"type": str, "default": "mergeCommit",
                                      "values": {"squash", "mergeCommit"},
                                      "description": "How to integrate the working branch when merging."},
    "workflow.delivery.deleteBranchAfterMerge": {
        "type": bool, "default": False,
        "description": "Whether to delete local and remote working branches after a successful merge.",
    },
}

LEGACY_PATHS = {
    "workflow.enabled": "workflow.enabled",
    "git.backup.mode": "workflow.backup.mode",
    "git.backup.method": "workflow.backup.method",
    "git.sync.mode": "workflow.sync.mode",
    "git.sync.updateMethod": "workflow.sync.updateMethod",
    "git.branch.baseBranches": "workflow.branch.bases",
    "git.commit.mode": "workflow.commit.mode",
    "git.integration.mode": "workflow.delivery.mode",
    "git.integration.mergeMethod": "workflow.delivery.mergeMethod",
    "git.branch.deleteAfterIntegration": "workflow.delivery.deleteBranchAfterMerge",
}


def nested_specs(field):
    result = {}
    for path, spec in SETTING_SPECS.items():
        current = result
        keys = path.split(".")
        for key in keys[:-1]:
            current = current.setdefault(key, {})
        current[keys[-1]] = deepcopy(spec[field]) if field == "default" else spec[field]
    return result

DEFAULT_SETTINGS = nested_specs("default")

SCHEMA = nested_specs("type")

ALLOWED_VALUES = {path: spec["values"] for path, spec in SETTING_SPECS.items()
                  if "values" in spec}

SCHEMA_TYPE_NAMES = {
    bool: "boolean",
    int: "integer",
    str: "string",
    list: "list[string]",
}

NON_CONFIGURABLE_PATHS = {path for path, spec in SETTING_SPECS.items()
                          if not spec.get("configurable", True)}


def validate_structure(value, schema, path=""):
    if not isinstance(value, dict):
        fail(f"{path or 'root'} must be an object")

    unknown_keys = set(value) - set(schema)

    if unknown_keys:
        key = sorted(unknown_keys)[0]
        full_path = f"{path}.{key}" if path else key
        fail(f"unknown setting: {full_path}")

    for key in schema:
        if key not in value:
            if not path and key == "schemaVersion":
                fail("schemaVersion is required")
            full_path = f"{path}.{key}" if path else key
            fail(f"missing setting: {full_path}")

    for key, item in value.items():
        expected = schema[key]
        current_path = f"{path}.{key}" if path else key

        if isinstance(expected, dict):
            validate_structure(item, expected, current_path)
        elif type(item) is not expected:
            fail(f"{current_path} has an invalid type")


def schema_type(path):
    value = SCHEMA

    for key in path.split("."):
        if not isinstance(value, dict) or key not in value:
            fail(f"unknown setting: {path}")
        value = value[key]

    if isinstance(value, dict):
        fail(f"setting path must identify a value: {path}")

    return value


def leaf_paths(schema, prefix=""):
    for key, value in schema.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            yield from leaf_paths(value, path)
        else:
            yield path


def configurable_paths():
    return tuple(path for path in leaf_paths(SCHEMA)
                 if path not in NON_CONFIGURABLE_PATHS)


def configurable_type(path):
    if path not in configurable_paths():
        fail(f"unknown setting: {path}")
    return schema_type(path)


def schema_entry(path):
    expected = configurable_type(path)
    entry = {
        "type": SCHEMA_TYPE_NAMES[expected],
        "default": get_value(DEFAULT_SETTINGS, path),
    }

    if path in ALLOWED_VALUES:
        entry["type"] = "enum"
        entry["values"] = sorted(ALLOWED_VALUES[path])

    entry["description"] = SETTING_SPECS[path]["description"]
    if "constraints" in SETTING_SPECS[path]:
        entry["constraints"] = SETTING_SPECS[path]["constraints"]
    return entry


def project_schema(path=None):
    if path is not None:
        return schema_entry(path)
    return {setting_path: schema_entry(setting_path)
            for setting_path in configurable_paths()}


def get_value(settings, path):
    value = settings

    for key in path.split("."):
        if not isinstance(value, dict) or key not in value:
            fail(f"unknown setting: {path}")
        value = value[key]

    return value


def validate_values(settings):
    if settings["schemaVersion"] != SCHEMA_VERSION:
        fail(f"unsupported schemaVersion: {settings['schemaVersion']}")

    for path, allowed_values in ALLOWED_VALUES.items():
        value = get_value(settings, path)

        if value not in allowed_values:
            allowed = ", ".join(sorted(allowed_values))
            fail(f"{path} must be one of: {allowed}")

    base_branches = get_value(settings, "workflow.branch.bases")

    if not all(isinstance(branch, str) and branch for branch in base_branches):
        fail("workflow.branch.bases must contain non-empty strings")

    if len(base_branches) != len(set(base_branches)):
        fail("workflow.branch.bases must not contain duplicates")


def parse_value(path, raw_value):
    expected = configurable_type(path)

    if expected is str:
        value = raw_value
    elif expected is bool:
        if raw_value == "true":
            value = True
        elif raw_value == "false":
            value = False
        else:
            fail(f"{path} must be true or false")
    elif expected is int:
        try:
            value = int(raw_value)
        except ValueError:
            fail(f"{path} must be an integer")
    else:
        try:
            value = json.loads(raw_value)
        except json.JSONDecodeError as error:
            fail(f"{path} must be valid JSON: {error.msg}")
        if not isinstance(value, expected):
            fail(f"{path} has an invalid type")

    return value


def set_setting(settings, path, value):
    keys = path.split(".")
    current = settings

    for key in keys[:-1]:
        current = current.setdefault(key, {})
        if not isinstance(current, dict):
            fail(f"cannot set nested value under {key}")

    current[keys[-1]] = value


def reset_to_default(settings, path):
    default = deepcopy(get_value(DEFAULT_SETTINGS, path))
    changed = get_value(settings, path) != default
    set_setting(settings, path, default)
    return changed


def migrate_settings(settings):
    """Convert a complete legacy schema 1 document without changing its values."""
    if not isinstance(settings, dict):
        return settings
    if "git" not in settings:
        workflow = settings.get("workflow")
        delivery = workflow.get("delivery") if isinstance(workflow, dict) else None
        if isinstance(delivery, dict) and "deleteAfterIntegration" in delivery:
            if "deleteBranchAfterMerge" in delivery:
                fail("use only workflow.delivery.deleteBranchAfterMerge")
            settings = deepcopy(settings)
            settings["workflow"]["delivery"]["deleteBranchAfterMerge"] = (
                settings["workflow"]["delivery"].pop("deleteAfterIntegration"))
        return settings

    legacy_schema = {"schemaVersion": int}
    for old_path, new_path in LEGACY_PATHS.items():
        set_setting(legacy_schema, old_path, schema_type(new_path))
    validate_structure(settings, legacy_schema)

    migrated = deepcopy(DEFAULT_SETTINGS)
    migrated["schemaVersion"] = settings["schemaVersion"]
    # Legacy projects always prepared independent work from a configured base.
    set_setting(migrated, "workflow.branch.mode", "fromBase")
    for old_path, new_path in LEGACY_PATHS.items():
        set_setting(migrated, new_path, get_value(settings, old_path))
    return migrated
