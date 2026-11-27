"""Check that the project is set up correctly.

Run from the project's root folder:
    python scripts\\check_config.py        (Windows)
    python scripts/check_config.py         (macOS / Linux)

Exit code 0 means everything is fine. Exit code 1 means there are problems.
Output is plain ASCII so it displays correctly in any Windows terminal.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

# Make "import greenhouse" work without installing the project: add <root>/src
# to Python's search path. The root is the folder above this scripts folder.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from greenhouse.common.errors import ConfigError  # noqa: E402
from greenhouse.common.settings import load_settings  # noqa: E402


def main() -> int:
    print("Checking Smart Greenhouse AI configuration...")
    print()
    try:
        settings = load_settings(PROJECT_ROOT)
    except ConfigError as error:
        print("[PROBLEM]", error)
        print()
        print("Fix the items above, then run this check again.")
        return 1

    logging.basicConfig(level=settings.app.log_level)  # applies the configured log level

    print("[OK] Configuration loaded and valid.")
    print()
    print("General")
    print(f"  Project root : {settings.paths.project_root}")
    print(f"  App name     : {settings.app.name}")
    print(f"  Timezone     : {settings.app.timezone}")
    print(f"  Log level    : {settings.app.log_level}")
    print(f"  Data folder  : {settings.paths.data_dir} (created later, in Step 4)")
    print(f"  Database file: {settings.paths.database_file} (created later, in Step 4)")
    print()
    print("ThingSpeak (values are not shown)")
    print("  Channel ID   : set")
    if settings.thingspeak.read_api_key is None:
        print("  Read API key : not set (fine ONLY if the channel is public - PENDING)")
    else:
        print("  Read API key : set (hidden)")
    print()
    mapping = settings.mapping
    print(f"Sensor mapping (version {mapping.mapping_version})")
    print(f"  Upload interval (seconds): {mapping.upload_interval_seconds}")
    for name, item in mapping.fields.items():
        print(f"  {name:<18} status = {item.status}")
    for name in mapping.absent_fields():
        print(f"  {name:<18} no entry (treated as empty)")
    print()
    if mapping.is_fully_pending():
        print("[OK] All sensor mappings are still 'pending' - correct for Step 1.")
    else:
        print("[INFO] Some mapping details are no longer 'pending'. That is fine once")
        print("       the hardware team has confirmed them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
