import math
from types import SimpleNamespace

import pytest

from cereal import car, custom
from opendbc.car import gen_empty_fingerprint
from opendbc.car.tesla.teslacan import tesla_party_checksum, with_tesla_3bit_steering_type
from opendbc.car.tesla.carcontroller import CarController, get_safety_CP
from opendbc.car.tesla.carstate import CarState
from opendbc.car.tesla.coop_steering import (
  STEER_OVERRIDE_DELTA_GAIN_LIMIT,
  STEER_OVERRIDE_MAX_LAT_ACCEL,
  STEER_OVERRIDE_MAX_TORQUE,
  STEER_OVERRIDE_MIN_TORQUE,
  CooperativeSteeringController,
)
from opendbc.car.tesla.interface import CarInterface
from opendbc.car.tesla.values import CAR, DBC, CarControllerParams, STEER_DISENGAGE_THRESHOLD, TeslaSafetyFlags
from opendbc.car.vehicle_model import VehicleModel


def make_car_state(torque=0.0, speed=15.0, angle=0.0):
  return SimpleNamespace(out=SimpleNamespace(
    steeringTorque=torque,
    steeringAngleDeg=angle,
    vEgo=speed,
    vEgoRaw=speed,
  ))


@pytest.fixture
def vehicle_model():
  return VehicleModel(get_safety_CP())


def test_disabled_preserves_angle_command(vehicle_model):
  controller = CooperativeSteeringController()
  angle, lat_active = controller.update(12.5, True, False, make_car_state(torque=2.0), vehicle_model)

  assert angle == 12.5
  assert lat_active


def test_light_driver_torque_adjusts_angle(vehicle_model):
  controller = CooperativeSteeringController()
  angle = 0.0

  for _ in range(10):
    angle, lat_active = controller.update(0.0, True, True, make_car_state(torque=1.5), vehicle_model)

  assert lat_active
  assert angle > 0.0
  assert angle <= CarControllerParams.ANGLE_LIMITS.STEER_ANGLE_MAX


def test_inactive_lateral_resets_override(vehicle_model):
  controller = CooperativeSteeringController()
  for _ in range(10):
    controller.update(0.0, True, True, make_car_state(torque=1.5), vehicle_model)

  angle, lat_active = controller.update(8.0, False, True, make_car_state(torque=1.5, angle=8.0), vehicle_model)
  assert angle == 8.0
  assert not lat_active

  angle, lat_active = controller.update(8.0, True, True, make_car_state(angle=8.0), vehicle_model)
  assert angle == 8.0
  assert lat_active


def params_for(candidate, enabled):
  toggles = SimpleNamespace(tesla_cooperative_steering=enabled, trailer_load_kg=0.0)
  return CarInterface.get_params(candidate, gen_empty_fingerprint(), [], False, False, False, toggles)


def controller_state(torque=0.0, speed=15.0, angle=0.0, steering_disengage=False, hands_on_level=0):
  return SimpleNamespace(
    out=SimpleNamespace(
      steeringTorque=torque,
      steeringAngleDeg=angle,
      steeringDisengage=steering_disengage,
      vEgo=speed,
      vEgoRaw=speed,
      gasPressed=False,
    ),
    hands_on_level=hands_on_level,
    das_control={"DAS_controlCounter": 0},
  )


def run_car_controller(controller, requested_angle=0.0, torque=0.0, lat_active=True,
                       steering_disengage=False, hands_on_level=0, now_nanos=1_000_000_000):
  control = car.CarControl.new_message()
  control.latActive = lat_active
  control.actuators.steeringAngleDeg = requested_angle
  return controller.update(
    control.as_reader(),
    controller_state(torque, steering_disengage=steering_disengage, hands_on_level=hands_on_level),
    now_nanos,
    SimpleNamespace(),
  )


def can_frames(can_sends):
  return [[address, data.hex(), bus] for address, data, bus in can_sends]


def steer_frame(can_sends):
  return next((address, data, bus) for address, data, bus in can_sends if address == 0x488)


def steering_type_bits(can_sends):
  address, data, _bus = steer_frame(can_sends)
  return {
    "bits2": (data[2] >> 6) & 0x3,
    "bits3": (data[2] >> 5) & 0x7,
    "checksum_ok": data[3] == tesla_party_checksum(address, data),
  }


def next_steer_frame(controller, **kwargs):
  for _ in range(2):
    actuators, can_sends = run_car_controller(controller, **kwargs)
    if any(address == 0x488 for address, _, _ in can_sends):
      return actuators, can_sends
  raise AssertionError("steering command was not sent")


