"""
watcher.py
The core of the self-healing config watcher.
Monitors a config file for changes, validates them, and rolls back if invalid.

Usage:
    python watcher.py
    python watcher.py --config path/to/your_config.json
"""

import json
import time
import os
import argparse
from logger import get_logger
from validator import validate
from snapshot import save_snapshot, restore_snapshot, list_snapshots

# How often to check the file for changes (in seconds)
POLL_INTERVAL = 2

logger = get_logger()


def load_config(config_path: str) -> dict | None:
    """Reads and parses the JSON config file. Returns None if it fails."""
    try:
        with open(config_path, "r") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        logger.error(f"Config file has invalid JSON: {e}")
        return None
    except FileNotFoundError:
        logger.error(f"Config file not found: {config_path}")
        return None


def get_file_mtime(path: str) -> float:
    """Returns the last-modified timestamp of a file."""
    return os.path.getmtime(path)


def watch(config_path: str):
    logger.info(f"Starting config watcher on: {config_path}")
    logger.info(f"Polling every {POLL_INTERVAL} seconds. Press Ctrl+C to stop.\n")

    # Load and validate the initial config on startup
    initial_config = load_config(config_path)
    if initial_config is None:
        logger.critical("Initial config is unreadable. Fix it before starting the watcher.")
        return

    is_valid, errors, warnings = validate(initial_config)
    if not is_valid:
        logger.critical(f"Initial config is invalid: {errors}")
        logger.critical("Fix your config before starting the watcher.")
        return

    # Save the first known-good snapshot
    snap = save_snapshot(config_path)
    logger.info(f"Initial good config snapshot saved: {snap}")

    last_mtime = get_file_mtime(config_path)

    try:
        while True:
            time.sleep(POLL_INTERVAL)

            current_mtime = get_file_mtime(config_path)

            # No change — keep waiting
            if current_mtime == last_mtime:
                continue

            logger.info("Change detected in config file — checking...")
            last_mtime = current_mtime

            # Try to load the new config
            new_config = load_config(config_path)
            if new_config is None:
                logger.warning("Could not parse new config (bad JSON). Rolling back...")
                _rollback(config_path)
                last_mtime = get_file_mtime(config_path)
                continue

            # Validate the new config
            is_valid, errors, warnings = validate(new_config)

            if warnings:
                for w in warnings:
                    logger.warning(f"Config warning: {w}")

            if not is_valid:
                logger.error("New config failed validation:")
                for err in errors:
                    logger.error(f"  - {err}")
                logger.warning("Rolling back to last known-good config...")
                _rollback(config_path)
                last_mtime = get_file_mtime(config_path)
            else:
                snap = save_snapshot(config_path)
                logger.info(f"Config is valid. New snapshot saved: {snap}")
                logger.info(f"Active config updated successfully.")

    except KeyboardInterrupt:
        logger.info("Watcher stopped by user.")


def _rollback(config_path: str):
    """Restores the last good snapshot and logs the result."""
    success = restore_snapshot(config_path)
    if success:
        logger.info("Rollback successful. Last good config restored.")
    else:
        logger.critical("Rollback FAILED — no snapshots found. Manual fix required.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Self-Healing Config Watcher")
    parser.add_argument(
        "--config",
        default=os.path.join(os.path.dirname(__file__), "config", "app_config.json"),
        help="Path to the config file to watch"
    )
    parser.add_argument(
        "--list-snapshots",
        action="store_true",
        help="List all saved snapshots and exit"
    )
    args = parser.parse_args()

    if args.list_snapshots:
        snaps = list_snapshots()
        if snaps:
            print("Saved snapshots (oldest → newest):")
            for s in snaps:
                print(f"  {s}")
        else:
            print("No snapshots saved yet.")
    else:
        watch(args.config)
