"""Fetch managed C/C++ deps that AGNOS 20.8.3 does not always install.

StarPilot 7.1 (8809f9f) builds its AGNOS 20.8.3 image from a lockfile that
installs comma-deps-ffmpeg, comma-deps-zstd, and comma-deps-capnproto, and
installs comma-deps-eigen only through the rednose extra. It does not install
comma-deps-zeromq: that tree no longer links libzmq. comma-deps-libusb is a
tools extra. notautopilot still compiles against all of them.

The system venv lives on the read-only system partition. Missing wheels are
installed into <repo>/.agnos_build_deps and imported from there. This never
writes /data/media and never uninstalls or replaces the installed AGNOS image.
Off-device builds keep using distro libraries when the modules are absent.
"""
import importlib
import importlib.util
import os
import subprocess
import sys

# Modules scons imports, and the wheel that provides each one.
AGNOS_BUILD_PACKAGES = {
  "zeromq": "comma-deps-zeromq",
  "eigen": "comma-deps-eigen",
  "libusb": "comma-deps-libusb",
  "zstd": "comma-deps-zstd",
  "capnproto": "comma-deps-capnproto",
  "ffmpeg": "comma-deps-ffmpeg",
}

DEPS_DIRNAME = ".agnos_build_deps"


def deps_dir(repo_root: str) -> str:
  return os.path.join(repo_root, DEPS_DIRNAME)


def missing_modules(names=None) -> list[str]:
  missing = []
  for name in names or AGNOS_BUILD_PACKAGES:
    try:
      importlib.import_module(name)
    except ModuleNotFoundError:
      missing.append(name)
  return missing


def ensure_agnos_build_deps(repo_root: str, agnos: bool, runner=None) -> list[str]:
  """Put missing AGNOS build modules on sys.path. Returns wheels installed."""
  target = deps_dir(repo_root)
  if os.path.isdir(target) and target not in sys.path:
    sys.path.insert(0, target)

  if not agnos:
    return []

  missing = missing_modules()
  if not missing:
    return []

  os.makedirs(target, exist_ok=True)
  wheels = [AGNOS_BUILD_PACKAGES[name] for name in missing]
  if importlib.util.find_spec("pip") is not None:
    cmd = [
      sys.executable, "-m", "pip", "install",
      "--disable-pip-version-check",
      "--no-deps",
      "--target", target,
      *wheels,
    ]
  else:
    # AGNOS images built with uv do not always seed pip.
    cmd = ["uv", "pip", "install", "--python", sys.executable, "--no-deps", "--target", target, *wheels]
  (runner or subprocess.check_call)(cmd)
  importlib.invalidate_caches()
  if target not in sys.path:
    sys.path.insert(0, target)
  still_missing = missing_modules(missing)
  if still_missing:
    raise RuntimeError(
      "AGNOS build dependencies still missing after install: "
      + ", ".join(AGNOS_BUILD_PACKAGES[name] for name in still_missing)
    )
  return wheels
