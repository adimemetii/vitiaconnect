"""Backward-compatible entry point for the idempotent migration script.

Use ``python db/migrate.py`` directly for new deployments.  Keeping this
wrapper avoids a second database driver/configuration with unsafe defaults.
"""

from pathlib import Path
import runpy


if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).with_name("db") / "migrate.py"), run_name="__main__")