@pytest.mark.parametrize(("candidate", "enabled", "expected"), (
  (CAR.TESLA_MODEL_3, False, False),
  (CAR.TESLA_MODEL_3, True, True),
  (CAR.TESLA_MODEL_Y, False, False),
  (CAR.TESLA_MODEL_Y, True, True),
  (CAR.TESLA_MODEL_X, True, False),
  (CAR.TESLA_MODEL_S_PREAP, True, False),
))
def test_safety_flag_follows_tesla_coop_steering_toggle(candidate, enabled, expected):
  params = params_for(candidate, enabled)

  has_flag = any(config.safetyParam & TeslaSafetyFlags.COOP_STEERING.value for config in params.safetyConfigs)
  assert has_flag is expected
  assert not params.openpilotLongitudinalControl
  assert not (params.safetyConfigs[0].safetyParam & TeslaSafetyFlags.LONG_CONTROL)

  if candidate != CAR.TESLA_MODEL_S_PREAP:
    assert CarController(DBC[candidate], params).coop_enabled is expected


def test_teslapilot_blend_and_disengage_thresholds():
  # TeslaPilot coop_steering.py at opendbc 8c10dd0a9cc2b075faeed2abf5ed44ddbea2b06c.
  assert STEER_OVERRIDE_MIN_TORQUE == 0.5
  assert STEER_OVERRIDE_MAX_TORQUE == 2.5
  assert STEER_OVERRIDE_MAX_LAT_ACCEL == 2.0
  assert STEER_OVERRIDE_DELTA_GAIN_LIMIT == 125.0
  assert STEER_DISENGAGE_THRESHOLD == 5.0
  assert TeslaSafetyFlags.COOP_STEERING == 256


def test_deadzone_holds_angle_until_torque_exceeds_half_newton_meter(vehicle_model):
  held = CooperativeSteeringController()
  moved = CooperativeSteeringController()

  held_angle = 0.0
  moved_angle = 0.0
  for _ in range(30):
    held_angle, held_active = held.update(0.0, True, True, make_car_state(torque=0.5), vehicle_model)
    moved_angle, moved_active = moved.update(0.0, True, True, make_car_state(torque=0.51), vehicle_model)

  assert held_active and moved_active
  assert held_angle == 0.0
  assert held.cooperative_offset_deg == 0.0
  assert moved_angle > 0.0
  assert moved.cooperative_offset_deg > 0.0


def test_model_y_toggle_off_does_not_blend_and_still_blocks_hands_on_level_3():
  controller = CarController(DBC[CAR.TESLA_MODEL_Y], params_for(CAR.TESLA_MODEL_Y, False))
  assert not controller.coop_enabled

  for _ in range(20):
    actuators, can_sends = next_steer_frame(controller, torque=2.0)

  assert actuators.steeringAngleDeg == 0.0
  # Toggle off keeps the 2-bit field. A 3-bit car reads that ANGLE_CONTROL as lane keep.
  off_bits = steering_type_bits(can_sends)
  assert off_bits["checksum_ok"]
  assert off_bits["bits2"] == 1
  assert off_bits["bits3"] == 2

  _, can_sends = next_steer_frame(controller, torque=0.2, hands_on_level=3)
  assert steering_type_bits(can_sends)["bits3"] == 0


def test_model_y_blend_matches_model_3_and_disengage_drops_lateral():
  model_3 = CarController(DBC[CAR.TESLA_MODEL_3], params_for(CAR.TESLA_MODEL_3, True))
  model_y = CarController(DBC[CAR.TESLA_MODEL_Y], params_for(CAR.TESLA_MODEL_Y, True))
  assert model_3.coop_enabled and model_y.coop_enabled

  sequence = ((0.0, 0.0), (1.5, 0.0), (1.5, 4.0), (-1.2, 4.0), (0.4, 4.0), (2.4, 8.0))
  can_y = []
  for torque, request in sequence:
    for step in range(4):
      act_3, can_3 = run_car_controller(model_3, request, torque, now_nanos=1_000_000_000 + step)
      act_y, can_y = run_car_controller(model_y, request, torque, now_nanos=1_000_000_000 + step)
      assert act_y.steeringAngleDeg == pytest.approx(act_3.steeringAngleDeg)
      assert can_frames(can_y) == can_frames(can_3)

  assert model_y.apply_angle_command_last != 0.0
  _, can_y = next_steer_frame(model_y, requested_angle=8.0, torque=2.4)

  active_bits = steering_type_bits(can_y)
  assert active_bits["checksum_ok"]
  assert active_bits["bits3"] == 1
  assert active_bits["bits2"] == 0

  _, can_sends = next_steer_frame(model_y, requested_angle=4.0, torque=6.0, steering_disengage=True)
  assert steering_type_bits(can_sends)["bits3"] == 0
  assert model_y.coop_steer.angle_override == 0.0


def test_two_bit_angle_control_is_lane_keep_on_teslapilot_firmware():
  packed = CarController(DBC[CAR.TESLA_MODEL_Y], params_for(CAR.TESLA_MODEL_Y, False))
  _, inactive = next_steer_frame(packed, requested_angle=0.0, lat_active=False)
  inactive_frame = steer_frame(inactive)
  rewritten = with_tesla_3bit_steering_type(inactive_frame, 1)
  raw = bytearray(rewritten[1])
  assert (raw[2] >> 5) & 0x7 == 1
  assert (inactive_frame[1][2] >> 5) & 0x7 == 0
  assert raw[3] == tesla_party_checksum(rewritten[0], raw)


