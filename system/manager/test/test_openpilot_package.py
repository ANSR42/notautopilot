from pathlib import Path

from openpilot.system.manager.openpilot_package import ensure_openpilot_package


def test_text_file_symlink_is_repaired(tmp_path: Path):
  (tmp_path / "common").mkdir()
  (tmp_path / "common" / "params.py").write_text("x = 1\n")
  package = tmp_path / "openpilot"
  package.mkdir()
  # core.symlinks=false stores the link as the text "../common".
  (package / "common").write_text("../common\n")

  repaired = ensure_openpilot_package(tmp_path)

  assert "openpilot/common" in repaired
  assert (package / "common").is_symlink()
  assert (package / "common" / "params.py").read_text() == "x = 1\n"


def test_real_directory_is_not_replaced(tmp_path: Path):
  common = tmp_path / "openpilot" / "common"
  common.mkdir(parents=True)
  (common / "keep.py").write_text("keep\n")
  (tmp_path / "common").mkdir()

  repaired = ensure_openpilot_package(tmp_path)

  assert "openpilot/common" not in repaired
  assert (common / "keep.py").read_text() == "keep\n"
  assert not (tmp_path / "openpilot" / "common").is_symlink()
