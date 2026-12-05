# Ported from TeslaPilot (MIT), Memberoffoxhound/TeslaPilot, branch Highland-Dev.
# https://github.com/Memberoffoxhound/TeslaPilot
# The card is display only. It does not change steering, longitudinal control, or alerts.

"""On-screen trip summary. Tap dismisses it. A small replay chip brings it back before the next drive."""
from __future__ import annotations

import pyray as rl
from cereal import log

from openpilot.selfdrive.ui import tripstats
from openpilot.selfdrive.ui.tripstats import card as tc
from openpilot.selfdrive.ui.tripstats.presenter import presenter
from openpilot.selfdrive.ui.tripstats.recorder import COLORS
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import FontWeight, gui_app
from openpilot.system.ui.lib.text_measure import measure_text_cached

BG = (0, 0, 0)
CHECK = tc.TESLA_BLUE


def _full_critical() -> bool:
  sm = ui_state.sm
  if not getattr(sm, "valid", {}).get("selfdriveState"):
    return False
  ss = sm["selfdriveState"]
  return (ss.alertSize == log.SelfdriveState.AlertSize.full and
          ss.alertStatus == log.SelfdriveState.AlertStatus.critical)


def _hit(rect: rl.Rectangle, event) -> bool:
  return rect.x <= event.pos.x <= rect.x + rect.width and rect.y <= event.pos.y <= rect.y + rect.height


def screen_rect() -> rl.Rectangle:
  """The physical framebuffer, not a scrolled page inside it."""
  return rl.Rectangle(0, 0, float(gui_app.width), float(gui_app.height))


def render(_rect: rl.Rectangle) -> None:
  """Trip card: the whole mici screen, or a bottom banner on a tall screen. Tap dismisses it."""
  if presenter.drive is None:
    return
  if _full_critical():
    return
  screen = screen_rect()
  events = gui_app.mouse_events
  if presenter.visible:
    bx, by, bw, bh = tc.banner_rect(screen.width, screen.height)
    banner = rl.Rectangle(screen.x + bx, screen.y + by, bw, bh)
    if any(ev.left_released and _hit(banner, ev) for ev in events):
      presenter.tap()
      gui_app.mouse_events[:] = []
    _draw_card(banner)
    return
  chip_w = 168.0 if screen.height <= 360 else 280.0
  chip_h = 36.0 if screen.height <= 360 else 56.0
  chip = rl.Rectangle(screen.x + (screen.width - chip_w) / 2, screen.y + screen.height - chip_h - 8, chip_w, chip_h)
  if any(ev.left_released and _hit(chip, ev) for ev in events):
    presenter.reopen()
    gui_app.mouse_events[:] = [ev for ev in events if not (ev.left_released and _hit(chip, ev))]
    return
  rl.draw_rectangle_rounded(chip, 0.45, 8, rl.Color(23, 134, 69, 230))
  font = gui_app.font(FontWeight.BOLD)
  label = "Trip summary"
  size = 18 if screen.height <= 360 else 28
  width = measure_text_cached(font, label, size).x
  rl.draw_text_ex(font, label, rl.Vector2(chip.x + (chip.width - width) / 2, chip.y + (chip.height - size) / 2), size, 0, rl.WHITE)


