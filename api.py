"""
api.py
FastAPI layer for the Self-Healing Config Watcher.
Exposes the watcher's state and controls over HTTP so other services can interact with it.

Endpoints:
    GET  /status         — current config, watcher state, last change time
    GET  /snapshots      — list all saved snapshots
    GET  /snapshots/{n}  — retrieve the contents of a specific snapshot
    POST /rollback       — manually trigger a rollback to the last good snapshot
    POST /validate       — validate an arbitrary config payload without applying it
    GET  /health         — simple health check for load balancers / uptime monitors
"""

import json
import os
import threading
from datetime import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from logger import get_logger
from validator import validate
from snapshot import save_snapshot, restore_snapshot, list_snapshots, get_latest_snapshot, SNAPSHOT_DIR
from watcher import load_config, get_file_mtime, watch

# ── Config path ───────────────────────────────────────────────────────────────
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config", "app_config.json")

logger = get_logger("api")

# ── Shared watcher state (updated by the background thread) ───────────────────
watcher_state = {
    "running": False,
    "last_change": None,       # ISO timestamp of the last detected change
    "last_rollback": None,     # ISO timestamp of the last rollback
    "total_changes": 0,
    "total_rollbacks": 0,
}


# ── Background watcher thread ─────────────────────────────────────────────────
def run_watcher():
    """Runs the file watcher in a background thread, updating shared state."""
    import time

    POLL_INTERVAL = 2
    watcher_state["running"] = True
    logger.info(f"Background watcher started on: {CONFIG_PATH}")

    initial_config = load_config(CONFIG_PATH)
    if initial_config is None:
        logger.critical("Initial config unreadable — watcher thread exiting.")
        watcher_state["running"] = False
        return

    is_valid, errors, _ = validate(initial_config)
    if not is_valid:
        logger.critical(f"Initial config invalid: {errors} — watcher thread exiting.")
        watcher_state["running"] = False
        return

    save_snapshot(CONFIG_PATH)
    last_mtime = get_file_mtime(CONFIG_PATH)

    while True:
        time.sleep(POLL_INTERVAL)
        current_mtime = get_file_mtime(CONFIG_PATH)
        if current_mtime == last_mtime:
            continue

        watcher_state["last_change"] = datetime.now().isoformat()
        watcher_state["total_changes"] += 1
        last_mtime = current_mtime
        logger.info("Change detected via background watcher.")

        new_config = load_config(CONFIG_PATH)
        if new_config is None:
            logger.warning("Bad JSON detected — rolling back.")
            restore_snapshot(CONFIG_PATH)
            watcher_state["last_rollback"] = datetime.now().isoformat()
            watcher_state["total_rollbacks"] += 1
            last_mtime = get_file_mtime(CONFIG_PATH)
            continue

        is_valid, errors, warnings = validate(new_config)
        if not is_valid:
            logger.error(f"Invalid config: {errors} — rolling back.")
            restore_snapshot(CONFIG_PATH)
            watcher_state["last_rollback"] = datetime.now().isoformat()
            watcher_state["total_rollbacks"] += 1
            last_mtime = get_file_mtime(CONFIG_PATH)
        else:
            save_snapshot(CONFIG_PATH)
            logger.info("Config valid — snapshot saved.")


# ── App lifecycle ─────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start watcher in a background daemon thread when the API boots
    thread = threading.Thread(target=run_watcher, daemon=True)
    thread.start()
    logger.info("API started - watcher thread launched.")
    yield
    logger.info("API shutting down.")


app = FastAPI(
    title="Self-Healing Config Watcher API",
    description="Monitor, inspect, and control the config watcher over HTTP.",
    version="1.0.0",
    lifespan=lifespan,
)


# ── Request/response models ───────────────────────────────────────────────────
class ValidateRequest(BaseModel):
    config: dict


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/health", tags=["System"])
def health_check():
    """Simple health check — returns 200 if the API is running."""
    return {"status": "ok"}


@app.get("/status", tags=["Watcher"])
def get_status():
    """
    Returns the current state of the watcher and the active config.
    """
    current_config = load_config(CONFIG_PATH)
    snapshots = list_snapshots()

    return {
        "watcher": {
            "running": watcher_state["running"],
            "config_path": CONFIG_PATH,
            "last_change": watcher_state["last_change"],
            "last_rollback": watcher_state["last_rollback"],
            "total_changes_detected": watcher_state["total_changes"],
            "total_rollbacks": watcher_state["total_rollbacks"],
        },
        "active_config": current_config,
        "snapshot_count": len(snapshots),
    }


@app.get("/snapshots", tags=["Snapshots"])
def get_snapshots():
    """
    Lists all saved snapshots, newest last.
    """
    snaps = list_snapshots()
    return {
        "count": len(snaps),
        "snapshots": snaps,
    }


@app.get("/snapshots/{index}", tags=["Snapshots"])
def get_snapshot(index: int):
    """
    Returns the contents of a specific snapshot by index (0 = oldest, -1 not supported, use count-1).
    """
    snaps = list_snapshots()
    if not snaps:
        raise HTTPException(status_code=404, detail="No snapshots found.")
    if index < 0 or index >= len(snaps):
        raise HTTPException(status_code=404, detail=f"Snapshot index {index} out of range (0–{len(snaps)-1}).")

    snapshot_path = os.path.join(SNAPSHOT_DIR, snaps[index])
    with open(snapshot_path) as f:
        contents = json.load(f)

    return {
        "filename": snaps[index],
        "index": index,
        "contents": contents,
    }


@app.post("/rollback", tags=["Watcher"])
def manual_rollback():
    """
    Manually triggers a rollback to the last known-good snapshot.
    Useful if you want to force a revert without waiting for the watcher.
    """
    latest = get_latest_snapshot()
    if not latest:
        raise HTTPException(status_code=404, detail="No snapshots available to roll back to.")

    success = restore_snapshot(CONFIG_PATH)
    if not success:
        raise HTTPException(status_code=500, detail="Rollback failed — could not restore snapshot.")

    watcher_state["last_rollback"] = datetime.now().isoformat()
    watcher_state["total_rollbacks"] += 1
    logger.info("Manual rollback triggered via API.")

    restored_config = load_config(CONFIG_PATH)
    return {
        "message": "Rollback successful.",
        "restored_from": os.path.basename(latest),
        "active_config": restored_config,
    }


@app.post("/validate", tags=["Watcher"])
def validate_config(body: ValidateRequest):
    """
    Validates an arbitrary config payload against the rules without applying it.
    Useful for testing a config before deploying it.
    """
    is_valid, errors, warnings = validate(body.config)
    return {
        "valid": is_valid,
        "errors": errors,
        "warnings": warnings,
    }
