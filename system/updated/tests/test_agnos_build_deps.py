import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
_SPEC = importlib.util.spec_from_file_location(
  "agnos_build_deps",
  ROOT / "system/hardware/tici/agnos_build_deps.py",
)
agnos_build_deps = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(agnos_build_deps)


def test_off_device_does_not_install(tmp_path, monkeypatch):
  calls = []
  monkeypatch.setattr(agnos_build_deps, "missing_modules", lambda names=None: ["zeromq"])
  monkeypatch.setattr(subprocess, "check_call", lambda cmd: calls.append(cmd))

  installed = agnos_build_deps.ensure_agnos_build_deps(str(tmp_path), agnos=False)

  assert installed == []
  assert calls == []


def test_device_installs_only_missing_wheels(tmp_path, monkeypatch):
  state = {"missing": ["zeromq", "libusb"]}
  target = str(tmp_path / ".agnos_build_deps")

  def missing(names=None):
    names = list(names or agnos_build_deps.AGNOS_BUILD_PACKAGES)
    return [name for name in names if name in state["missing"]]

  def runner(cmd):
    assert cmd[:5] == [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"]
    assert "--no-deps" in cmd
    assert cmd[cmd.index("--target") + 1] == target
    assert cmd[-2:] == ["comma-deps-zeromq", "comma-deps-libusb"]
    state["missing"] = []

  monkeypatch.setattr(agnos_build_deps, "missing_modules", missing)
  try:
    installed = agnos_build_deps.ensure_agnos_build_deps(str(tmp_path), agnos=True, runner=runner)
    assert installed == ["comma-deps-zeromq", "comma-deps-libusb"]
    assert target in sys.path
  finally:
    if target in sys.path:
      sys.path.remove(target)


def test_device_install_failure_names_the_missing_module(tmp_path, monkeypatch):
  monkeypatch.setattr(agnos_build_deps, "missing_modules", lambda names=None: ["zeromq"])
  target = str(tmp_path / ".agnos_build_deps")
  try:
    with pytest.raises(RuntimeError, match="comma-deps-zeromq"):
      agnos_build_deps.ensure_agnos_build_deps(str(tmp_path), agnos=True, runner=lambda _cmd: None)
  finally:
    if target in sys.path:
      sys.path.remove(target)