def _draw_card(rect: rl.Rectangle) -> None:
  drive = presenter.drive or {}
  stats = tripstats.view(drive if presenter.headline.startswith("last") else None)
  cols = tc.card_columns(drive, stats["streak_days"], bool(ui_state.is_metric))
  layout = tc.card_layout(rect.width, rect.height, cols, str(drive.get("tl") or ""))
  bold = gui_app.font(FontWeight.BOLD)
  roman = gui_app.font(FontWeight.ROMAN)
  rl.begin_scissor_mode(int(rect.x), int(rect.y), int(rect.width), int(rect.height))
  rl.draw_rectangle(int(rect.x), int(rect.y), int(rect.width), int(rect.height), rl.Color(*BG, 255))
  tx, ty, tsize = layout["title"]
  rl.draw_text_ex(bold, presenter.headline, rl.Vector2(rect.x + tx, rect.y + ty), tsize, 0, rl.WHITE)
  title_w = measure_text_cached(bold, presenter.headline, tsize).x
  _draw_check(rect.x + tx + title_w + tsize * 0.45, rect.y + ty + tsize * 0.55, tsize * 0.32)
  for col in layout["columns"]:
    value, unit, label = col["value"], col["unit"], col["label"]
    vw = measure_text_cached(bold, value, col["value_size"]).x
    uw = measure_text_cached(bold, unit, col["unit_size"]).x if unit else 0
    gap = 4 if unit else 0
    group = vw + gap + uw
    vx = rect.x + col["center"] - group / 2
    rl.draw_text_ex(bold, value, rl.Vector2(vx, rect.y + col["value_y"]), col["value_size"], 0, rl.WHITE)
    if unit:
      rl.draw_text_ex(
        bold, unit,
        rl.Vector2(vx + vw + gap, rect.y + col["value_y"] + (col["value_size"] - col["unit_size"]) * 0.72),
        col["unit_size"], 0, rl.Color(255, 255, 255, 210),
      )
    lw = measure_text_cached(roman, label, col["label_size"]).x
    rl.draw_text_ex(roman, label, rl.Vector2(rect.x + col["center"] - lw / 2, rect.y + col["label_y"]), col["label_size"], 0, rl.Color(255, 255, 255, 210))
  _draw_timeline(rect.x, rect.y, layout["timeline"], layout["segments"])
  _draw_totals(rect, layout, stats, bool(ui_state.is_metric), roman, bold)
  rl.end_scissor_mode()


def _draw_check(cx: float, cy: float, r: float) -> None:
  """TeslaPilot's blue check at the end of the trip title."""
  rl.draw_circle(int(cx), int(cy), r, rl.Color(*CHECK, 255))
  t = max(2.0, r * 0.22)
  p1 = rl.Vector2(cx - r * 0.42, cy + r * 0.02)
  p2 = rl.Vector2(cx - r * 0.10, cy + r * 0.34)
  p3 = rl.Vector2(cx + r * 0.46, cy - r * 0.32)
  rl.draw_line_ex(p1, p2, t, rl.WHITE)
  rl.draw_line_ex(p2, p3, t, rl.WHITE)


def _draw_timeline(origin_x: float, origin_y: float, bar, segments) -> None:
  """Comma-connect bar. Disengaged driving is blue, and the rounded ends keep that color."""
  bx, by, bw, bh = bar
  x, y = origin_x + bx, origin_y + by
  if not segments:
    rl.draw_rectangle_rounded(rl.Rectangle(x, y, bw, bh), 1.0, 8, rl.Color(*COLORS[0], 255))
    return
  first = COLORS[segments[0][4]]
  last = COLORS[segments[-1][4]]
  rl.draw_rectangle_rounded(rl.Rectangle(x, y, bh, bh), 1.0, 8, rl.Color(*first, 255))
  rl.draw_rectangle_rounded(rl.Rectangle(x + bw - bh, y, bh, bh), 1.0, 8, rl.Color(*last, 255))
  inner_lo, inner_hi = x + bh / 2, x + bw - bh / 2
  for sx, sy, sw, sh, status in segments:
    x0 = max(origin_x + sx, inner_lo)
    x1 = min(origin_x + sx + sw, inner_hi)
    if x1 > x0:
      rl.draw_rectangle(int(x0), int(origin_y + sy), max(1, int(x1 - x0)), int(sh), rl.Color(*COLORS[status], 255))


def _draw_totals(rect, layout, stats, metric: bool, roman, bold) -> None:
  bx, by, bw, bh = layout["timeline"]
  y = by + bh + (8.0 if rect.height <= 360 else 16.0)
  size = 22 if rect.height <= 360 else 28
  if y + size > rect.height - 2:
    return
  x = rect.x + bx
  for label, value in tc.total_pairs(stats, metric):
    rl.draw_text_ex(roman, label, rl.Vector2(x, rect.y + y + 2), size, 0, rl.Color(200, 200, 200, 255))
    lw = measure_text_cached(roman, label, size).x
    rl.draw_text_ex(bold, value, rl.Vector2(x + lw + 10, rect.y + y), size, 0, rl.WHITE)
    x += bw / 2
