# Self-Healing Config Watcher

A backend service that monitors a JSON config file for changes, validates them against a rule engine, and automatically rolls back to the last known-good config if something breaks — all exposed over a REST API.

## Features

- **File watcher** — detects config changes every 2 seconds
- **Validation engine** — checks types, required keys, value ranges, and allowed values
- **Auto-rollback** — restores the last good snapshot instantly on invalid changes
- **Snapshot history** — every good config is saved with a timestamp
- **REST API** — control and inspect the watcher over HTTP from any service

## Project Structure

```
config_watcher/
├── api.py            # FastAPI app — all HTTP endpoints
├── watcher.py        # Core file watcher loop (also runs standalone)
├── validator.py      # Validation rules engine
├── snapshot.py       # Snapshot save/restore logic
├── logger.py         # Logging setup (terminal + file)
├── requirements.txt  # Dependencies
├── config/
│   └── app_config.json   # The config file being watched
├── snapshots/            # Auto-created: timestamped good config backups
└── logs/                 # Auto-created: daily log files
```

## Setup

```bash
pip install -r requirements.txt
```

## Running

**As a REST API (recommended):**
```bash
uvicorn api:app --reload
```

**As a standalone watcher (no HTTP):**
```bash
python watcher.py
python watcher.py --config path/to/your_config.json
python watcher.py --list-snapshots
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Health check — returns 200 if running |
| `GET` | `/status` | Watcher state + active config |
| `GET` | `/snapshots` | List all saved snapshots |
| `GET` | `/snapshots/{index}` | Get contents of a specific snapshot |
| `POST` | `/rollback` | Manually trigger a rollback |
| `POST` | `/validate` | Validate a config payload without applying it |

Interactive docs available at `http://localhost:8000/docs` when running.

## Example API Usage

**Check status:**
```bash
curl http://localhost:8000/status
```

**Validate a config before deploying it:**
```bash
curl -X POST http://localhost:8000/validate \
  -H "Content-Type: application/json" \
  -d '{"config": {"app_name": "Test", "port": 99999}}'
```

**Manually roll back:**
```bash
curl -X POST http://localhost:8000/rollback
```

## How It Works

1. On startup, the API launches a background watcher thread.
2. The watcher polls the config file every 2 seconds for changes.
3. On change: validates the new config against the rules in `validator.py`.
4. **Valid** → saves a new snapshot, accepts the change.
5. **Invalid** → logs the errors, restores the last good snapshot automatically.
6. The API exposes all of this state and control over HTTP.

## Customizing Validation Rules

Edit `CONFIG_RULES` in `validator.py` to match your own config structure:

```python
CONFIG_RULES = {
    "app_name": {"type": str,  "required": True},
    "port":     {"type": int,  "required": True, "min": 1024, "max": 65535},
    "debug":    {"type": bool, "required": True},
}
```

## Extending the Project

- **SQLite snapshot store** — replace file-based snapshots with a database
- **YAML support** — use `pyyaml` to watch `.yaml` config files
- **Webhook alerts** — POST to a URL when a rollback happens
- **Auth** — add API key middleware to protect the endpoints
- **Watch multiple files** — extend the watcher to monitor a list of configs
