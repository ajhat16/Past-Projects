import json
import os

_config = None

REQUIRED_KEYS = {"vault_root", "excluded_dirs", "schema"}
REQUIRED_SCHEMA_KEYS = {"required_fields", "types", "statuses", "domains"}


def get_config() -> dict:
    """Load config.json once. VAULT_MCP_CONFIG overrides the default location (used by tests)."""
    global _config
    if _config is not None:
        return _config

    config_path = os.environ.get("VAULT_MCP_CONFIG") or os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "config.json")
    )
    if not os.path.exists(config_path):
        raise FileNotFoundError("config.json not found at " + config_path)

    with open(config_path, "r", encoding="utf-8") as f:
        try:
            raw = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError("config.json is malformed: " + str(e)) from e

    missing = REQUIRED_KEYS - raw.keys()
    if missing:
        raise KeyError("config.json is missing required keys: " + ", ".join(sorted(missing)))
    missing = REQUIRED_SCHEMA_KEYS - raw["schema"].keys()
    if missing:
        raise KeyError("config.json schema is missing keys: " + ", ".join(sorted(missing)))

    root = raw["vault_root"]
    if not os.path.isabs(root):
        root = os.path.abspath(os.path.join(os.path.dirname(config_path), root))
    raw["vault_root"] = root

    _config = raw
    return _config


def reset_config() -> None:
    global _config
    _config = None
