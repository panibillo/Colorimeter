"""
pool.py  —  The widget pool: the single view for the physical screen.
----------------------------------------------------------------------
There is one physical 320x240 screen, so there is one Pool: one widget
instance per rect in layout.py, keyed by its short name.  Slots A and B differ
only in data; they share this one pool.  Rendering a slot means a phase
configures these widgets (text, enabled, which are shown, button wiring) and
the pool draws them.

Draw model
----------
- **Phase change → full clear.**  `render()` fills the screen with the layout
  background and draws every *visible* widget.  Hiding a widget is therefore
  just "don't show it" — there is no per-widget erase.  Phases are infrequent
  and user-driven, so the ~100-200 ms full repaint is fine.
- **1 Hz updates → single redraw.**  `redraw(name)` repaints one widget over
  its own rect (same background), for the clock, the focused timer, and capture
  progress.

Widgets start hidden.  A phase opts a widget in with `show()`, so nothing draws
unless a phase asked for it.  The usual flow, owned by the arbiter, is:

    pool.hide_all()
    phase.enter(pool, slot)      # sets content + show()s its widgets
    pool.render(display)

Phases speak only in names and text here — never pixels (those live in
layout.py) and never raw colours (those are palette names resolved at build).

Where a widget's colours come from
----------------------------------
There are two routes, and a widget takes exactly one of them.

1. **Run-screen widgets (styled).**  The widgets named in `_ROLES` below get
   a role at build: action, rowlabel, textbox or msgbox.  Their colours are
   never set directly.  Instead:

   a. The phase states facts with `mark(name, pending=..., valid=...)`:
      pending means "this is what to do next"; valid=False means "this box
      holds a bad entry".  `enabled` is set as before, with put()/enable().
   b. `hide_all()`, which the arbiter calls before every render, resets every
      mark to pending=False, valid=True.  So a phase marks only the
      exceptions, and a mark can never leak from one screen to the next.
   c. When the widget draws, widgets.style_state() turns its facts (plus its
      own `editing` flag) into one state, and palette.style(role, state)
      looks up that row of palette.STYLE_TABLE: background, frame, frame
      width, text.
   d. palette.PALETTE turns the table's colour names into RGB565 numbers.

   To change a look, edit STYLE_TABLE (or a colour in PALETTE).  No phase
   needs to change.

2. **Everything else (unstyled).**  Menus, the header slot button, the
   footer, the step chips, the weight grid's calculated cells, the vent
   screen and the modals keep the palette colours given at build below, and
   may be recoloured with `recolor()`.
"""

from __future__ import annotations

import logging
from typing import Callable, Dict, List, Optional

import layout
from palette import color
from geometry import Rect
from widgets import Button, ImageWidget, Label, RectWidget, TextBox, Widget
import version
from timer import TimerWidget

log = logging.getLogger(__name__)


# The run-screen widgets that take their look from palette.STYLE_TABLE (see
# "Where a widget's colours come from" above).  The colours each is built with
# below are then unused while it has a role.
_ROLES: Dict[str, tuple] = {
    "action":   ("main_btn", "run_btn"),
    "rowlabel": ("id_lbl", "user_lbl", "test_lbl", "test_lot_lbl",
                 "temp_lbl", "weight_lbl", "collectdt_lbl", "remark_lbl",
                 "result_lbl",
                 "var_equip_lbl", "var_reps_lbl", "var_r1_lbl", "var_r2_lbl"),
    "textbox":  ("id_fld", "user_fld", "test_fld", "test_lot_fld",
                 "temp_fld", "weight_fld", "collectdt_fld", "remark_fld",
                 "result_fld", "color_fld",
                 "wt1_init_fld", "wt1_final_fld", "wt2_init_fld", "wt2_final_fld",
                 "var_r1_wt_fld", "var_r1_time_fld", "var_r2_wt_fld",
                 "var_r2_time_fld", "var_conc_fld"),
    "msgbox":   ("instr1", "instr_l", "instr_r"),
}


