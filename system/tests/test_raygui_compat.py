from enum import IntEnum
from types import SimpleNamespace

from openpilot.system.ui.lib.raygui_compat import install


class _Vec:
  def __init__(self, x, y):
    self.x = x
    self.y = y


def _module_without_raygui():
  draws = []

  def measure(font, text, size, spacing):
    return _Vec(float(len(text) * size), float(size))

  def draw(font, text, pos, size, spacing, color):
    draws.append((text, pos.x, pos.y, size, color))

  module = SimpleNamespace(
    WHITE=1,
    get_font_default=lambda: "default",
    get_color=lambda value: value,
    measure_text_ex=measure,
    draw_text_ex=draw,
    Vector2=_Vec,
    draws=draws,
  )
  install(module)
  return module


def test_raylib6_style_and_label_shim():
  rl = _module_without_raygui()
  assert issubclass(rl.GuiTextAlignment, IntEnum)
  rl.gui_set_style(rl.GuiControl.DEFAULT, rl.GuiControlProperty.TEXT_ALIGNMENT, rl.GuiTextAlignment.TEXT_ALIGN_CENTER)
  rl.gui_set_style(rl.GuiControl.DEFAULT, rl.GuiDefaultProperty.TEXT_SIZE, 20)
  rl.gui_set_style(rl.GuiControl.DEFAULT, rl.GuiDefaultProperty.TEXT_LINE_SPACING, 24)
  rl.gui_set_style(rl.GuiControl.DEFAULT, rl.GuiControlProperty.TEXT_COLOR_NORMAL, 7)
  rl.gui_set_font("body")

  rect = SimpleNamespace(x=0, y=10, width=1000, height=40)
  rl.gui_label(rect, "hello")

  assert rl.gui_get_style(rl.GuiControl.DEFAULT, rl.GuiControlProperty.BORDER_WIDTH) == 0
  assert rl.draws == [("hello", 450.0, 10.0, 20, 7)]


def test_existing_raygui_is_left_alone():
  def original(control, prop, value):
    raise AssertionError("shim replaced a real gui_set_style")

  class Align(IntEnum):
    TEXT_ALIGN_LEFT = 5

  module = SimpleNamespace(gui_set_style=original, GuiTextAlignment=Align)
  install(module)
  assert module.gui_set_style is original
  assert module.GuiTextAlignment.TEXT_ALIGN_LEFT == 5
