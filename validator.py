"""
validator.py
Defines validation rules for the config file.
Add or modify rules here to match your own config structure.
"""

# Each rule is: key -> { "type": expected_type, "required": bool, "min": optional, "max": optional }
CONFIG_RULES = {
    "app_name":       {"type": str,  "required": True},
    "port":           {"type": int,  "required": True, "min": 1024, "max": 65535},
    "debug":          {"type": bool, "required": True},
    "max_connections":{"type": int,  "required": True, "min": 1, "max": 10000},
    "db_host":        {"type": str,  "required": True},
    "db_port":        {"type": int,  "required": True, "min": 1, "max": 65535},
    "log_level":      {"type": str,  "required": True, "allowed": ["DEBUG", "INFO", "WARNING", "ERROR"]},
}


def validate(config: dict) -> tuple[bool, list[str]]:
    """
    Validates a config dict against CONFIG_RULES.
    Returns (is_valid, list_of_error_messages).
    """
    errors = []

    for key, rule in CONFIG_RULES.items():
        # Check required keys
        if key not in config:
            if rule.get("required"):
                errors.append(f"Missing required key: '{key}'")
            continue

        value = config[key]

        # Check type
        expected_type = rule["type"]
        # bool is a subclass of int in Python, so check bool first
        if expected_type == bool:
            if not isinstance(value, bool):
                errors.append(f"'{key}' must be a boolean, got {type(value).__name__}")
                continue
        elif not isinstance(value, expected_type):
            errors.append(f"'{key}' must be {expected_type.__name__}, got {type(value).__name__}")
            continue

        # Check min/max for numbers
        if "min" in rule and value < rule["min"]:
            errors.append(f"'{key}' must be >= {rule['min']}, got {value}")
        if "max" in rule and value > rule["max"]:
            errors.append(f"'{key}' must be <= {rule['max']}, got {value}")

        # Check allowed values
        if "allowed" in rule and value not in rule["allowed"]:
            errors.append(f"'{key}' must be one of {rule['allowed']}, got '{value}'")

    # Warn about unknown keys (not an error, just a heads-up)
    for key in config:
        if key not in CONFIG_RULES:
            errors.append(f"Unknown key '{key}' — not in rules (ignored but flagged)")

    is_valid = all("Unknown key" in e or not e for e in errors) if errors else True
    # Separate real errors from warnings
    real_errors = [e for e in errors if "Unknown key" not in e]
    warnings    = [e for e in errors if "Unknown key" in e]

    return (len(real_errors) == 0), real_errors, warnings