class Pool:
    """
    An ordered collection of named widgets plus a visible set.

    Build with `Pool.build()`.  Access widgets with `pool[name]` (raises on a
    typo) or `pool.get(name)` (returns None).  The convenience methods `set`,
    `enable`, `show`, `hide` cover what phases do most; reach for `pool[name]`
    for type-specific calls (`pool['timer'].bind(state)`).
    """

    def __init__(self) -> None:
        # Insertion order is draw order (later = on top): body, header, footer,
        # then the modal overlay last so it lands above everything.
        self._widgets: Dict[str, Widget] = {}

    # ── Construction ──────────────────────────────────────────────────────────

    def _add(self, name: str, widget: Widget) -> Widget:
        widget.name = name
        widget.visible = False        # nothing draws until a phase shows it
        self._widgets[name] = widget
        return widget

    @classmethod
    def build(cls) -> "Pool":
        """Construct every widget from layout.py + palette.py."""
        p = cls()
        L = layout

        def label(name, rect, fg, bg, size, align="center", valign="middle", text=""):
            return p._add(name, Label(rect, text=text, color=color(fg), bg=color(bg),
                                      size=size, align=align, valign=valign))

        def field(name, rect, size, border, editable=True, align="left"):
            return p._add(name, TextBox(rect, value="", color=color("black"),
                                        bg=color("white"), size=size, align=align,
                                        valign="middle", border_color=color(border),
                                        editable=editable))

        def button(name, rect, fg, bg, size, text=""):
            return p._add(name, Button(rect, label=text, color=color(bg),
                                       text_color=color(fg), size=size))

        def rect(name, r, fill_color):
            return p._add(name, RectWidget(r, color=color(fill_color), fill=True))

        # ── body: entry screen 1 — id/user/test/test-lot ───────────────────────
        # The row labels are Buttons: pressing one loads its default value into
        # the field beside it (wired in EntryPhase / Entry2Phase).
        rect("div1", L.DIV1, "row_line")
        rect("div2", L.DIV2, "row_line")
        rect("div3", L.DIV3, "row_line")
        button("id_lbl",       L.BODY_LBL1, "white", "label_coral", 13, text="ID")
        field("id_fld",        L.BODY_FLD1, 22, "field_blue")
        button("user_lbl",     L.BODY_LBL2, "white", "label_coral", 13, text="User")
        field("user_fld",      L.BODY_FLD2, 18, "field_blue")
        button("test_lbl",     L.BODY_LBL3, "white", "label_coral", 13, text="Test")
        field("test_fld",      L.BODY_FLD3, 18, "field_blue")
        button("test_lot_lbl", L.BODY_LBL4, "white", "label_coral", 13, text="Test lot")
        field("test_lot_fld",  L.BODY_FLD4, 18, "field_blue")

        # ── body: entry screen 2 — temperature/weight/collect (reuses rows) ─────
        button("temp_lbl",      L.BODY_LBL1, "white", "label_coral", 13, text="Temp °C")
        field("temp_fld",       L.BODY_FLD1, 18, "field_blue")
        button("weight_lbl",    L.BODY_LBL2, "white", "label_coral", 13, text="Weight g")
        field("weight_fld",     L.BODY_FLD2, 18, "field_blue")
        button("collectdt_lbl", L.BODY_LBL3, "white", "label_coral", 13, text="Collect")
        field("collectdt_fld",  L.BODY_FLD3, 18, "field_blue")
        button("remark_lbl",    L.BODY_LBL4, "white", "label_coral", 13, text="Remark")
        field("remark_fld",     L.BODY_FLD4, 18, "field_blue")

        # ── body: timer cluster + instructions ─────────────────────────────────
        #label("timer_lbl", L.TIMER_LBL, "white", "label_coral", 22)
        label("timer_lbl", L.TIMER_LBL, "black", "white", 22)
        # Shares TIMER_LBL's rect with the label above: the read phase shows
        # this button in its place, and swaps back to the "Elapsed" label for
        # the duration of a capture (Tool 2 — see ReadPhase.enter).
        button("view_sample_btn", L.TIMER_LBL, "btn_text", "btn_gray", 14,
               text="View\nSample")
        p._add("timer", TimerWidget(L.TIMER, text_color=color("timer_text"),
                                    bg=color("body_dark"), size=30))
        button("run_btn", L.RUN_BTN, "btn_text", "start_green", 24)

        # ── body: reagent weight grid ──────────────────────────────────────────
        # Two rows x five cells under a heading strip.  Initial and Final are
        # TextBoxes and stay editable in every state; Packet, Over and Target
        # are calculated, and are Labels rather than read-only fields because
        # Label always repaints — TextBox.draw caches on
        # (value, focused, editing, enabled), which does not include the
        # colours these cells change by, and would need an invalidate() on
        # every recolour.  Phase._show_weights sets the text and the colours.
        label("wt_hdr_pack",  L.WT_HDR_PACK,  "black", "white", 10, text="Packet")
        label("wt_hdr_init",  L.WT_HDR_INIT,  "black", "white", 10, text="Initial")
        label("wt_hdr_final", L.WT_HDR_FINAL, "black", "white", 10, text="Final")
        label("wt_hdr_over",  L.WT_HDR_OVER,  "black", "white", 10, text="Over")
        label("wt_hdr_targ",  L.WT_HDR_TARG,  "black", "white", 10, text="Target")
        label("wt1_row_lbl",  L.WT1_ROW_LBL,  "black", "white", 12, text="R1")
        label("wt1_pack_lbl",  L.WT1_PACK,  "black", "white", 14)
        field("wt1_init_fld",  L.WT1_INIT,  14, "field_blue", align="center")
        field("wt1_final_fld", L.WT1_FINAL, 14, "field_blue", align="center")
        label("wt1_over_lbl",  L.WT1_OVER,  "black", "white", 14)
        label("wt1_targ_lbl",  L.WT1_TARG,  "black", "white", 14)
        label("wt2_row_lbl",  L.WT2_ROW_LBL,  "black", "white", 12, text="R2")
        label("wt2_pack_lbl",  L.WT2_PACK,  "black", "white", 14)
        field("wt2_init_fld",  L.WT2_INIT,  14, "field_blue", align="center")
        field("wt2_final_fld", L.WT2_FINAL, 14, "field_blue", align="center")
        label("wt2_over_lbl",  L.WT2_OVER,  "black", "white", 14)
        label("wt2_targ_lbl",  L.WT2_TARG,  "black", "white", 14)

        # One instruction line, full width.  There used to be three stacked
        # here; the reagent screens spent two of them formatting weights into
        # prose, which the grid below now shows as numbers.
        # Centred, like the pre-image screen's two halves, so the text keeps
        # clear of the 2 px frame a pending line gets.
        label("instr1", L.INSTR1, "black", "white", 16, align="center")
        # The pre-image screen's two halves of the line: reagent packets on
        # the left, imaging on the right (PreImagePhase).
        label("instr_l", L.INSTR_L, "black", "white", 16, align="center")
        label("instr_r", L.INSTR_R, "black", "white", 16, align="center")
        label("collect_line", L.COLLECT_LINE, "black", "white", 13, align="left")

        # ── body: step-status chips (reagent 1 / 2 / Capture) ──────────────────
        # Small pill/badge labels; shown only in the reagent/capture phases, bg
        # recoloured per step state by Phase._show_steps (built with the
        # "pending" tint as the resting look).
        label("chip_a", L.CHIP_A, "body_text", "step_pending", 13, text="1")
        label("chip_b", L.CHIP_B, "body_text", "step_pending", 13, text="2")
        label("chip_c", L.CHIP_C, "body_text", "step_pending", 13, text="Capture")

        # ── body: read-strip prompt (ReadPhase) ─────────────────────────────────
        # manual_lbl is a fixed prompt ("Manually read color:") beside the entry
        # field, in red to draw the eye there.  color_fld is a styled text box:
        # ReadPhase marks it pending while the reading is still owed.  The
        # capture instruction is instr1, as on the other run screens.
        # manual_lbl's text never changes, so ReadPhase only show()s it.
        label("manual_lbl", L.MANUAL_LBL, "alert_text", "white", 16, align="left",
              text="Manually read color:")
        field("color_fld",  L.READ_FLD, 18, "field_red")
        label("result_lbl", L.RESULT_LBL, "white", "label_coral", 13, text="Result")
        field("result_fld", L.RESULT_FLD, 18, "field_blue", editable=False)

        # ── body: test-variant screen (VariantPhase) ─────────────────────────────
        # Row labels are Buttons, as on the entry screens: pressing one puts
        # that row back to its default.  The Equip and Reps values are Buttons
        # too — each tap steps to the next choice — and the four factors are
        # TextBoxes typed from the keyboard.
        button("var_equip_lbl", L.BODY_LBL1,  "white", "label_coral", 13, text="Equip")
        button("var_equip_btn", L.BODY_FLD1,  "black", "btn_gray", 15)
        button("var_reps_lbl",  L.BODY_LBL2,  "white", "label_coral", 13, text="Image\nreps")
        button("var_reps_btn",  L.BODY_FLD2s, "black", "btn_gray", 20)
        button("var_r1_lbl",    L.BODY_LBL3,  "white", "label_coral", 13, text="Reagent 1")
        label("var_r1_wt_cap",  L.VAR_WT_CAP3,   "black", "white", 13, text="wt")
        field("var_r1_wt_fld",  L.VAR_WT_FLD3,   18, "field_blue", align="center")
        label("var_r1_time_cap", L.VAR_TIME_CAP3, "black", "white", 13, text="time")
        field("var_r1_time_fld", L.VAR_TIME_FLD3, 18, "field_blue", align="center")
        button("var_r2_lbl",    L.BODY_LBL4,  "white", "label_coral", 13, text="Reagent 2")
        label("var_r2_wt_cap",  L.VAR_WT_CAP4,   "black", "white", 13, text="wt")
        field("var_r2_wt_fld",  L.VAR_WT_FLD4,   18, "field_blue", align="center")
        label("var_r2_time_cap", L.VAR_TIME_CAP4, "black", "white", 13, text="time")
        field("var_r2_time_fld", L.VAR_TIME_FLD4, 18, "field_blue", align="center")
        # The standard's arsenic concentration, beside the Reps value.
        label("var_conc_cap",   L.VAR_CONC_CAP2, "black", "white", 11, text="C\nµg/L")
        field("var_conc_fld",   L.VAR_CONC_FLD2, 18, "field_blue", align="center")

        # ── body: vent reminder (VentPhase) — a red backdrop over the whole
        # screen, built first so the text and OK land on top of it.
        rect("vent_bg_rect", L.VENT_BG, "vent_bg")
        label("vent_text", L.VENT_TEXT, "white", "vent_bg", 44,
              text="Start\nVent\nHood")
        button("vent_ok", L.VENT_OK, "black", "white", 24, text="OK")

        # ── header ─────────────────────────────────────────────────────────────
        label("title", L.TITLE, "black", "white", 22, align="left")
        button("main_btn", L.MAIN_BTN, "btn_text", "start_green", 14)
        button("slot_btn", L.SLOT_BTN, "slot_b_text", "slot_b_bg", 34)
        # Visible alarm (arbiter-painted): drawn after the title so it sits on top.
        button("alarm_btn", L.ALARM_BTN, "alarm_text", "alarm_bg", 18)

        # ── footer (static chrome) ─────────────────────────────────────────────
        button("prior_btn", L.PRIOR_BTN, "btn_text", "btn_gray", 13, text="PRIOR")
        label("clock", L.CLOCK, "hdr_text", "status_bg", 13)
        button("menu_btn", L.MENU_BTN, "btn_text", "btn_gray", 13, text="MENU")
        button("next_btn", L.NEXT_BTN, "btn_text", "btn_gray", 13, text="NEXT")

        # ── menu screen (its own screen, reached by the footer MENU button —
        # not part of the A/B toggle).  OK/CANCEL save or discard the choices
        # made while in the menu and return to the A/B slot that was showing.
        button("menu_cancel_btn", L.MENU_CANCEL_BTN, "hdr_text", "btn_gray",   18, text="CANCEL")
        label("menu_title",       L.MENU_VER_TITLE,   "black",   "white",     20, text=f"Menu\nV {version.__version__}")
        button("menu_ok_btn",     L.MENU_OK_BTN,       "hdr_text", "start_green", 18, text="OK")
        # The 3x2 option grid: left column Advanced/Defaults/Phases, right
        # column View Image/Config/Power.  The two grid slots still named for the stubs
        # they started as are positional, like the body rows — the arbiter says
        # what each one opens.
        button("menu_capture",    L.MENU_CAPTURE,      "hdr_text", "start_green", 18, text="Advanced")
        button("menu_stub1",      L.MENU_STUB1,        "hdr_text", "btn_gray",    18, text="View\nImage")
        button("menu_defaults",   L.MENU_DEFAULTS,     "hdr_text", "slot_a_bg",   18, text="LED\nColors")
        button("menu_stub2",      L.MENU_STUB2,        "hdr_text", "btn_gray",    18, text="Config")
        button("menu_config",     L.MENU_CONFIG,       "hdr_text", "slot_b_bg",   18, text="Reagent\nPhases")
        button("menu_power",      L.MENU_POWER,        "hdr_text", "label_coral", 18, text="Power")

        # ── advanced screen (Menu → Advanced): the Menu's corners and grid ─────
        label("adv_title",        L.MENU_TITLE,        "black",   "white",       20, text="Advanced")
        button("adv_capture",     L.ADV_CAPTURE,       "hdr_text", "start_green", 18,
               text="Calibrate\nExposures")
        button("adv_test_led",    L.ADV_TEST_LED,      "hdr_text", "slot_a_bg",   18, text="Test LED")
        button("adv_cap_image",   L.ADV_CAP_IMAGE,     "hdr_text", "btn_gray",    18, text="Capture\nImage")
        button("adv_wifi",        L.ADV_WIFI,          "hdr_text", "btn_gray",    18, text="Wifi")
        button("adv_touch_cal",   L.ADV_TOUCH_CAL,     "hdr_text", "slot_b_bg",   16,
               text="Calibrate\nTouchpad")
        button("adv_cap_suite",   L.ADV_CAP_SUITE,     "hdr_text", "slot_a_bg",   18,
               text="Capture\nSuite")

        # ── LED test (Menu → Advanced → Test LED): the LED bar is the Capture
        # page's cap_led1..10, so only the title and two text lines are new.
        label("ledt_title",       L.MENU_TITLE,        "black",   "white",       20, text="LED Test")
        label("ledt_hint",        L.LEDT_HINT,         "black",   "white",       13, align="left")
        label("ledt_status",      L.LEDT_STATUS,       "black",   "white",       18, align="left")

        # ── Capture Image (Menu → Advanced → Capture Image): the LED bar is the
        # Capture page's cap_led1..10.  The rung and image-type buttons are
        # toggles the arbiter recolors.
        label("img_title",        L.MENU_TITLE,        "black",   "white",       18, text="Capture\nimage")
        label("img_rung_lbl",     L.IMG_RUNG_LBL,      "black",   "white",       12, text="Rungs")
        for i in range(8):
            r = Rect(L.IMG_RUNG1.x + i * L.IMG_RUNG_PITCH, L.IMG_RUNG1.y,
                     L.IMG_RUNG1.w, L.IMG_RUNG1.h)
            button(f"img_rung{i + 1}", r, "black", "btn_gray", 11)
        label("img_info",         L.IMG_INFO,          "black",   "white",       12, align="left")
        button("img_lbl_name",    L.IMG_LBL_NAME,      "white", "label_coral",   12, text="Name")
        field("img_fld_name",     L.IMG_FLD_NAME,      13, "field_blue")
        button("img_lbl_desc",    L.IMG_LBL_DESC,      "white", "label_coral",   12, text="Desc")
        field("img_fld_desc",     L.IMG_FLD_DESC,      12, "field_blue")
        for i in range(5):
            r = Rect(L.IMG_TYPE1.x + i * L.IMG_TYPE_PITCH, L.IMG_TYPE1.y,
                     L.IMG_TYPE1.w, L.IMG_TYPE1.h)
            button(f"img_type{i + 1}", r, "black", "btn_gray", 11)
        label("img_status",       L.IMG_STATUS,        "black",   "white",       13,
              align="left", valign="top")

        # ── Capture Suite (Menu → Advanced → Capture Suite): the LED bar is the
        # Capture page's cap_led1..10, shown but not pressable.
        label("suite_title",      L.MENU_TITLE,        "black",   "white",       18,
              text="Capture\nSuite")
        button("suite_lbl_reps",  L.SUITE_LBL_REPS,    "white", "label_coral",   12, text="Reps")
        field("suite_fld_reps",   L.SUITE_FLD_REPS,    13, "field_blue", align="center")
        label("suite_spread",     L.SUITE_SPREAD,      "black",   "white",       12, align="left")
        button("suite_lbl_name",  L.SUITE_LBL_NAME,    "white", "label_coral",   12, text="Name")
        field("suite_fld_name",   L.SUITE_FLD_NAME,    13, "field_blue")
        button("suite_lbl_desc",  L.SUITE_LBL_DESC,    "white", "label_coral",   12, text="Desc")
        field("suite_fld_desc",   L.SUITE_FLD_DESC,    12, "field_blue")
        label("suite_msg",        L.SUITE_MSG,         "black",   "white",       14, align="left")
        label("suite_status",     L.SUITE_STATUS,      "black",   "white",       14,
              align="left", valign="top")

        # ── Wifi (Menu → Advanced → Wifi): status, networks and join views ─────
        label("wifi_title",       L.MENU_TITLE,        "black",   "white",       18, text="Wifi")
        for i in range(5):
            r = Rect(L.WIFI_LINE1.x, L.WIFI_LINE1.y + i * L.WIFI_LINE_PITCH,
                     L.WIFI_LINE1.w, L.WIFI_LINE1.h)
            label(f"wifi_line{i + 1}", r, "black", "white", 14, align="left")
        label("wifi_msg",         L.WIFI_MSG,          "black",   "white",       12, align="left")
        button("wifi_networks",   L.WIFI_NETWORKS,     "hdr_text", "start_green", 18, text="Networks")
        button("wifi_radio",      L.WIFI_RADIO,        "hdr_text", "slot_a_bg",   16,
               text="Turn\nWi-Fi on")
        for i in range(4):
            r = Rect(L.WIFI_ROW1.x, L.WIFI_ROW1.y + i * L.WIFI_ROW_PITCH,
                     L.WIFI_ROW1.w, L.WIFI_ROW1.h)
            button(f"wifi_row{i + 1}", r, "black", "white", 13)
        button("wifi_up",         L.WIFI_UP,           "btn_text", "btn_gray",    18, text="▲")
        button("wifi_down",       L.WIFI_DOWN,         "btn_text", "btn_gray",    18, text="▼")
        label("wifi_list_msg",    L.WIFI_LIST_MSG,     "black",   "white",       12, align="left")
        button("wifi_connect",    L.WIFI_CONNECT,      "hdr_text", "start_green", 14, text="Connect")
        button("wifi_forget",     L.WIFI_FORGET,       "hdr_text", "label_coral", 14, text="Forget")
        button("wifi_other",      L.WIFI_OTHER,        "hdr_text", "btn_gray",    14, text="Other...")
        button("wifi_lbl_ssid",   L.WIFI_LBL_SSID,     "white", "label_coral",   12, text="Network")
        field("wifi_fld_ssid",    L.WIFI_FLD_SSID,     14, "field_blue")
        button("wifi_lbl_pass",   L.WIFI_LBL_PASS,     "white", "label_coral",   12, text="Password")
        field("wifi_fld_pass",    L.WIFI_FLD_PASS,     14, "field_blue")
        button("wifi_show",       L.WIFI_SHOW,         "black", "btn_gray",      13, text="Show")
        button("wifi_hidden",     L.WIFI_HIDDEN,       "black", "btn_gray",      13, text="Hidden")
        label("wifi_join_msg",    L.WIFI_JOIN_MSG,     "black",   "white",       13,
              align="left", valign="top")

        # ── Calibrate Touchpad (Menu → Advanced → Calibrate Touchpad) ──────────
        # The crosshairs and test marks are drawn straight onto the display
        # over these, by the arbiter.
        label("tcal_title",       L.MENU_TITLE,        "black",   "white",       18,
              text="Touchpad")
        for i in range(4):
            r = Rect(L.TCAL_LINE1.x, L.TCAL_LINE1.y + i * L.TCAL_LINE_PITCH,
                     L.TCAL_LINE1.w, L.TCAL_LINE1.h)
            label(f"tcal_line{i + 1}", r, "black", "white", 13, align="left")
        label("tcal_msg",         L.TCAL_MSG,          "black",   "white",       12,
              align="left", valign="top")
        button("tcal_calibrate",  L.TCAL_CALIBRATE,    "hdr_text", "start_green", 18,
               text="Calibrate")
        button("tcal_test",       L.TCAL_TEST,         "hdr_text", "slot_a_bg",   18, text="Test")
        label("tcal_prompt",      L.TCAL_PROMPT,       "black",   "white",       14)

        # ── config editor (Menu → Config): roles, one role, one parameter ──────
        # Built two ways — 8 grid buttons for the roles list, and 4 rows of a
        # name/value/action triple for the role and browse views — because the
        # three views never share the screen.  The arbiter decides per render
        # which set it shows.
        label("cfge_title", L.MENU_TITLE, "black", "white", 11)
        cfge_role_rows = (L.CFGE_ROW1, L.CFGE_ROW2, L.CFGE_ROW3, L.CFGE_ROW4,
                          L.CFGE_ROW5, L.CFGE_ROW6, L.CFGE_ROW7, L.CFGE_ROW8)
        for i, row_r in enumerate(cfge_role_rows, 1):
            button(f"cfge_row{i}", row_r, "hdr_text", "slot_b_bg", 16)
        cfge_rows = ((L.CFGE_LBL1, L.CFGE_FLD1, L.CFGE_BTN1),
                     (L.CFGE_LBL2, L.CFGE_FLD2, L.CFGE_BTN2),
                     (L.CFGE_LBL3, L.CFGE_FLD3, L.CFGE_BTN3),
                     (L.CFGE_LBL4, L.CFGE_FLD4, L.CFGE_BTN4))
        for i, (lbl_r, fld_r, btn_r) in enumerate(cfge_rows, 1):
            label(f"cfge_lbl{i}", lbl_r, "black", "white", 11, align="left")
            field(f"cfge_fld{i}", fld_r, 13, "field_blue")
            button(f"cfge_btn{i}", btn_r, "btn_text", "btn_gray", 13)
        button("cfge_prior",    L.CFGE_PRIOR,    "btn_text", "btn_gray", 13, text="< Prior")
        button("cfge_rollback", L.CFGE_ROLLBACK, "btn_text", "btn_gray", 13, text="Rollbk")
        button("cfge_save",     L.CFGE_SAVE,     "btn_text", "start_green", 13, text="Save")
        button("cfge_default",  L.CFGE_DEFAULT,  "btn_text", "btn_gray", 13, text="Default")
        button("cfge_next",     L.CFGE_NEXT,     "btn_text", "btn_gray", 13, text="Next >")

        # ── LED Color picker (Menu → LED Colors): edit capture.led_color_order ──
        # Two 12/10-slot rows of colour swatches (arbiter recolours each one to
        # the LED it currently represents, or hides the slot) plus four move
        # arrows between them. Face colour starts grey; the arbiter paints the
        # real swatch colour and selection border every render, the same
        # "put() then recolour" idiom the config editor's role grid uses.
        # Reuses cfge_prior/rollback/save/default/next and menu_cancel_btn/
        # menu_ok_btn for its footer/header chrome — one more screen sharing
        # that chrome, like the config editor and phases screens already do.
        label("ledpick_title", L.MENU_TITLE, "black", "white", 14, text="LED\nColors")
        ledpick_act_rows = (L.LEDPICK_ACT1, L.LEDPICK_ACT2, L.LEDPICK_ACT3,
                            L.LEDPICK_ACT4, L.LEDPICK_ACT5, L.LEDPICK_ACT6,
                            L.LEDPICK_ACT7, L.LEDPICK_ACT8, L.LEDPICK_ACT9,
                            L.LEDPICK_ACT10, L.LEDPICK_ACT11, L.LEDPICK_ACT12)
        for i, r in enumerate(ledpick_act_rows, 1):
            button(f"ledpick_act{i}", r, "black", "btn_gray", 10)
        ledpick_ina_rows = (L.LEDPICK_INA1, L.LEDPICK_INA2, L.LEDPICK_INA3,
                            L.LEDPICK_INA4, L.LEDPICK_INA5, L.LEDPICK_INA6,
                            L.LEDPICK_INA7, L.LEDPICK_INA8, L.LEDPICK_INA9,
                            L.LEDPICK_INA10)
        for i, r in enumerate(ledpick_ina_rows, 1):
            button(f"ledpick_ina{i}", r, "black", "btn_gray", 10)
        button("ledpick_arr_left",  L.LEDPICK_ARR_LEFT,  "btn_text", "btn_gray", 20, text="◀")
        button("ledpick_arr_up",    L.LEDPICK_ARR_UP,    "btn_text", "btn_gray", 20, text="▲")
        button("ledpick_arr_down",  L.LEDPICK_ARR_DOWN,  "btn_text", "btn_gray", 20, text="▼")
        button("ledpick_arr_right", L.LEDPICK_ARR_RIGHT, "btn_text", "btn_gray", 20, text="▶")
        label("ledpick_rowid",  L.LEDPICK_ROWID,  "black", "white", 12, align="left")
        label("ledpick_value1", L.LEDPICK_VALUE1, "black", "white", 12, align="left")
        label("ledpick_value2", L.LEDPICK_VALUE2, "black", "white", 12, align="left")

        # ── phases screen (Menu → Phases): the two reagent countdowns ───────────
        # Each row is label / seconds field / four step buttons; the arbiter
        # wires the steps and writes the staged value into the field.
        label("cfg_title",   L.MENU_TITLE, "black", "white", 20, text="Phases")
        label("cfg_r1_lbl",  L.CFG_LBL1,   "black", "white", 13, align="left", text="Reagent 1")
        field("cfg_r1_fld",  L.CFG_FLD1,   18, "field_blue", align="center")
        button("cfg_r1_m60", L.CFG_R1_M60, "btn_text", "btn_gray", 13, text="-60")
        button("cfg_r1_m10", L.CFG_R1_M10, "btn_text", "btn_gray", 13, text="-10")
        button("cfg_r1_p10", L.CFG_R1_P10, "btn_text", "btn_gray", 13, text="+10")
        button("cfg_r1_p60", L.CFG_R1_P60, "btn_text", "btn_gray", 13, text="+60")
        label("cfg_r2_lbl",  L.CFG_LBL2,   "black", "white", 13, align="left", text="Reagent 2")
        field("cfg_r2_fld",  L.CFG_FLD2,   18, "field_blue", align="center")
        button("cfg_r2_m60", L.CFG_R2_M60, "btn_text", "btn_gray", 13, text="-60")
        button("cfg_r2_m10", L.CFG_R2_M10, "btn_text", "btn_gray", 13, text="-10")
        button("cfg_r2_p10", L.CFG_R2_P10, "btn_text", "btn_gray", 13, text="+10")
        button("cfg_r2_p60", L.CFG_R2_P60, "btn_text", "btn_gray", 13, text="+60")
        label("cfg_hint",    L.CFG_HINT,   "black", "white", 13, align="left")
        button("cfg_restore", L.CFG_RESTORE, "btn_text", "btn_gray", 16, text="Restore")

        # ── capture screen (Menu → Advanced → Calibrate Exposures): choice form, progress,
        # result.
        # Mode + N buttons act as radio groups — the arbiter recolours the
        # selected one green and the rest gray on each render.
        label("cap_title",      L.CAP_TITLE,     "black", "white",       22, text="Capture")
        # Choice form: ten LED swatches (recoloured by the arbiter), four
        # window settings (tap a label for its help), and the action row.
        for i in range(10):
            r = Rect(L.CAP_LED1.x + i * L.CAP_LED_PITCH, L.CAP_LED1.y,
                     L.CAP_LED1.w, L.CAP_LED1.h)
            button(f"cap_led{i + 1}", r, "black", "btn_gray", 10)
        for i, layer in enumerate(("R", "Gr", "Gb", "B")):
            r = Rect(L.CAP_LAYER1.x, L.CAP_LAYER1.y + i * L.CAP_LAYER_PITCH,
                     L.CAP_LAYER1.w, L.CAP_LAYER1.h)
            button(f"cap_layer{i + 1}", r, "black", "btn_gray", 11, text=layer)
        for key, text in (("low_dn", "Low DN"), ("high_dn", "High DN"),
                          ("low_pc", "Low %"), ("high_pc", "High %"),
                          ("spacing", "Spacing")):
            button(f"cap_lbl_{key}", getattr(L, f"CAP_LBL_{key.upper()}"),
                   "white", "label_coral", 13, text=text)
            field(f"cap_fld_{key}", getattr(L, f"CAP_FLD_{key.upper()}"),
                  16, "field_blue", align="center")
        label("cap_hint", L.CAP_HINT, "black", "white", 12, align="left")
        button("cap_suite", L.CAP_SUITE, "btn_text", "start_green", 12,
               text="Calibrate\nsuite")
        button("cap_color", L.CAP_COLOR, "btn_text", "btn_gray", 12,
               text="Calibrate\ncolor")
        button("cap_show",  L.CAP_SHOW,  "btn_text", "btn_gray", 12, text="Show")
        button("cap_pad",   L.CAP_PAD,   "btn_text", "btn_gray", 12, text="Pad\nareas")
        # Show screen: mode, one-exposure stepper or one-layer buttons, the plot.
        button("show_mode_exp",   L.SHOW_MODE_EXP,   "btn_text", "btn_gray", 14,
               text="One exposure")
        button("show_mode_layer", L.SHOW_MODE_LAYER, "btn_text", "btn_gray", 14,
               text="One layer")
        button("show_prev", L.SHOW_PREV, "btn_text", "btn_gray", 18, text="◀")
        label("show_value", L.SHOW_VALUE, "black", "white", 16)
        button("show_next", L.SHOW_NEXT, "btn_text", "btn_gray", 18, text="▶")
        for i, layer in enumerate(("R", "Gr", "Gb", "B")):
            r = Rect(L.SHOW_LAYER1.x + i * L.SHOW_LAYER_PITCH, L.SHOW_LAYER1.y,
                     L.SHOW_LAYER1.w, L.SHOW_LAYER1.h)
            button(f"show_layer{i + 1}", r, "black", "btn_gray", 14, text=layer)
        label("show_hint", L.SHOW_HINT, "black", "white", 12, align="left")
        p._add("show_canvas", ImageWidget(L.SHOW_CANVAS, bg=color("black")))
        label("cap_progress",   L.CAP_PROGRESS,  "black", "white", 16, align="left")
        button("cap_back",  L.CAP_BACK,  "btn_text", "btn_gray",    16, text="Back")
        button("cap_start", L.CAP_START, "btn_text", "start_green", 18, text="START")

        # ── image viewer (Menu → View Image, Read → View Sample) ───────────────
        # One screen serving both entry points; the Read entry differs only in
        # the view box it opens at. The canvas carries the ROI overlays itself,
        # so there are no rect widgets over it.
        p._add("img_canvas", ImageWidget(L.IMG_CANVAS, bg=color("black")))
        button("img_zoom_in",  L.IMG_ZOOM_IN,  "btn_text", "btn_gray", 20, text="+")
        button("img_up",       L.IMG_UP,       "btn_text", "btn_gray", 20, text="▲")
        button("img_zoom_out", L.IMG_ZOOM_OUT, "btn_text", "btn_gray", 20, text="−")
        button("img_left",     L.IMG_LEFT,     "btn_text", "btn_gray", 20, text="◀")
        button("img_find_pad", L.IMG_FIND_PAD, "btn_text", "btn_gray", 12,
               text="Find/\nPad")
        button("img_right",    L.IMG_RIGHT,    "btn_text", "btn_gray", 20, text="▶")
        button("img_step",     L.IMG_STEP,     "btn_text", "btn_gray", 14, text="1px")
        button("img_down",     L.IMG_DOWN,     "btn_text", "btn_gray", 20, text="▼")
        button("img_reimage",  L.IMG_REIMAGE,  "btn_text", "btn_gray", 14, text="Img")
        label("img_name",      L.IMG_NAME,     "black", "white", 14)
        button("img_edit",     L.IMG_EDIT,     "btn_text", "btn_gray", 16, text="Edit")
        button("img_save",     L.IMG_SAVE,     "btn_text", "start_green", 16, text="Save")
        button("img_cancel",   L.IMG_CANCEL,   "btn_text", "btn_gray", 16, text="Cancel")
        button("img_exit",     L.IMG_EXIT,     "btn_text", "btn_gray", 16, text="Exit")

        # ── recapture options dialog (viewer's Img button) ──────────────────────
        # Cancel/Capture reuse menu_cancel_btn/menu_ok_btn (top-corner chrome).
        # The main row buttons are narrow (75px) so their labels wrap to two
        # lines; the save toggles are narrower still (42px) and use a smaller
        # size for the same reason.
        label("recap_focus_lbl",   L.RECAP_FOCUS_LBL,  "black", "white", 14,
              align="left", text="Focus")
        button("recap_focus_auto", L.RECAP_FOCUS_AUTO, "btn_text", "btn_gray", 14,
               text="Auto\nFocus")
        button("recap_focus_cfg",  L.RECAP_FOCUS_CFG,  "btn_text", "btn_gray", 14,
               text="Reread\nCfg")
        button("recap_save_focus", L.RECAP_SAVE_FOCUS, "btn_text", "btn_gray", 10,
               text="Save\nFocus")
        label("recap_exp_lbl",     L.RECAP_EXP_LBL,    "black", "white", 14,
              align="left", text="Exposure")
        button("recap_exp_sample", L.RECAP_EXP_SAMPLE, "btn_text", "btn_gray", 14,
               text="Sample\nRect")
        button("recap_exp_whole",  L.RECAP_EXP_WHOLE,  "btn_text", "btn_gray", 14,
               text="Whole\nImage")
        button("recap_save_exp",   L.RECAP_SAVE_EXP,   "btn_text", "btn_gray", 10,
               text="Save\nExp")
        label("recap_image_lbl",   L.RECAP_IMAGE_LBL,  "black", "white", 14,
              align="left", text="Save Image")
        button("recap_image_roi",   L.RECAP_IMAGE_ROI,   "btn_text", "btn_gray", 14,
               text="Bound\nROI")
        button("recap_image_whole", L.RECAP_IMAGE_WHOLE, "btn_text", "btn_gray", 14,
               text="Whole\nImage")
        button("recap_image_dark", L.RECAP_IMAGE_DARK, "btn_text", "btn_gray", 10,
               text="Dark")

        # ── modal overlay (drawn last = on top) ────────────────────────────────
        rect("modal_panel", L.MODAL_PANEL, "body_dark")
        label("modal_msg", L.MODAL_MSG, "body_text", "body_dark", 16)
        button("modal_yes", L.MODAL_YES, "btn_text", "start_green", 18)
        button("modal_no",  L.MODAL_NO,  "btn_text", "btn_gray", 18)
        button("modal_third", L.MODAL_3C, "btn_text", "btn_gray", 14)   # 3-choice modals

        for role, names in _ROLES.items():
            for name in names:
                p[name].role = role

        log.info("Pool.build: %d widgets", len(p._widgets))
        return p

    # ── Access ────────────────────────────────────────────────────────────────

    def __getitem__(self, name: str) -> Widget:
        try:
            return self._widgets[name]
        except KeyError:
            raise KeyError(f"Pool has no widget {name!r}. "
                           f"Known: {sorted(self._widgets)}") from None

    def get(self, name: str) -> Optional[Widget]:
        return self._widgets.get(name)

    @property
    def names(self) -> List[str]:
        return list(self._widgets)

    # ── Content / state (what phases call most) ────────────────────────────────

    def set(self, name: str, text: str) -> Widget:
        """
        Set a widget's primary display string, whatever its type.
        Labels take text, Buttons take a label, TextBoxes take a value.
        """
        w = self[name]
        if isinstance(w, Label):
            w.text = text
        elif isinstance(w, Button):
            w.label = text
        elif isinstance(w, TextBox):
            w.set_value(text)
        else:
            log.warning("Pool.set: %r (%s) has no text content", name, type(w).__name__)
        return w

    def enable(self, name: str, on: bool = True) -> Widget:
        w = self[name]
        w.enabled = on
        return w

    def recolor(self, name: str, bg: Optional[str] = None,
                fg: Optional[str] = None) -> Widget:
        """
        Recolour an *unstyled* widget by palette name (phases still never touch
        raw values — the pool resolves the name).  bg sets the fill, fg the
        text.  Used for status coding, e.g. the step chips and the weight
        grid's Over cell.

        A Button keeps its face in `color` and its text in `text_color`, where
        a Label or TextBox keeps them in `bg` and `color`; this maps bg/fg onto
        whichever the widget has, so callers need not know the difference.

        A styled widget (one with a role) draws from the style table and would
        ignore these colours, so recolouring one is logged as a mistake: use
        mark() instead.
        """
        w = self[name]
        if w.role:
            log.warning("Pool.recolor: %r is styled (%s) — use mark()", name, w.role)
        if isinstance(w, Button):
            if bg is not None:
                w.color = color(bg)
            if fg is not None:
                w.text_color = color(fg)
        else:
            if bg is not None:
                w.bg = color(bg)
            if fg is not None:
                w.color = color(fg)
        return w

    def mark(self, name: str, pending: Optional[bool] = None,
             valid: Optional[bool] = None) -> Widget:
        """
        State facts about a styled widget; its look follows from the style
        table when it draws.

        Args:
            name:    The widget.
            pending: True when this is what the operator should do next.
                     None leaves it as it is.
            valid:   False when the widget holds a bad entry.  None leaves it
                     as it is.

        Both reset at every hide_all(), so a phase marks only the exceptions.
        """
        w = self[name]
        if not w.role:
            log.warning("Pool.mark: %r has no style role; the mark has no effect", name)
        if pending is not None:
            w.pending = bool(pending)
        if valid is not None:
            w.valid = bool(valid)
        return w

    def on(self, name: str, callback: Optional[Callable]) -> Widget:
        """
        Wire a widget's press handler.

        Any widget carrying an `on_press` attribute qualifies — Buttons, and
        the viewer's ImageWidget, whose handler receives the tap position.
        """
        w = self[name]
        if hasattr(w, "on_press"):
            w.on_press = callback
        else:
            log.warning("Pool.on: %r (%s) takes no press handler",
                        name, type(w).__name__)
        return w

    def put(self, name: str, text: Optional[str] = None,
            on: Optional[Callable] = None, enabled: bool = True) -> Widget:
        """
        Configure a widget and show it in one call: set its text (if given),
        wire its press handler (if a Button), set enabled, make it visible.

        The set-with-show discipline: because full-clear rendering keeps a
        shown widget's last content until something sets it, a phase should
        `put()` every widget it shows so stale text can never leak between
        phases.
        """
        w = self[name]
        if text is not None:
            self.set(name, text)
        if on is not None and hasattr(w, "on_press"):
            w.on_press = on
        w.enabled = enabled
        w.visible = True
        return w

    # ── Visibility ─────────────────────────────────────────────────────────────

    def show(self, *names: str) -> None:
        for n in names:
            self[n].visible = True

    def hide(self, *names: str) -> None:
        for n in names:
            self[n].visible = False

    def hide_all(self) -> None:
        """
        Hide every widget and clear every style mark (pending=False,
        valid=True), ready for a phase to configure the next screen.
        """
        for w in self._widgets.values():
            w.visible = False
            w.pending = False
            w.valid = True

    def visible_names(self) -> List[str]:
        return [n for n, w in self._widgets.items() if w.visible]

    # ── Drawing ────────────────────────────────────────────────────────────────

    def render(self, display) -> None:
        """Full clear to the layout background, then draw every visible widget."""
        display.fill_screen(color(layout.SCREEN_BG))
        for w in self._widgets.values():
            if w.visible:
                w.invalidate()
                w.draw(display)

    def redraw(self, display, name: str) -> None:
        """Repaint one widget over its own rect (for 1 Hz updates). No-op if hidden."""
        w = self[name]
        if w.visible:
            w.draw(display)

    # ── Input routing ──────────────────────────────────────────────────────────

    def handle_touch(self, px: int, py: int, display=None) -> bool:
        """Dispatch a touch to the topmost visible, enabled widget under it."""
        for w in reversed(list(self._widgets.values())):
            if w.visible and w.enabled and w.hit_test(px, py):
                if w.handle_touch(px, py, display):
                    return True
        return False

    def focusable_widgets(self) -> List[Widget]:
        """Visible, enabled, focusable widgets in draw order (for Tab)."""
        return [w for w in self._widgets.values()
                if w.visible and w.enabled and w.focusable]

    def layout_modal_buttons(self, count: int, tall: bool = False) -> List[str]:
        """
        Position the modal panel, message and action buttons for a
        1/2/3-choice dialog and return the button widget names in order.  One
        shared set of widgets is repositioned per dialog (centred / two-across
        / three-across, or the tall panel for a list or a long reason), so
        ModalPhase never mentions pixels.
        """
        self["modal_panel"].rect = (layout.MODAL_TALL_PANEL if tall
                                    else layout.MODAL_PANEL)
        self["modal_msg"].rect = layout.MODAL_TALL_MSG if tall else layout.MODAL_MSG
        if tall and count <= 1:
            names, rects = ["modal_yes"], [layout.MODAL_TALL_ONE]
        elif tall:
            names, rects = ["modal_yes", "modal_no"], [layout.MODAL_TALL_YES,
                                                       layout.MODAL_TALL_NO]
        elif count <= 1:
            names, rects = ["modal_yes"], [layout.MODAL_ONE]
        elif count == 2:
            names, rects = ["modal_yes", "modal_no"], [layout.MODAL_YES, layout.MODAL_NO]
        else:
            names = ["modal_yes", "modal_no", "modal_third"]
            rects = [layout.MODAL_3A, layout.MODAL_3B, layout.MODAL_3C]
        for name, r in zip(names, rects):
            self[name].rect = r
        return names


