#!/usr/bin/env python3
"""Repair openpilot package links before launch imports.

The Python package is ``openpilot/`` as symlinks into this tree (``common ->
../common``, and the same for system, selfdrive, msgq, tinygrad). A checkout
or copy that stores those symlinks as plain text files imports as
``No module named 'openpilot.common'``. Real directories are left alone.
"""
from __future__ import annotations

import sys
from pathlib import Path


# rel path from the repo root -> symlink target
PACKAGE_LINKS = {
  "openpilot/common": "../common",
  "openpilot/selfdrive": "../selfdrive",
  "openpilot/starpilot": "../starpilot",
  "openpilot/system": "../system",
  "openpilot/third_party": "../third_party",
  "openpilot/tools": "../tools",
  "msgq": "msgq_repo/msgq",
  "tinygrad": "tinygrad_repo/tinygrad",
  "rednose": "rednose_repo/rednose",
  "opendbc": "opendbc_repo/opendbc",
  "cereal/car.capnp": "../opendbc_repo/opendbc/car/car.capnp",
}


def ensure_openpilot_package(root: Path) -> list[str]:
  """Recreate missing or text-file package links. Returns the paths repaired."""
  root = Path(root)
  repaired: list[str] = []
  for rel, target in PACKAGE_LINKS.items():
    dest = root / rel
    if dest.is_symlink():
      continue
    # A real directory or other non-file is an intentional checkout. Do not replace it.
    if dest.exists() and not dest.is_file():
      continue
    if not (dest.parent / target).exists():
      continue
    if dest.exists():
      dest.unlink()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.symlink_to(target)
    repaired.append(rel)
  return repaired


def main(argv: list[str]) -> int:
  root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parents[2]
  repaired = ensure_openpilot_package(root)
  if repaired:
    print("repaired openpilot package links: " + ", ".join(repaired))
  return 0


if __name__ == "__main__":
  raise SystemExit(main(sys.argv))
