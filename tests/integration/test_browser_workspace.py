"""Native containment semantics and resolved parent traversal."""

from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from . import browser_workspace
from .browser_workspace import is_isolated, isolated_browser_workspace


def test_native_containment() -> None:
    windows = PureWindowsPath("C:/Users/Research/AppData/Local/Temp")
    assert is_isolated(windows / "isolated" / "workspace", [windows])
    assert not is_isolated(PureWindowsPath("D:/isolated/workspace"), [windows])
    assert not is_isolated(PureWindowsPath(str(windows) + "-outside") / "workspace", [windows])
    assert not is_isolated(windows, [windows])
    assert is_isolated(PurePosixPath("/tmp/isolated/workspace"), [PurePosixPath("/tmp")])
    assert not is_isolated(PurePosixPath("/tmp-outside/workspace"), [PurePosixPath("/tmp")])


def test_runtime_rejects_traversal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    native = tmp_path / "native-temp"
    good = native / "checkout"
    outside = tmp_path / "outside"
    (good / "apps" / "web").mkdir(parents=True)
    (outside / "apps" / "web").mkdir(parents=True)
    monkeypatch.setattr(browser_workspace, "native_temp_roots", lambda: [native.resolve()])
    assert isolated_browser_workspace(str(good)) == good.resolve()
    with pytest.raises(ValueError, match="dedicated browser checkout"):
        isolated_browser_workspace(str(native / ".." / outside.name))
    alias = native / "linked"
    try:
        alias.symlink_to(outside, target_is_directory=True)
    except OSError:
        return  # Windows can require a separate privilege for symlink creation.
    with pytest.raises(ValueError, match="dedicated browser checkout"):
        isolated_browser_workspace(str(alias))
