"""Park-offroad: gear decoding, the stopped Park hold, and a clean return to Drive or Reverse.

The device goes offroad only when parkd publishes PARKED. Drive and Reverse never publish it,
and a moving car does not either.
"""
from types import SimpleNamespace

from cereal import car

from openpilot.selfdrive.car import park_offroad as po
from openpilot.selfdrive.ui.tripstats.recorder import MOVING_V


def cp_bytes(brand="tesla"):
  return car.CarParams.new_message(brand=brand).to_bytes()


class Params:
  def __init__(self, values):
    self.d = dict(values)

  def get(self, key, return_default=False, **_kwargs):
    return self.d.get(key)

  def get_bool(self, key, default=False):
    return bool(self.d.get(key, default))

  def put(self, key, value):
    self.d[key] = value


def frame_118(gear, counter=0):
  dat = bytearray(8)
  dat[1] = counter & 0xF
  dat[2] = (gear & 7) << 5
  dat[0] = (0x18 + 0x01 + sum(dat[1:])) & 0xFF
  return (0x118, 0, bytes(dat))


def run(ctrl, t0, seconds, gear, ignition=True, engaged=False, stopped=True, dt=0.05, cam_stopped=True):
  t, flip, start = t0, None, ctrl.parked
  while t < t0 + seconds - 1e-9:
    frames = [frame_118(gear)] if gear is not None else []
    g, ap = po.sample(frames)
    parked = ctrl.update(t, g, ignition, engaged, ap, cam_stopped=cam_stopped, stopped=stopped)
    if flip is None and parked != start:
      flip = t - t0
    t += dt
  return t, ctrl.parked, flip


def drive_then_park(ctrl, t=0.0):
  t, _, _ = run(ctrl, t, 1.0, po.GEAR_P, stopped=True)
  t, _, _ = run(ctrl, t, 5.0, po.GEAR_D, stopped=False)
  return t


def test_speed_gate_refuses_a_stale_or_moving_reading():
  assert po.speed_allows_park(0.0, True, False)
  assert po.speed_allows_park(MOVING_V, True, False)
  assert not po.speed_allows_park(MOVING_V + 0.01, True, False)
  assert not po.speed_allows_park(None, False, False)
  assert po.speed_allows_park(None, False, True)


def test_cold_start_in_park_stays_onroad():
  ctrl = po.ParkOffroad()
  _, parked, _ = run(ctrl, 0.0, 30.0, po.GEAR_P, stopped=True)
  assert not parked and not ctrl.armed and ctrl.state == po.NONE


def test_park_held_while_stopped_goes_offroad():
  ctrl = po.ParkOffroad()
  t = drive_then_park(ctrl)
  t, parked, _ = run(ctrl, t, 2.9, po.GEAR_P, stopped=True)
  assert not parked and ctrl.state == po.PARKING
  _, parked, _ = run(ctrl, t, 0.3, po.GEAR_P, stopped=True)
  assert parked and ctrl.state == po.PARKED


def test_moving_in_park_never_goes_offroad():
  ctrl = po.ParkOffroad()
  t = drive_then_park(ctrl)
  _, parked, _ = run(ctrl, t, 30.0, po.GEAR_P, stopped=False)
  assert not parked and ctrl.state == po.NONE


def test_drive_and_reverse_never_go_offroad_even_when_stopped():
  for gear in (po.GEAR_D, po.GEAR_R):
    ctrl = po.ParkOffroad()
    _, parked, _ = run(ctrl, 0.0, 20.0, gear, stopped=True)
    assert not parked and ctrl.state == po.NONE


def test_engaged_in_park_does_not_go_offroad():
  ctrl = po.ParkOffroad()
  t = drive_then_park(ctrl)
  _, parked, _ = run(ctrl, t, 10.0, po.GEAR_P, engaged=True, stopped=True)
  assert not parked


def test_drive_or_reverse_clears_the_latch():
  for gear in (po.GEAR_D, po.GEAR_R):
    ctrl = po.ParkOffroad()
    t = drive_then_park(ctrl)
    t, parked, _ = run(ctrl, t, po.PARK_HOLD_S + po.MIN_OFFROAD_S + 0.3, po.GEAR_P, stopped=True)
    assert parked
    _, parked, flip = run(ctrl, t, 1.0, gear, stopped=False)
    assert not parked and ctrl.state == po.NONE
    assert flip is not None and flip <= 0.2


def test_neutral_stays_offroad_until_drive_or_reverse():
  ctrl = po.ParkOffroad()
  t = drive_then_park(ctrl)
  t, parked, _ = run(ctrl, t, 4.0, po.GEAR_P, stopped=True)
  assert parked
  t, parked, _ = run(ctrl, t, 3.0, po.GEAR_N, stopped=True)
  assert parked
  _, parked, _ = run(ctrl, t, 0.3, po.GEAR_D, stopped=False)
  assert not parked


def test_not_parked_hook_is_tesla_toggle_and_parked_only():
  params = Params({})
  assert po.not_parked(params)
  params.d.update(ParkOffroad=True, ParkOffroadState=po.PARKED, CarParams=cp_bytes())
  assert not po.not_parked(params)
  params.d["ParkOffroadState"] = po.PARKING
  assert po.not_parked(params)
  params.d.update(ParkOffroadState=po.PARKED, ParkOffroad=False)
  assert po.not_parked(params)
  params.d.update(ParkOffroad=True, CarParams=cp_bytes("toyota"))
  assert po.not_parked(params)
  assert po.should_run(False, Params({"ParkOffroad": True}), SimpleNamespace(brand="tesla"))
  assert not po.should_run(True, Params({"ParkOffroad": True}), SimpleNamespace(brand="toyota"))
  assert not po.should_run(True, Params({}), None)


def test_wiring_uses_the_onroad_condition_and_not_panda_safety():
  from pathlib import Path
  root = Path(__file__).resolve().parents[3]
  hardwared = (root / "system/hardware/hardwared.py").read_text(encoding="utf-8")
  process_config = (root / "system/manager/process_config.py").read_text(encoding="utf-8")
  keys = (root / "common/params_keys.h").read_text(encoding="utf-8")
  layout = (root / "starpilot/common/assets/device_settings_layout.json").read_text(encoding="utf-8")
  variables = (root / "starpilot/common/starpilot_variables.py").read_text(encoding="utf-8")
  panda = (root / "opendbc_repo/opendbc/safety/modes/tesla.h").read_text(encoding="utf-8")
  assert 'onroad_conditions["not_parked"] = park_offroad.not_parked(params)' in hardwared
  assert 'PythonProcess("parkd", "selfdrive.car.park_offroad", run_park_offroad)' in process_config
  assert '{"ParkOffroad", {PERSISTENT, BOOL, "0"' in keys
  assert "ParkOffroadState" in keys and "CLEAR_ON_IGNITION_ON" not in keys.split("ParkOffroadState")[1].split("},")[0]
  assert '"key": "ParkOffroad"' in layout
  assert 'toggle.park_offroad = self.get_value("ParkOffroad"' in variables
  assert "ParkOffroad" not in panda
