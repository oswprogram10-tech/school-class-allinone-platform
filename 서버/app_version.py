"""Application release identity, separate from assessment database schema versions."""
import json
from pathlib import Path
RELEASE = json.loads((Path(__file__).resolve().parents[1] / "version.json").read_text(encoding="utf-8"))
VERSION = RELEASE["version"]

