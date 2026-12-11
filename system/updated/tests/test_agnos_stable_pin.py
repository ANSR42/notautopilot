import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[3]
STABLE_PIN = "20.8.3"
# SHA-256 of the raw system partition in StarPilotHQ/StarPilot 8809f9f agnos.json (AGNOS 20.8.3).
STABLE_SYSTEM_RAW_HASH = "29ef9f2f3d3501858a56dfdfa8aa2d55a8df9a0f5447f30b99d657f00c2e9bc1"


def launch_env(tmp_path, installed):
  version_file = tmp_path / "VERSION"
  if installed is not None:
    version_file.write_text(f"{installed}\n")
  out = subprocess.check_output(
    ["bash", "-c", 'unset AGNOS_VERSION AGNOS_ACCEPTED_VERSIONS; source launch_env.sh; printf "%s\\n%s\\n" "$AGNOS_VERSION" "$AGNOS_ACCEPTED_VERSIONS"'],
    cwd=ROOT, env={"PATH": "/usr/bin:/bin", "AGNOS_VERSION_FILE": str(version_file)}, text=True)
  pinned, accepted = out.splitlines()
  return pinned, accepted.split()


@pytest.mark.parametrize("installed", ["19.8.1", "19.9", "20.2.1", "20.5.2", "20.5.5", "20.6.1", "20.8", "20.8.3", "20.7", "21.0", "20.2-starpilot.1"])
def test_installed_agnos_is_accepted_so_no_flash_runs(tmp_path, installed):
  pinned, accepted = launch_env(tmp_path, installed)
  assert pinned == STABLE_PIN
  assert installed in accepted


def test_pin_is_accepted_without_a_version_file(tmp_path):
  pinned, accepted = launch_env(tmp_path, None)
  assert pinned in accepted


def test_older_agnos_19_is_not_silently_added(tmp_path):
  _, accepted = launch_env(tmp_path, "19.1")
  assert "19.1" not in accepted


def test_manifest_matches_the_pinned_stable_image():
  manifest = json.loads((ROOT / "system/hardware/tici/agnos.json").read_text())
  names = [p["name"] for p in manifest]
  assert names == ["xbl", "xbl_config", "abl", "aop", "devcfg", "boot", "system"]
  system = next(p for p in manifest if p["name"] == "system")
  assert system["hash_raw"] == STABLE_SYSTEM_RAW_HASH
