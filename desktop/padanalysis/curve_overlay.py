"""
curve_overlay.py -- lay one strip's curves over another's and move them by
hand to see how well they match.

Started 2026-11-19 at Bill's request, for the yellow/orange/brown study
(color_study.py, steps 3i-3k).

What it shows
-------------
Two sets of curves on one graph:
  - the FIXED set (solid lines), from the first source named;
  - the ADJUSTABLE set (dashed lines), from the second source named.
A source is a strip (e.g. C1058) or one third of a strip (C1052:dark,
C1052:light; the darkest or lightest third of its interior pixels, sorted by
each pixel's average A over all channels, as color_study.thirds_3k).

A = -log10(post-image / the strip's own pre-image lined up), per pixel and
channel.  Bigger = darker, more dye.  A channel is one LED with one camera
layer, e.g. cyan.Gr.

Two kinds of curve (--mode):
  sorted     (default) one curve per channel: the source's interior pixels
             sorted darkest first.  x = pixel rank as a fraction (0 =
             darkest pixel, 1 = lightest), y = A.  One layer per LED (the
             least noisy), and only channels whose median A is at least 3 x
             the per-pixel camera noise in either source.  Line colors: the
             LED's own color.  As color_3k_sorted.png.
  signature  one curve per source: its mean A per channel, channels in LED
             order (violet to photo_red).  x = channel; the x sliders do
             nothing in this mode.  As color_3k_signature_wavelength.png.

Moving the adjustable set
-------------------------
Four sliders move the adjustable set:
  x shift, y shift   slide the whole set sideways / up and down;
  x scale, y scale   stretch it.
The "scale about" switch says what the stretching is measured from:
  zero (default)     x' = x scale * x + x shift,  y' = y scale * y + y shift.
                     This is the form of the 3j/3k fits: C1055 = 0.83 x
                     C1058 + 0.116 A is y scale 0.83, y shift 0.116 with
                     C1058 adjustable.
  match point        x' = x0 + x scale * (x - x0) + x shift, and the same
                     for y, where (x0, y0) is the match point's starting
                     place.  Stretching then leaves the match point where
                     it is, so a point you have lined up stays lined up.
The match point (black cross) is a point of the adjustable set.  Drag it
with the mouse to move the set; the shift sliders follow.
The readout under the graph always gives the zero form, y' = a * y + b
(and x' = ... in sorted mode), and the mismatch:
the rms difference, in thousandths of A (mA), between each fixed curve and
the moved adjustable curve of the same channel, over the x range where
both exist.  "Reset" puts everything back.

Run (from desktop/padanalysis):
  ../../.venv/bin/python3 curve_overlay.py C1055 C1058
  ../../.venv/bin/python3 curve_overlay.py C1052:dark C1052:light
  ../../.venv/bin/python3 curve_overlay.py C1055 C1058 --mode signature
  ../../.venv/bin/python3 curve_overlay.py C1055 C1058 --save fig/x.png
  ../../.venv/bin/python3 curve_overlay.py C1055 C1058 \
      --set "y scale=0.83" --save fig/x.png
--set gives starting slider values (names as on the sliders); --save draws
the graph once (no window) and writes it to the file named.

Only strips with a full 9-LED pre-image work (color_study.data_3f reads
them; e.g. C1052-C1058).
"""

import argparse
import sys

import numpy as np

import analysis_1 as a1
import color_study as cst

#: Starting value and range of each slider: (start, low, high).
SLIDERS = {"x shift": (0.0, -0.5, 0.5), "y shift": (0.0, -0.4, 0.4),
           "x scale": (1.0, 0.3, 3.0), "y scale": (1.0, 0.2, 3.0)}
#: A channel is drawn in sorted mode if its median A is at least this many
#: times the per-pixel camera noise in either source (as color_study.SIG_3K).
SIG = cst.SIG_3K
#: How close (as a fraction of the axes' width) a mouse press must be to
#: the match point to pick it up.
PICK = 0.03


def parse_source(text):
    """'C1052' -> ('C1052', None); 'C1052:dark' -> ('C1052', 'dark')."""
    s, _, part = text.partition(":")
    if part not in ("", "dark", "light"):
        sys.exit(f"unknown part '{part}' in {text}: use dark or light")
    return s, part or None


def load(sources):
    """
    The pixels of each source.

    Args:
        sources: list of (sample, part), part None, 'dark' or 'light'.

    Returns:
        (names, sigma, X): channel names; per-pixel camera noise per
        channel (A); dict source text -> array (pixels, channels) of A.
    """
    samples = sorted({s for s, _ in sources})
    keep, _, d = cst.data_3f({s: s for s in samples})
    names = [a1.cell_name(c) for c in keep]
    X = {}
    for s, part in sources:
        x = d["X"][d["sample"] == s]
        if part:
            dark, light = cst.thirds_3k(x)
            x = x[dark if part == "dark" else light]
        X[s + (f":{part}" if part else "")] = x
    a1.close_all()
    return names, d["sigma"], X, keep