# ─────────────────────────────────────────────────────────────────────────────
# Long messages in the tall modal
# ─────────────────────────────────────────────────────────────────────────────

#: Font size of the modal's message, pt: the usual dialog (as built in
#: Pool.build) and the tall one.  phases.ModalPhase sets the same sizes.
MODAL_MSG_SIZE = 16
TALL_MSG_SIZE = 13

#: Characters per line of the tall modal's message (MODAL_TALL_MSG, 256 px)
#: at 13 pt.  The Pi's font (DejaVu Sans) averages 6.5 px a character on
#: this kind of text, so 256 px holds about 39; 34 leaves room for wide
#: letters.
TALL_MSG_CHARS = 34
#: Lines of the tall modal's message at 13 pt (132 px; layout.py says
#: about 7 fit, so 7 is the limit).
TALL_MSG_LINES = 7


def wrap_tall(heading: str, text: str) -> str:
    """
    A heading line and a long reason, word-wrapped to fit the tall modal.

    A reason too long for the panel is cut, and its last line ends in
    "..."; the whole reason is in the log.

    Args:
        heading: First line, e.g. "Pre-image failed:".  Kept as is.
        text:    The reason, any length.

    Returns:
        Lines joined with newlines, at most TALL_MSG_LINES.
    """
    import textwrap
    body = textwrap.wrap(text, TALL_MSG_CHARS) or [""]
    room = TALL_MSG_LINES - 1
    if len(body) > room:
        body = body[:room]
        body[-1] = body[-1][:TALL_MSG_CHARS - 3] + "..."
    return "\n".join([heading] + body)


