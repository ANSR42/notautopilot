"""Raygui calls for the raylib 6 pyray that AGNOS 20 ships.

AGNOS 20.5 through 20.8 build comma-deps-raylib 6. Raylib itself is still there
(draw calls, fonts, TextureFilter). Raygui is not, so pyray has no
gui_set_style, gui_label, or GuiTextAlignment. Raylib 5 devices still have
those attributes; this only fills in what is missing.

The driving UI draws with raylib primitives. The shim covers startup styles
and the few gui_text_box callers (updater text, map notes).
"""
from enum import IntEnum


class _GuiTextAlignment(IntEnum):
  TEXT_ALIGN_LEFT = 0
  TEXT_ALIGN_CENTER = 1
  TEXT_ALIGN_RIGHT = 2


class _GuiTextAlignmentVertical(IntEnum):
  TEXT_ALIGN_TOP = 0
  TEXT_ALIGN_MIDDLE = 1
  TEXT_ALIGN_BOTTOM = 2


class _GuiTextWrapMode(IntEnum):
  TEXT_WRAP_NONE = 0
  TEXT_WRAP_CHAR = 1
  TEXT_WRAP_WORD = 2


class _GuiControl(IntEnum):
  DEFAULT = 0
  LABEL = 1
  BUTTON = 2
  TOGGLE = 3
  SLIDER = 4
  PROGRESSBAR = 5
  CHECKBOX = 6
  COMBOBOX = 7
  DROPDOWNBOX = 8
  TEXTBOX = 9
  VALUEBOX = 10
  SPINNER = 11
  LISTVIEW = 12
  COLORPICKER = 13
  SCROLLBAR = 14
  STATUSBAR = 15


class _GuiControlProperty(IntEnum):
  BORDER_COLOR_NORMAL = 0
  BASE_COLOR_NORMAL = 1
  TEXT_COLOR_NORMAL = 2
  BORDER_COLOR_FOCUSED = 3
  BASE_COLOR_FOCUSED = 4
  TEXT_COLOR_FOCUSED = 5
  BORDER_COLOR_PRESSED = 6
  BASE_COLOR_PRESSED = 7
  TEXT_COLOR_PRESSED = 8
  BORDER_COLOR_DISABLED = 9
  BASE_COLOR_DISABLED = 10
  TEXT_COLOR_DISABLED = 11
  BORDER_WIDTH = 12
  TEXT_PADDING = 13
  TEXT_ALIGNMENT = 14


class _GuiDefaultProperty(IntEnum):
  TEXT_SIZE = 16
  TEXT_SPACING = 17
  LINE_COLOR = 18
  BACKGROUND_COLOR = 19
  TEXT_LINE_SPACING = 20
  TEXT_ALIGNMENT_VERTICAL = 21
  TEXT_WRAP_MODE = 22


_STYLES: dict[tuple[int, int], int] = {}
_FONT = None
_rl = None


def _style(control, prop, default=0) -> int:
  return _STYLES.get((int(control), int(prop)), default)


def _gui_get_style(control, prop) -> int:
  return _style(control, prop)


def _gui_set_style(control, prop, value) -> None:
  _STYLES[(int(control), int(prop))] = int(value)


def _gui_set_font(font) -> None:
  global _FONT
  _FONT = font


def _color_from_style(control, prop, fallback):
  if (int(control), int(prop)) not in _STYLES:
    return fallback
  return _rl.get_color(_style(control, prop))


def _wrap_lines(font, text: str, font_size: int, spacing: int, max_width: float, wrap_mode: int) -> list[str]:
  if wrap_mode == _GuiTextWrapMode.TEXT_WRAP_NONE or max_width <= 0:
    return text.split("\n") or [""]

  def fits(candidate: str) -> bool:
    return _rl.measure_text_ex(font, candidate, font_size, spacing).x <= max_width

  lines: list[str] = []
  for paragraph in text.split("\n"):
    if paragraph == "":
      lines.append("")
      continue
    if wrap_mode == _GuiTextWrapMode.TEXT_WRAP_CHAR:
      current = ""
      for ch in paragraph:
        trial = current + ch
        if current and not fits(trial):
          lines.append(current)
          current = ch
        else:
          current = trial
      lines.append(current)
      continue

    words = paragraph.split(" ")
    current = ""
    for word in words:
      trial = word if current == "" else current + " " + word
      if current and not fits(trial):
        lines.append(current)
        current = word
      else:
        current = trial
    lines.append(current)
  return lines or [""]