def curves(mode, names, sigma, X, keep, fixed, moving):
    """
    The curves to draw.

    Returns:
        list of dict: label, color, x (array), yf (fixed source's y),
        ym (adjustable source's y), xm (adjustable source's x).  In sorted
        mode one per channel; in signature mode one per source, with the
        other source's y left None.
    """
    out = []
    if mode == "signature":
        x = np.arange(len(names), dtype=float)
        for src, key in ((fixed, "yf"), (moving, "ym")):
            m = X[src].mean(0)
            out.append(dict(label=src, color=cst.line_color(list(m), names),
                            x=x, xm=x, yf=m if key == "yf" else None,
                            ym=m if key == "ym" else None))
        return out
    for c in cst.one_layer_per_led(keep, sigma):
        k = keep.index(c)
        yf = np.sort(X[fixed][:, k])[::-1]
        ym = np.sort(X[moving][:, k])[::-1]
        if max(np.median(yf), np.median(ym)) < SIG * sigma[k]:
            continue
        out.append(dict(label=names[k], color=cst.LED_HUE[c[0]],
                        x=(np.arange(len(yf)) + 0.5) / len(yf),
                        xm=(np.arange(len(ym)) + 0.5) / len(ym),
                        yf=yf, ym=ym))
    return out


def mismatch(cv, piv, p, signature):
    """
    Rms difference (A) between each fixed curve and the moved adjustable
    curve of the same channel, the moved curve read at the fixed curve's x
    by straight-line interpolation, over the x range both cover.  In
    signature mode (signature True), the two sources' lines are compared
    channel by channel.
    """
    diffs = []
    if signature:
        yf = [c["yf"] for c in cv if c["yf"] is not None][0]
        ym = [c["ym"] for c in cv if c["ym"] is not None][0]
        return float(np.sqrt(np.mean((yf - move_y(ym, piv[1], p)) ** 2)))
    for c in cv:
        xm = move_x(c["xm"], piv[0], p)
        ym = move_y(c["ym"], piv[1], p)
        order = np.argsort(xm)
        ok = (c["x"] >= xm.min()) & (c["x"] <= xm.max())
        if ok.sum() < 2:
            continue
        diffs.append(c["yf"][ok] - np.interp(c["x"][ok], xm[order],
                                             ym[order]))
    if not diffs:
        return float("nan")
    return float(np.sqrt(np.mean(np.concatenate(diffs) ** 2)))


def move_x(x, px, p):
    """x' = px + x scale * (x - px) + x shift; px = the point the
    stretching is measured from (0, or the match point's starting x)."""
    return px + p["x scale"] * (x - px) + p["x shift"]


def move_y(y, py, p):
    """y' = py + y scale * (y - py) + y shift (as move_x)."""
    return py + p["y scale"] * (y - py) + p["y shift"]


