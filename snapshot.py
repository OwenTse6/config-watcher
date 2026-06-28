"""
snapshot.py
Handles saving and restoring config snapshots.
Snapshots are stored as timestamped JSON files in the /snapshots folder.
"""

import json
import shutil
import os
from datetime import datetime


SNAPSHOT_DIR = os.path.join(os.path.dirname(__file__), "snapshots")


def save_snapshot(config_path: str) -> str:
    """
    Copies the current config file into the snapshots folder with a timestamp.
    Returns the path to the new snapshot.
    """
    os.makedirs(SNAPSHOT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"snapshot_{timestamp}.json"
    snapshot_path = os.path.join(SNAPSHOT_DIR, filename)
    shutil.copy2(config_path, snapshot_path)
    return snapshot_path


def get_latest_snapshot() -> str | None:
    """
    Returns the path to the most recent snapshot, or None if no snapshots exist.
    """
    if not os.path.exists(SNAPSHOT_DIR):
        return None

    snapshots = sorted([
        f for f in os.listdir(SNAPSHOT_DIR) if f.endswith(".json")
    ])

    if not snapshots:
        return None

    return os.path.join(SNAPSHOT_DIR, snapshots[-1])


def restore_snapshot(config_path: str) -> bool:
    """
    Restores the latest snapshot back to the config file.
    Returns True if successful, False if no snapshot was found.
    """
    latest = get_latest_snapshot()
    if not latest:
        return False

    shutil.copy2(latest, config_path)
    return True


def list_snapshots() -> list[str]:
    """Returns a list of all snapshot filenames, newest last."""
    if not os.path.exists(SNAPSHOT_DIR):
        return []
    return sorted([f for f in os.listdir(SNAPSHOT_DIR) if f.endswith(".json")])
