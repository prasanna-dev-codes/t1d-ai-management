"""Contain browser build writes in a dedicated checkout under native temporary storage."""

import os
import tempfile
from collections.abc import Iterable
from pathlib import Path, PurePath


def is_isolated(path: PurePath, roots: Iterable[PurePath]) -> bool:
    return any(path != root and path.is_relative_to(root) for root in roots)


def native_temp_roots() -> list[Path]:
    roots = [Path(tempfile.gettempdir()).resolve(strict=True)]
    if os.name == "posix":
        roots.append(Path("/tmp").resolve(strict=True))
    return roots


def isolated_browser_workspace(value: str) -> Path:
    workspace = Path(value).resolve(strict=True)
    if not is_isolated(workspace, native_temp_roots()) or not (workspace / "apps" / "web").is_dir():
        raise ValueError("Use a dedicated browser checkout below native temporary storage")
    return workspace