# ─────────────────────────────────────────────────────────────────────────────
# Self-test  (no hardware required)
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO,
                        format="%(levelname)-8s [%(name)s] %(message)s")

    from timer import TimerState

    class _MockDisplay:
        def fill_screen(self, color):
            print(f"  fill_screen #{color:04x}")
        def fill_rect(self, rect, color, **kw):
            print(f"    fill_rect ({rect.x:>3},{rect.y:>3} {rect.w:>3}x{rect.h:>2}) #{color:04x}")
        def draw_rect(self, rect, color, **kw):
            print(f"    draw_rect ({rect.x:>3},{rect.y:>3} {rect.w:>3}x{rect.h:>2}) #{color:04x}")
        def draw_text(self, text, rect, **kw):
            print(f"    draw_text {text!r:22s} ({rect.x:>3},{rect.y:>3})")
        def draw_image(self, image, x=0, y=0):
            print(f"    draw_image {image.size[0]}x{image.size[1]} at ({x:>3},{y:>3})")

    disp = _MockDisplay()
    pool = Pool.build()

    print("\n== emulate an entry-phase render ==")
    pool.hide_all()
    pool.set("title", "New Test")
    pool.set("id_fld", "AB0124")
    pool.set("user_fld", "William Olsen")
    pool.set("main_btn", "Begin")
    pool.enable("main_btn", False)          # disabled until id + user filled
    pool.show("title", "main_btn", "slot_btn",
              "id_lbl", "id_fld", "user_lbl", "user_fld",
              "test_lbl", "test_fld", "test_lot_lbl", "test_lot_fld",
              "div1", "div2", "div3",
              "prior_btn", "clock", "next_btn")
    print(f"  visible: {len(pool.visible_names())} widgets")
    pool.render(disp)

    print("\n== emulate a reagent-phase render (timer bound) ==")
    pool.hide_all()
    st = TimerState.down(120, now=1000.0)
    pool.set("title", "AB0124")
    pool.set("timer_lbl", "Remaining")
    pool["timer"].bind(st)
    pool.set("run_btn", "START")
    pool.set("instr1", "Add 2.900 g of Reagent 1")
    pool.set("wt1_init_fld", "3.450")
    pool.set("wt1_over_lbl", "+0.020")
    pool.set("wt1_targ_lbl", "2.900")
    pool.show("title", "main_btn", "slot_btn", "timer_lbl", "timer", "run_btn",
              "instr1", "chip_a", "chip_b", "chip_c",
              "wt_hdr_pack", "wt_hdr_init", "wt_hdr_final", "wt_hdr_over",
              "wt_hdr_targ",
              "wt1_row_lbl", "wt1_pack_lbl", "wt1_init_fld", "wt1_final_fld",
              "wt1_over_lbl", "wt1_targ_lbl",
              "wt2_row_lbl", "wt2_pack_lbl", "wt2_init_fld", "wt2_final_fld",
              "wt2_over_lbl", "wt2_targ_lbl",
              "prior_btn", "clock", "next_btn")
    pool.render(disp)

    print("\n== 1 Hz update: clock only ==")
    pool.set("clock", "14:32:07")
    pool.redraw(disp, "clock")

    print("\n== touch routing: press run_btn ==")
    pressed = []
    pool.on("run_btn", lambda: pressed.append(True))
    cx = layout.RUN_BTN.x + 5
    cy = layout.RUN_BTN.y + 5
    consumed = pool.handle_touch(cx, cy, disp)
    print(f"  consumed={consumed}, on_press fired={bool(pressed)}")
    assert consumed and pressed, "run_btn touch should consume and fire"

    print("\n== hidden widget ignores touch ==")
    pool.hide("run_btn")
    pressed.clear()
    consumed = pool.handle_touch(cx, cy, disp)
    print(f"  consumed={consumed}, on_press fired={bool(pressed)}")
    assert not consumed and not pressed, "hidden run_btn must not react"

    # ── image viewer ─────────────────────────────────────────────────────────
    # Runs last: it shows its own widgets and leaves them shown, and the viewer
    # controls share screen space with the reagent-phase cluster above (IMG_FIND_PAD
    # overlaps RUN_BTN), which is fine — the two screens are never both up.
    from PIL import Image

    _VIEWER = ("img_canvas", "img_zoom_in", "img_up", "img_zoom_out",
               "img_left", "img_find_pad", "img_right",
               "img_step", "img_down", "img_reimage", "img_name",
               "img_edit", "img_save", "img_cancel", "img_exit")

    print("\n== emulate an image-viewer render (no image yet) ==")
    pool.hide_all()
    pool.set("img_name", "sample")
    pool.show(*_VIEWER)
    print(f"  visible: {len(pool.visible_names())} widgets")
    pool.render(disp)     # canvas paints as flat bg until an image arrives

    print("\n== the same render with a composed canvas ==")
    canvas = layout.IMG_CANVAS
    pool["img_canvas"].set_image(Image.new("RGB", (canvas.w, canvas.h), "navy"))
    pool.redraw(disp, "img_canvas")

    print("\n== viewer layout checks ==")
    # The 13 controls must tile the right column exactly, and none may overlap
    # the canvas — a control under the image would be unreachable.
    controls = [pool[n].rect for n in _VIEWER if n != "img_canvas"]
    covered = sum(r.w * r.h for r in controls)
    column = (layout.SCREEN_W - canvas.w) * layout.SCREEN_H
    print(f"  canvas {canvas.w}x{canvas.h}   controls {len(controls)}   "
          f"covered {covered} of {column} px in the right column")
    assert covered == column, f"right column not tiled: {covered} != {column}"
    for r in controls:
        assert r.x >= canvas.right, f"control at x={r.x} overlaps the canvas"
        assert r.right <= layout.SCREEN_W and r.bottom <= layout.SCREEN_H, \
            f"control {r} runs off screen"
    for i, a in enumerate(controls):
        for b in controls[i + 1:]:
            overlap = (a.x < b.right and b.x < a.right
                       and a.y < b.bottom and b.y < a.bottom)
            assert not overlap, f"controls overlap: {a} and {b}"
    # Every control must be big enough to hit with a finger.
    for name in _VIEWER:
        if name == "img_canvas" or name == "img_name":
            continue
        r = pool[name].rect
        assert r.w >= 40 and r.h >= 40, f"{name} is only {r.w}x{r.h}"
    print("  tiled exactly, no overlaps, every button >= 40x40")

    print("\n== touch routing: every viewer control is reachable ==")
    for name in _VIEWER:
        if name in ("img_canvas", "img_name"):
            continue
        hits = []
        pool.on(name, lambda n=name: hits.append(n))
        r = pool[name].rect
        assert pool.handle_touch(r.x + r.w // 2, r.y + r.h // 2, disp), name
        assert hits == [name], f"{name} press routed to {hits}"
    print(f"  all {len(_VIEWER) - 2} buttons route to themselves")

    print("\n== config editor: rows and footer are laid out clear of each other ==")
    # The role view draws a name over a value in the left column with an action
    # button beside them; the roles/history views draw one full-width button in
    # the same space.  The two never share the screen, so ROW is allowed to
    # cover LBL/FLD/BTN — but nothing may cross a row boundary or the footer.
    _footer = [pool[n].rect for n in ("cfge_prior", "cfge_rollback", "cfge_save",
                                      "cfge_default", "cfge_next")]
    # The roles view fills its 8 buttons row-major, two to a screen row, so the
    # screen row that LBL/FLD/BTN i share is ROW 2i-1 (that row's left button),
    # not ROW i.
    _rows = []
    for i in (1, 2, 3, 4):
        row = pool[f"cfge_row{2 * i - 1}"].rect
        lbl, fld, btn = (pool[f"cfge_{p}{i}"].rect for p in ("lbl", "fld", "btn"))
        for part in (lbl, fld, btn):
            assert row.y <= part.y and part.bottom <= row.bottom, \
                f"cfge row {i}: {part} escapes {row}"
        assert lbl.bottom <= fld.y, f"cfge row {i}: name overlaps its value"
        assert fld.right <= btn.x, f"cfge row {i}: value overlaps its button"
        _rows.append(row)
    for a, b in zip(_rows, _rows[1:]):
        assert a.bottom <= b.y, f"cfge rows overlap: {a} and {b}"
    assert _rows[-1].bottom <= _footer[0].y, "cfge row 4 runs into the footer"
    for a, b in zip(_footer, _footer[1:]):
        assert a.right <= b.x, f"cfge footer buttons overlap: {a} and {b}"
    assert _footer[-1].right <= layout.SCREEN_W, "cfge footer runs off screen"
    assert _footer[-1].bottom <= layout.SCREEN_H, "cfge footer runs off screen"
    # Five across leaves each footer button under the 40 px the viewer's pad
    # gets; 62 x 33 is the floor a finger still lands on reliably.
    for r in _footer:
        assert r.w >= 60 and r.h >= 33, f"cfge footer button is only {r.w}x{r.h}"
    print(f"  4 rows y{_rows[0].y}..{_rows[-1].bottom}, "
          f"footer y{_footer[0].y}..{_footer[-1].bottom}, no overlaps")

    print("\n== reagent weight grid: two rows of five cells, clear of the footer ==")
    # The grid is the bottom band of the reagent screens, so the two things
    # that can go wrong are a cell escaping its row and row 2 running into the
    # footer.  Cells are touch targets that open an entry field, so their width
    # is checked too.
    _hdr = [pool[n].rect for n in ("wt_hdr_pack", "wt_hdr_init", "wt_hdr_final",
                                   "wt_hdr_over", "wt_hdr_targ")]
    _wt_rows = []
    for i in (1, 2):
        cells = [pool[f"wt{i}_{n}"].rect
                 for n in ("row_lbl", "pack_lbl", "init_fld", "final_fld",
                           "over_lbl", "targ_lbl")]
        for a, b in zip(cells, cells[1:]):
            assert a.right <= b.x, f"wt row {i}: {a} overlaps {b}"
            assert a.y == b.y and a.h == b.h, f"wt row {i}: {a} is off the row"
        assert cells[-1].right <= layout.SCREEN_W, f"wt row {i} runs off screen"
        _wt_rows.append(cells)
    for a, b in zip(_wt_rows[0], _wt_rows[1]):
        assert a.x == b.x and a.w == b.w, "wt rows are not in the same columns"
    assert _hdr[0].bottom <= _wt_rows[0][0].y, "wt headings overlap row 1"
    assert _wt_rows[0][0].bottom <= _wt_rows[1][0].y, "wt rows overlap"
    assert _wt_rows[1][0].bottom <= pool["prior_btn"].rect.y, \
        "wt row 2 runs into the footer"
    assert pool["instr1"].rect.bottom <= _hdr[0].y, \
        "instr1 runs into the weight grid"
    # Packet (cell 1) is a narrow calculated cell; the four after it need
    # room for "+0.020" at 14 pt (about 52 px) and are touch targets.
    for c in _wt_rows[0][2:]:
        assert c.w >= 56, f"wt cell is only {c.w} px wide"
    # The pre-image screen's two message boxes sit side by side in instr1's
    # band, so they must not overlap each other or the grid headings.
    _il, _ir = pool["instr_l"].rect, pool["instr_r"].rect
    assert _il.right <= _ir.x, "instr_l overlaps instr_r"
    assert _il.y == _ir.y == pool["instr1"].rect.y, "instr_l/r are off instr1's band"
    assert max(_il.bottom, _ir.bottom) <= _hdr[0].y, "instr_l/r run into the grid"
    assert _ir.right <= layout.SCREEN_W, "instr_r runs off screen"
    # Each heading sits over the column it names.
    for h, c in zip(_hdr, _wt_rows[0][1:]):
        assert h.x == c.x and h.w == c.w, f"heading {h} is not over {c}"
    print(f"  2 rows y{_wt_rows[0][0].y}..{_wt_rows[1][0].bottom}, "
          f"headings y{_hdr[0].y}, footer y{pool['prior_btn'].rect.y}, no overlaps")

    print("\n== palette: ROI overlay colours unpack to RGB ==")
    from palette import PALETTE, rgb888, unpack565
    assert unpack565(0xFFFF) == (255, 255, 255), unpack565(0xFFFF)
    assert unpack565(0x0000) == (0, 0, 0)
    roi_names = ("roi_idle", "roi_selected", "roi_edit", "roi_edge")
    seen = {}
    for n in roi_names:
        assert n in PALETTE, f"palette is missing {n}"
        seen[n] = rgb888(n)
        print(f"  {n:14s} #{PALETTE[n]:04x} -> {seen[n]}")
    assert len(set(seen.values())) == 4, "the four ROI colours must be distinct"

    print("\n== all pool self-tests passed ==")
