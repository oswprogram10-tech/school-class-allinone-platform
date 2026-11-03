"""Canonical EduWorld model authoring destination inside the deployable game."""
from pathlib import Path

GAME_ASSETS = Path(r"C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration\experiments\eduworld-3d-prototype\assets")
ASSET_LIBRARY = GAME_ASSETS / "library"

def collection(name):
    """Return a named collection directory under the packageable asset library."""
    if not name or Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError("Collection name must stay within the EduWorld asset library")
    result=(ASSET_LIBRARY/name).resolve()
    result.relative_to(ASSET_LIBRARY.resolve())
    return result