def test_model_y_carstate_reads_coop_flag_without_changing_longitudinal():
  enabled = params_for(CAR.TESLA_MODEL_Y, True)
  disabled = params_for(CAR.TESLA_MODEL_Y, False)
  blank = custom.StarPilotCarParams.new_message()

  assert CarState(enabled, blank).cooperative_steering
  assert not CarState(disabled, custom.StarPilotCarParams.new_message()).cooperative_steering
  assert not enabled.openpilotLongitudinalControl


def assert_finite_nonnegative_limit_errors(controller):
  errors = (controller.resume_limit_error_deg, controller.cooperative_limit_error_deg)
  assert all(math.isfinite(error) and error >= 0.0 for error in errors)
  assert math.isfinite(controller.cooperative_offset_deg)


def test_zero_torque_has_zero_cooperative_diagnostics(vehicle_model):
  controller = CooperativeSteeringController()

  angle, lat_active = controller.update(0.0, True, True, make_car_state(), vehicle_model)

  assert angle == 0.0
  assert lat_active
  assert controller.resume_limit_error_deg == 0.0
  assert controller.cooperative_limit_error_deg == 0.0
  assert controller.cooperative_offset_deg == 0.0
  assert_finite_nonnegative_limit_errors(controller)


def test_steady_light_torque_reports_offset_without_real_limiting(vehicle_model):
  controller = CooperativeSteeringController()

  for _ in range(100):
    controller.update(0.0, True, True, make_car_state(torque=0.9), vehicle_model)

  assert controller.cooperative_offset_deg > 2.5
  assert controller.resume_limit_error_deg < 2.5
  assert controller.cooperative_limit_error_deg < 2.5
  assert_finite_nonnegative_limit_errors(controller)


def test_torque_reversal_updates_signed_offset_without_negative_errors(vehicle_model):
  controller = CooperativeSteeringController()
  for _ in range(100):
    controller.update(0.0, True, True, make_car_state(torque=0.9), vehicle_model)

  for _ in range(200):
    controller.update(0.0, True, True, make_car_state(torque=-0.9), vehicle_model)

  assert controller.cooperative_offset_deg < -2.5
  assert_finite_nonnegative_limit_errors(controller)


def test_release_reports_gradual_offset_unwind(vehicle_model):
  controller = CooperativeSteeringController()
  for _ in range(100):
    controller.update(0.0, True, True, make_car_state(torque=1.5), vehicle_model)

  offsets = []
  for _ in range(100):
    controller.update(0.0, True, True, make_car_state(), vehicle_model)
    offsets.append(controller.cooperative_offset_deg)

  assert offsets[0] > offsets[-1] >= 0.0
  assert all(next_offset <= offset for offset, next_offset in zip(offsets, offsets[1:]))
  assert offsets[-1] == pytest.approx(0.0, abs=1e-6)
  assert_finite_nonnegative_limit_errors(controller)


def test_resume_ramp_reports_resume_limiting(vehicle_model):
  controller = CooperativeSteeringController()
  controller.reset_resume_state(0.0)
  controller.reset_override_state(0.0)

  controller.update(20.0, True, True, make_car_state(), vehicle_model)

  assert controller.resume_limit_error_deg > 2.5
  assert controller.cooperative_limit_error_deg < 2.5
  assert controller.cooperative_offset_deg == 0.0


def test_final_limiter_reports_cooperative_target_clipping(vehicle_model):
  controller = CooperativeSteeringController()
  controller.reset_resume_state(20.0)
  controller.reset_override_state(0.0)

  controller.update(20.0, True, True, make_car_state(), vehicle_model)

  assert controller.resume_limit_error_deg == 0.0
  assert controller.cooperative_limit_error_deg > 2.5
  assert controller.cooperative_offset_deg == 0.0


def test_final_limiter_remains_visible_with_light_torque(vehicle_model):
  controller = CooperativeSteeringController()
  controller.reset_resume_state(20.0)
  controller.reset_override_state(0.0)

  controller.update(20.0, True, True, make_car_state(torque=-0.9), vehicle_model)

  assert abs(controller.cooperative_offset_deg) > 0.0
  assert controller.cooperative_limit_error_deg > 2.5


def test_diagnostics_reset_on_disabled_update(vehicle_model):
  controller = CooperativeSteeringController()
  controller.reset_resume_state(20.0)
  controller.update(20.0, True, True, make_car_state(), vehicle_model)
  assert controller.cooperative_limit_error_deg > 2.5

  controller.update(4.0, True, False, make_car_state(torque=2.0), vehicle_model)

  assert controller.resume_limit_error_deg == 0.0
  assert controller.cooperative_limit_error_deg == 0.0
  assert controller.cooperative_offset_deg == 0.0