def main(argv=None):
    """Read the two sources, draw the graph, and wire up the controls."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("fixed", help="fixed source, e.g. C1055 or C1052:dark")
    ap.add_argument("moving", help="adjustable source")
    ap.add_argument("--mode", choices=("sorted", "signature"),
                    default="sorted")
    ap.add_argument("--about", choices=("zero", "match"), default="zero",
                    help="stretch about zero (default) or the match point")
    ap.add_argument("--set", default="",
                    help="starting slider values, e.g. "
                         "'y scale=0.83,y shift=0.05'")
    ap.add_argument("--save", help="draw once without a window and save "
                                   "to this file")
    args = ap.parse_args(argv)
    import matplotlib
    if args.save:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.widgets import Button, RadioButtons, Slider

    srcs = [parse_source(args.fixed), parse_source(args.moving)]
    names, sigma, X, keep = load(srcs)
    fixed, moving = args.fixed, args.moving
    cv = curves(args.mode, names, sigma, X, keep, fixed, moving)
    sig_mode = args.mode == "signature"

    # match point: middle of the x range, on the adjustable set's mean curve
    if sig_mode:
        ym_all = [c["ym"] for c in cv if c["ym"] is not None][0]
        x0 = float(len(names) // 2)
        y0 = float(ym_all[int(x0)])
    else:
        x0 = 0.5
        y0 = float(np.mean([np.interp(x0, c["xm"], c["ym"]) for c in cv]))

    fig = plt.figure(figsize=(11, 8.5))
    ax = fig.add_axes([0.08, 0.41, 0.72, 0.52])
    lines = []
    for c in cv:
        if c["yf"] is not None:
            ax.plot(c["x"], c["yf"], "-", color=c["color"], lw=1.8,
                    label=f"{c['label']} (fixed)" if sig_mode
                    else c["label"])
        if c["ym"] is not None:
            ln, = ax.plot(c["xm"], c["ym"], "--", color=c["color"], lw=1.8,
                          label=f"{c['label']} (adjustable)" if sig_mode
                          else None)
            lines.append((ln, c))
    pt, = ax.plot([x0], [y0], "k+", ms=16, mew=2.5, zorder=5,
                  label="match point (drag)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1.01, 1.0))
    ax.set_ylabel("A (bigger = darker)")
    if sig_mode:
        ax.set_xticks(np.arange(len(names)))
        ax.set_xticklabels(names, rotation=70, fontsize=7)
    else:
        ax.set_xlabel("pixel rank, darkest first (fraction of the "
                      "source's interior pixels)")
    ax.set_title(f"fixed {fixed} (solid)  vs  adjustable {moving} "
                 f"(dashed): {args.mode} curves", fontsize=10)
    ax.autoscale(False)
    xl, yl = ax.get_xlim(), ax.get_ylim()
    ax.set_xlim(xl[0] - 0.1 * (xl[1] - xl[0]), xl[1] + 0.1 * (xl[1] - xl[0]))
    ax.set_ylim(yl[0] - 0.15 * (yl[1] - yl[0]), yl[1] + 0.15 * (yl[1] - yl[0]))
    readout = fig.text(0.08, 0.01, "", fontsize=9, family="monospace")

    start = {}
    for item in filter(None, args.set.split(",")):
        k, _, v = item.partition("=")
        if k.strip() not in SLIDERS:
            sys.exit(f"--set: unknown slider '{k.strip()}'")
        start[k.strip()] = float(v)
    sl = {}
    for i, (nm, (v0, lo, hi)) in enumerate(SLIDERS.items()):
        sax = fig.add_axes([0.16, 0.25 - 0.045 * i, 0.55, 0.03])
        sl[nm] = Slider(sax, nm, lo, hi, valinit=start.get(nm, v0))
        if sig_mode and nm.startswith("x"):
            sl[nm].set_active(False)
            sax.set_alpha(0.3)

    def params():
        return {k: s.val for k, s in sl.items()}

    about = {"match": args.about == "match"}

    def pivot():
        """The point stretching is measured from: (0, 0) or (x0, y0)."""
        return (x0, y0) if about["match"] else (0.0, 0.0)

    def redraw(_=None):
        p = params()
        piv = pivot()
        for ln, c in lines:
            ln.set_data(move_x(c["xm"], piv[0], p) if not sig_mode
                        else c["xm"], move_y(c["ym"], piv[1], p))
        pt.set_data([x0 if sig_mode else move_x(x0, piv[0], p)],
                    [move_y(y0, piv[1], p)])
        a = p["y scale"]
        b = piv[1] * (1 - a) + p["y shift"]
        xa = p["x scale"]
        xb = piv[0] * (1 - xa) + p["x shift"]
        mm = mismatch(cv, piv, p, sig_mode)
        readout.set_text(
            f"from zero:  y' = {a:.3f} * y {b:+.3f} A"
            + ("" if sig_mode else f"     x' = {xa:.3f} * x {xb:+.3f}")
            + f"\nmismatch (rms, fixed minus moved): {mm * 1000:.1f} mA"
            + f"     match point started at x = {x0:.2f}, y = {y0:.3f} A"
            + f"\nscales measured from: "
            + ("the match point" if about["match"] else "zero"))
        fig.canvas.draw_idle()

    for s in sl.values():
        s.on_changed(redraw)

    rax = fig.add_axes([0.82, 0.17, 0.14, 0.09])
    rax.set_title("scale about", fontsize=9)
    radio = RadioButtons(rax, ("zero", "match point"),
                         active=1 if about["match"] else 0)

    def set_about(label):
        about["match"] = label == "match point"
        redraw()

    radio.on_clicked(set_about)
    bax = fig.add_axes([0.84, 0.115, 0.08, 0.04])
    reset = Button(bax, "Reset")
    reset.on_clicked(lambda _: [s.reset() for s in sl.values()])

    drag = {"on": False}

    def press(ev):
        if ev.inaxes is not ax or ev.xdata is None:
            return
        px, py = pt.get_data()
        w = np.diff(ax.get_xlim())[0]
        h = np.diff(ax.get_ylim())[0]
        if abs(ev.xdata - px[0]) < PICK * w and \
                abs(ev.ydata - py[0]) < 2 * PICK * h:
            drag["on"] = True

    def motion(ev):
        if not drag["on"] or ev.inaxes is not ax or ev.xdata is None:
            return
        # shift = where the mouse is minus where the stretched point would
        # sit with no shift
        p0 = dict(params(), **{"x shift": 0.0, "y shift": 0.0})
        piv = pivot()
        if not sig_mode:
            sl["x shift"].set_val(float(np.clip(
                ev.xdata - move_x(x0, piv[0], p0),
                *SLIDERS["x shift"][1:])))
        sl["y shift"].set_val(float(np.clip(
            ev.ydata - move_y(y0, piv[1], p0), *SLIDERS["y shift"][1:])))

    def release(_):
        drag["on"] = False

    fig.canvas.mpl_connect("button_press_event", press)
    fig.canvas.mpl_connect("motion_notify_event", motion)
    fig.canvas.mpl_connect("button_release_event", release)
    redraw()
    if args.save:
        fig.savefig(args.save, dpi=100)
        print(f"saved {args.save}")
        return 0
    fig._keep = (sl, reset, radio)          # keep the widgets alive
    plt.show()
    return 0


if __name__ == "__main__":
    sys.exit(main())