def _gui_label(rect, text) -> None:
  text = "" if text is None else str(text)
  font = _FONT if _FONT is not None else _rl.get_font_default()
  font_size = _style(_GuiControl.DEFAULT, _GuiDefaultProperty.TEXT_SIZE, 10) or 10
  spacing = _style(_GuiControl.DEFAULT, _GuiDefaultProperty.TEXT_SPACING, 0)
  line_spacing = _style(_GuiControl.DEFAULT, _GuiDefaultProperty.TEXT_LINE_SPACING, font_size) or font_size
  align = _style(_GuiControl.DEFAULT, _GuiControlProperty.TEXT_ALIGNMENT, _GuiTextAlignment.TEXT_ALIGN_LEFT)
  valign = _style(_GuiControl.DEFAULT, _GuiDefaultProperty.TEXT_ALIGNMENT_VERTICAL, _GuiTextAlignmentVertical.TEXT_ALIGN_TOP)
  wrap_mode = _style(_GuiControl.DEFAULT, _GuiDefaultProperty.TEXT_WRAP_MODE, _GuiTextWrapMode.TEXT_WRAP_NONE)
  color = _color_from_style(_GuiControl.DEFAULT, _GuiControlProperty.TEXT_COLOR_NORMAL, _rl.WHITE)

  lines = _wrap_lines(font, text, font_size, spacing, rect.width, wrap_mode)
  block_h = line_spacing * max(len(lines), 1)
  if valign == _GuiTextAlignmentVertical.TEXT_ALIGN_MIDDLE:
    y = rect.y + max(0.0, (rect.height - block_h) / 2)
  elif valign == _GuiTextAlignmentVertical.TEXT_ALIGN_BOTTOM:
    y = rect.y + max(0.0, rect.height - block_h)
  else:
    y = rect.y

  for line in lines:
    width = _rl.measure_text_ex(font, line, font_size, spacing).x
    if align == _GuiTextAlignment.TEXT_ALIGN_CENTER:
      x = rect.x + max(0.0, (rect.width - width) / 2)
    elif align == _GuiTextAlignment.TEXT_ALIGN_RIGHT:
      x = rect.x + max(0.0, rect.width - width)
    else:
      x = rect.x
    _rl.draw_text_ex(font, line, _rl.Vector2(x, y), font_size, spacing, color)
    y += line_spacing


def install(module=None) -> None:
  """Add the raygui surface raylib 6 pyray no longer exports."""
  global _rl
  if module is None:
    import pyray
    module = pyray
  _rl = module
  target = module
  enums = {
    "GuiTextAlignment": _GuiTextAlignment,
    "GuiTextAlignmentVertical": _GuiTextAlignmentVertical,
    "GuiTextWrapMode": _GuiTextWrapMode,
    "GuiControl": _GuiControl,
    "GuiControlProperty": _GuiControlProperty,
    "GuiDefaultProperty": _GuiDefaultProperty,
  }
  for name, enum in enums.items():
    if not hasattr(target, name):
      setattr(target, name, enum)
  functions = {
    "gui_get_style": _gui_get_style,
    "gui_set_style": _gui_set_style,
    "gui_set_font": _gui_set_font,
    "gui_label": _gui_label,
  }
  for name, func in functions.items():
    if not hasattr(target, name):
      setattr(target, name, func)


def _install_if_pyray_present() -> None:
  try:
    import pyray
  except ImportError:
    return
  install(pyray)


_install_if_pyray_present()
