import numpy as np

from opendbc.car.common.conversions import Conversions as CV
from opendbc.car.tesla.values import CANBUS, CarControllerParams

# DAS_steeringControl checksum byte. Same sum TeslaPilot's panda uses for 0x488.
TESLA_STEERING_CHECKSUM_INDEX = 3
TESLA_STEERING_CONTROL = 0x488


def tesla_party_checksum(address: int, data: bytes | bytearray) -> int:
  checksum = (address & 0xFF) + ((address >> 8) & 0xFF)
  for index, byte in enumerate(data):
    if index != TESLA_STEERING_CHECKSUM_INDEX:
      checksum = (checksum + byte) & 0xFF
  return checksum


def with_tesla_3bit_steering_type(msg, control_type: int):
  """Move DAS_steeringControlType into TeslaPilot's 3-bit field.

  This tree's DBC still defines the signal as 2 bits at bits 7:6. On firmware
  that reads 3 bits at bits 7:5, that 2-bit ANGLE_CONTROL value (0b01) is
  LANE_KEEP_ASSIST (0b010). Stock lane keep cancels when the driver turns the
  wheel. TeslaPilot writes the same numeric type as 3 bits, so ANGLE_CONTROL
  stays angle control. NONE is the same bit pattern in both layouts.
  """
  address, data, bus = msg
  if address != TESLA_STEERING_CONTROL:
    return msg
  raw = bytearray(data)
  raw[2] = (raw[2] & 0x1F) | ((int(control_type) & 0x7) << 5)
  raw[TESLA_STEERING_CHECKSUM_INDEX] = tesla_party_checksum(address, raw)
  return address, bytes(raw), bus


class TeslaCAN:
  def __init__(self, packer):
    self.packer = packer
    self.gas_release_frame = 0

  def create_steering_control(self, angle, enabled):
    values = {
      "DAS_steeringAngleRequest": -angle,
      "DAS_steeringHapticRequest": 0,
      "DAS_steeringControlType": 1 if enabled else 0,
    }

    return self.packer.make_can_msg("DAS_steeringControl", CANBUS.party, values)

  def create_longitudinal_command(self, acc_state, accel, counter, frame, v_ego, gas_pressed):
    set_speed = min(max(v_ego + accel, 0) * CV.MS_TO_KPH, 400)

    if gas_pressed:
      self.gas_release_frame = frame

    jerk = float(np.interp(frame - self.gas_release_frame, [0, 100], [0.0, CarControllerParams.JERK_LIMIT_MAX]))

    values = {
      "DAS_setSpeed": set_speed,
      "DAS_accState": acc_state,
      "DAS_aebEvent": 0,
      "DAS_jerkMin": -jerk,
      "DAS_jerkMax": jerk,
      "DAS_accelMin": accel,
      "DAS_accelMax": max(accel, 0),
      "DAS_controlCounter": counter,
    }
    return self.packer.make_can_msg("DAS_control", CANBUS.party, values)

  def create_steering_allowed(self):
    values = {
      "APS_eacAllow": 1,
    }

    return self.packer.make_can_msg("APS_eacMonitor", CANBUS.party, values)


def tesla_checksum(address: int, sig, d: bytearray) -> int:
  checksum = (address & 0xFF) + ((address >> 8) & 0xFF)
  checksum_byte = sig.start_bit // 8
  for i in range(len(d)):
    if i != checksum_byte:
      checksum += d[i]
  return checksum & 0xFF
