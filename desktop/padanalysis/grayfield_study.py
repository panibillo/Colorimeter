"""
grayfield_study.py -- gray-paper captures for flat-field coverage of every
Bayer layer (Bill, 2026-11-22).

Question: the flat-field models (`analysis_1.models`) exist only for the
layers the LED reaches well; 15 layers have none, so they cannot be used in
the color study.  captures/gray001.h5 .. gray005.h5 replace the cassette
with a piece of gray paper that matches the gray1 and gray2 chips.  Do they
hold a usable exposure for every LED and layer?  Decision it can change:
which layers get a flat-field model.  Step 2 fits them here rather than in
`devdesk/flatfield_pool.py`, which needs several placements of a card over
the whole field and a capture cropped larger than its fit bound.  Ends when every layer is either covered or
shown to need a new capture.

Steps (in `run()`):
  1  levels   per LED x layer x exposure: dark-corrected median, 99.9th
              percentile and clipped share over the whole bound, and the
              medians in gray1, gray2 and sample.  Usable = no clipped
              pixel in the bound (raw >= analysis_1.SATURATED_DN) and a
              bound median of at least analysis_1.MIN_SIGNAL_DN -- the same
              screens `analysis_1.rung_verdict` applies to a strip.
     show_rois  the white image with the gray1, gray2 and sample ROIs, and
              the sample ROI grown by 10 % and 20 % of its size on each side.
  1b levels_reps  gray011 (4 repeats per exposure, up to 4 exposures per
              LED): photos grouped by the exposure_us the camera APPLIED,
              the brightest unclipped group of >= MIN_REPS photos per layer.
  2  fits_gray  gray011: a polynomial per LED x layer (36) over the gray
              paper and the two chips, degree chosen by leaving out one
              region at a time (gray1, gray2, the sample ROI +20 %); compared
              with the models in force.  Results in grayfield_out/
              fits_gray011.json; NOT written to the database.

Units: DN = raw camera counts (10-bit, 0-1023) minus the dark level
(64.0 DN in these files); bigger = brighter.  Coordinates are bound-crop
Bayer-layer pixels (half the stream resolution; `analysis_1` docstring).
"""
import sys
from pathlib import Path

import numpy as np

import analysis_1 as a1
import probe

HERE = Path(__file__).resolve().parent
FIG = HERE / "fig"

#: The gray-paper captures (2026-11-22, suites 20261122_1445 .. _1452).
FILES = ("gray001", "gray002", "gray003", "gray004", "gray005")
#: Gray paper again, 4 repeats per exposure (2026-11-22, suite 1703).
FILE_REPS = "gray011"
#: Layers in Bayer order.
LAYERS = ("B", "Gb", "Gr", "R")
#: The ROIs drawn, with their colors in the figure.
ROIS = {"gray1": "tab:blue", "gray2": "tab:orange", "sample": "tab:red"}
#: How far each side of the sample ROI is moved out, as a share of the
#: ROI's own width (left/right) or height (top/bottom).
GROW = (0.10, 0.20)
#: Fewest photos a group needs to count as a set of repeats in
#: `levels_reps` (the capture protocol takes 4 at each exposure).
MIN_REPS = 4


def rect_mask(shape, r):
    """Boolean mask (rows, cols) of a layer-grid rect r = (x, y, w, h)."""
    x, y, w, h = r
    m = np.zeros(shape, bool)
    m[y:y + h, x:x + w] = True
    return m


def levels(f):
    """
    Signal levels of every LED, layer and exposure in one capture.

    Args:
        f: capture name, e.g. "gray001".

    Returns:
        list of dict, one per (led, layer): led, layer, best (the brightest
        usable exposure label, or None), best_us, and rungs: list of dict
        (label, exposure_us, med and p999 = median and 99.9th percentile of
        DN over the bound, clip = share of bound pixels clipped, roi =
        {gray1, gray2, sample: median DN}), or 'not stored'.
    """
    c = probe.Capture(f)
    out = []
    shape = None
    for led in c.leds:
        for lay in LAYERS:
            best, rungs = None, []
            for lab in c.labels(led):
                got = c.layer(led, lab, lay)
                if got is None:
                    rungs.append(dict(label=lab, stored=False))
                    continue
                sig, raw = got
                if shape is None:
                    shape = sig.shape
                    masks = {n: rect_mask(shape, c.rects[n]) for n in ROIS}
                clip = float((raw >= a1.SATURATED_DN).mean())
                med = float(np.median(sig))
                rungs.append(dict(
                    label=lab, stored=True, exposure_us=c.exposure_us(led, lab),
                    med=med, p999=float(np.percentile(sig, 99.9)), clip=clip,
                    roi={n: float(np.median(sig[m])) for n, m in masks.items()}))
                if clip == 0 and med >= a1.MIN_SIGNAL_DN and \
                        (best is None or med > best[1]):
                    best = (lab, med)
            out.append(dict(led=led, layer=lay,
                            best=best[0] if best else None,
                            best_us=c.exposure_us(led, best[0]) if best else None,
                            rungs=rungs))
    c.reader.close()
    return out


def summarize_levels(rows, f):
    """Print one line per LED x layer: verdict, then each exposure."""
    print(f"\n{f}: DN = raw - dark; usable = no clipped pixel in the bound "
          f"and median >= {a1.MIN_SIGNAL_DN:g} DN")
    print(f"  {'channel':14s} {'usable at':16s} per exposure_us: median DN, "
          f"clipped % of bound")
    for r in rows:
        b = f"{r['best']} ({r['best_us']} us)" if r["best"] else "NONE"
        parts = [f"{q['exposure_us']}: {q['med']:.0f}, {100 * q['clip']:.0f}%"
                 if q["stored"] else f"{q['label']}: not stored"
                 for q in r["rungs"]]
        print(f"  {r['led'] + '.' + r['layer']:14s} {b:16s} " + " | ".join(parts))


def levels_reps(f):
    """
    Like `levels`, for a capture with repeat photos: the photos of one LED
    are grouped by the exposure_us the camera applied (`led_metadata`
    'applied_exposures_us'; the requested value if absent), and a group is
    usable for a layer only if it holds at least MIN_REPS photos, every
    photo stores that layer, and none has a clipped pixel in the bound; its
    level is the median over the bound of the photos' mean.
    The usable group with the highest level wins (Bill, 2026-11-22: "the
    most exposed set of reps that is not over-exposed").

    Returns:
        list of dict, one per (led, layer): led, layer, best_us (or None),
        best_med (DN), n (photos in the winning group), groups: list of
        dict(exposure_us, n_stored, med (DN, mean of the photos), clip
        (largest clipped share of the bound in any photo)).
    """
    c = probe.Capture(f)
    out = []
    for led in c.leds:
        # group by the exposure the camera APPLIED (led_metadata), not the
        # one requested (the layer attribute): in gray011 they differ for
        # some photos, e.g. red requested 116356 us, applied 58172 us
        app = c.led_metadata(led).get("applied_exposures_us") or {}
        byus = {}
        for lab in c.labels(led):
            us = int(app.get(lab, c.exposure_us(led, lab)))
            byus.setdefault(us, []).append(lab)
        for lay in LAYERS:
            best, groups = None, []
            for us in sorted(byus):
                got = [c.layer(led, lab, lay) for lab in byus[us]]
                got = [g for g in got if g is not None]
                if not got:
                    groups.append(dict(exposure_us=us, n_stored=0))
                    continue
                clip = max(float((raw >= a1.SATURATED_DN).mean())
                           for _, raw in got)
                med = float(np.median(np.mean([s for s, _ in got], 0)))
                groups.append(dict(exposure_us=us, n_stored=len(got),
                                   n=len(byus[us]), med=med, clip=clip))
                if len(got) == len(byus[us]) >= MIN_REPS and clip == 0 and \
                        med >= a1.MIN_SIGNAL_DN and \
                        (best is None or med > best[1]):
                    best = (us, med, len(got))
            out.append(dict(led=led, layer=lay,
                            best_us=best[0] if best else None,
                            best_med=best[1] if best else None,
                            n=best[2] if best else 0, groups=groups))
    c.reader.close()
    return out


def summarize_reps(rows, f):
    """Print one line per LED x layer: verdict, then each exposure group."""
    print(f"\n{f}: photos grouped by applied exposure_us; usable = >= {MIN_REPS} photos, all "
          f"stored, none clipped in the bound, median >= "
          f"{a1.MIN_SIGNAL_DN:g} DN")
    print(f"  {'channel':14s} {'usable at':22s} per exposure_us: photos "
          f"stored, median DN, worst clipped %")
    for r in rows:
        b = (f"{r['best_us']} us, {r['best_med']:.0f} DN" if r["best_us"]
             else "NONE")
        parts = [f"{g['exposure_us']}: {g['n_stored']}/{g['n']}, "
                 f"{g['med']:.0f}, {100 * g['clip']:.0f}%" if g["n_stored"]
                 else f"{g['exposure_us']}: not stored" for g in r["groups"]]
        print(f"  {r['led'] + '.' + r['layer']:14s} {b:22s} " +
              " | ".join(parts))


def _grown(r, g):
    """Rect r = (x, y, w, h) with each side moved out by g x its size."""
    x, y, w, h = r
    return (x - g * w, y - g * h, w * (1 + 2 * g), h * (1 + 2 * g))


def show_rois(f="gray001", savefig=True):
    """
    Left: the white-LED image of `f` as a color picture (R, mean of Gb and
    Gr, B layers, each dark-corrected and scaled to its own 99.5th
    percentile; display only), with the gray1, gray2 and sample ROIs.
    Right: the same picture around the sample ROI, with the ROI grown by
    10 % and 20 % of its size on each side.
    """
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    c = probe.Capture(f)
    lab = c.labels("white")[0]
    us = c.exposure_us("white", lab)
    lay = {k: c.layer("white", lab, k)[0] for k in LAYERS}
    rgb = np.dstack([lay["R"], (lay["Gb"] + lay["Gr"]) / 2, lay["B"]])
    rgb = np.clip(rgb / np.percentile(rgb, 99.5, axis=(0, 1)), 0, 1)
    rects = {n: c.rects[n] for n in ROIS}
    c.reader.close()

    fig, axs = plt.subplots(1, 2, figsize=(13, 4.8),
                            gridspec_kw=dict(width_ratios=[1.75, 1]))
    ax = axs[0]
    ax.imshow(rgb, interpolation="nearest")
    for n, col in ROIS.items():
        x, y, w, h = rects[n]
        ax.add_patch(Rectangle((x - .5, y - .5), w, h, fill=False, ec=col,
                               lw=1.5))
        ax.text(x + w / 2, y - 2, f"{n} ({w}x{h})", color=col, ha="center",
                va="bottom", fontsize=9, fontweight="bold")
    ax.set_title(f"{f} white {lab} ({us} us), measurement section: "
                 f"color picture with the three ROIs", fontsize=10)
    ax.set_xlabel("column, layer px (bound crop)")
    ax.set_ylabel("row, layer px")

    ax = axs[1]
    x, y, w, h = rects["sample"]
    ax.imshow(rgb, interpolation="nearest")
    styles = [(0.0, "-", "sample ROI")] + [
        (g, "--" if i == 0 else ":", f"+{g:.0%} each side") for i, g in
        enumerate(GROW)]
    for g, ls, txt in styles:
        gx, gy, gw, gh = _grown(rects["sample"], g)
        ax.add_patch(Rectangle((gx - .5, gy - .5), gw, gh, fill=False,
                               ec="tab:red", ls=ls, lw=1.5,
                               label=f"{txt}: {gw:.1f} x {gh:.1f} px"))
    m = 0.45 * w
    ax.set_xlim(x - m - .5, x + w + m - .5)
    ax.set_ylim(y + h + m - .5, y - m - .5)
    ax.legend(loc="lower center", fontsize=8, framealpha=0.85)
    ax.set_title(f"{f} white, sample ROI grown on each side", fontsize=10)
    ax.set_xlabel("column, layer px")
    fig.tight_layout()
    if savefig:
        FIG.mkdir(exist_ok=True)
        out = FIG / f"grayfield_rois_{f}.png"
        fig.savefig(out, dpi=130, bbox_inches="tight")
        (out.with_suffix(".txt")).write_text(NOTE_ROIS.format(f=f, us=us))
        print("wrote", out)
    return fig


NOTE_ROIS = """\
grayfield_rois_{f}.png  (grayfield_study.show_rois)

What it shows: the white-LED photo of capture {f} ({us} us exposure_us),
where the cassette was replaced by a piece of gray paper matching the
gray chips.  It is a color picture for looking only: the camera's red
layer, the mean of its two green layers, and its blue layer, each
dark-corrected and scaled so its brightest 0.5 % of pixels are white.
Nothing is measured from this picture.

Axes: columns and rows in Bayer-layer pixels of the bound crop (one layer
pixel = 2 x 2 camera pixels).  Row 0 is the top of the crop.

Left: the three ROIs as stored in the capture: gray1 (blue), gray2
(orange), sample (red), each 34 x 34 layer px (68 x 68 camera px).
Right: close-up of the sample ROI (solid), and the same ROI with each side
moved out by 10 % (dashed) and 20 % (dotted) of its width or height, so
its width grows by 20 % and 40 %.  Brighter = more light back.
"""


# ── Step 2: flat-field fits from gray011 ────────────────────────────
#
# Question: what illumination shape does each of the 36 LED x layer
# channels have, fitted from gray011's brightest unclipped set of repeats,
# and how does it compare with the model in force (`layermodels`,
# analysisref 'bound_union_a', fitted 2026-10-28 on gray cards ZP1001-5)?
# Decision it can change: which models are put in force (not done here:
# nothing is written to the database).
#
# Assumption that matters: the fit spans the gray paper AND the two gray
# chips, so it takes them to have the same reflectance (Bill: the paper
# "matches" the chips).  A reflectance step between paper and chips would
# be read as illumination.  `FIT_REGIONS` reports the mean residual on each
# so the step, if any, shows.

#: Polynomial degrees (deg_y, deg_x) tried; terms as
#: `devdesk/flatfield.term_exponents` (all x^i y^j with j <= deg_y,
#: i <= deg_x).  (1, 2) is the form of the models in force.
DEGREES = ((1, 2), (2, 2), (1, 3), (2, 3), (3, 3))
#: A pixel is fitted if its brightness is at least this share of the sample
#: ROI's median in the mask image -- keeps paper and chips, drops the dark
#: slot edges (about half as bright) and the black above the stage.
MASK_FRAC = 0.85
#: Then the kept area is shrunk by this many layer px, to stay off edges.
MASK_ERODE = 3
#: Robust fit: refit this many times, each time leaving out pixels whose
#: residual is beyond MAD_K x 1.4826 x the median absolute residual (dust,
#: specks, hot pixels).
ROBUST_PASSES, MAD_K = 3, 4.0
#: A higher degree is chosen only if it lowers the worst hold-out error by
#: more than this, percent.
DEG_GAIN_PCT = 0.10
OUT = HERE / "grayfield_out"


def best_image(c, led, lay, us):
    """Mean dark-corrected image of the photos of `led` applied at `us`."""
    app = c.led_metadata(led).get("applied_exposures_us") or {}
    labs = [lab for lab in c.labels(led)
            if int(app.get(lab, c.exposure_us(led, lab))) == us]
    return np.mean([c.layer(led, lab, lay)[0] for lab in labs], 0), len(labs)


def fit_mask(c, shape):
    """
    The pixels fitted: bright stage surfaces (paper and chips), from the
    mean of green.Gb's chosen photos, at least MASK_FRAC of the sample
    ROI's median, shrunk by MASK_ERODE px.
    """
    from scipy.ndimage import binary_erosion
    rows = {(r["led"], r["layer"]): r for r in levels_reps(c.name)}
    img, _ = best_image(c, "green", "Gb", rows[("green", "Gb")]["best_us"])
    s = np.median(img[rect_mask(shape, c.rects["sample"])])
    m = img >= MASK_FRAC * s
    return binary_erosion(m, iterations=MASK_ERODE)


def _design(shape, deg, sel=None):
    """Design matrix over the layer grid (rows, cols) normalized to
    [-1, 1] over the grid, as `flatfield.design_matrix`; rows of `sel`."""
    rows, cols = shape
    y = (np.arange(rows) / (rows - 1)) * 2 - 1
    x = (np.arange(cols) / (cols - 1)) * 2 - 1
    xg, yg = np.meshgrid(x, y)
    terms = [(iy, ix) for d in range(max(deg) + 1) for iy in range(d + 1)
             for ix in [d - iy] if iy <= deg[0] and ix <= deg[1]]
    X = np.column_stack([(xg ** ix * yg ** iy).ravel() for iy, ix in terms])
    return (X if sel is None else X[sel.ravel()]), terms


def robust_fit(img, mask, deg):
    """
    Least-squares polynomial fit of img over mask, refitted ROBUST_PASSES
    times without outlying pixels.

    Returns:
        (coef, terms, kept mask, surface over the whole grid).
    """
    X, terms = _design(img.shape, deg)
    keep = mask.copy()
    for _ in range(ROBUST_PASSES):
        k = keep.ravel()
        coef = np.linalg.lstsq(X[k], img.ravel()[k], rcond=None)[0]
        res = img.ravel() - X @ coef
        mad = 1.4826 * np.median(np.abs(res[k]))
        keep = mask & (np.abs(res) <= MAD_K * mad).reshape(img.shape)
    coef = np.linalg.lstsq(X[keep.ravel()], img.ravel()[keep.ravel()],
                           rcond=None)[0]
    return coef, terms, keep, (X @ coef).reshape(img.shape)


def _holdouts(c, shape):
    """Regions held out one at a time: each chip, and the sample ROI grown
    by the largest GROW on each side."""
    x, y, w, h = _grown(c.rects["sample"], max(GROW))
    grown = np.zeros(shape, bool)
    grown[int(np.floor(y)):int(np.ceil(y + h)),
          int(np.floor(x)):int(np.ceil(x + w))] = True
    return {"gray1": rect_mask(shape, c.rects["gray1"]),
            "gray2": rect_mask(shape, c.rects["gray2"]),
            "sample+20%": grown}


def _q(field, roi, t):
    """sample mean / straight-line blend of the chip means at the sample."""
    m = {n: np.nanmean(field[r]) for n, r in roi.items()}
    return m["sample"] / ((1 - t) * m["gray1"] + t * m["gray2"])


def fits_gray(f=FILE_REPS):
    """
    Step 2: fit every LED x layer of `f`, choose the degree, compare with
    the model in force.

    Per channel and degree: the fit over the mask; the in-mask rms residual
    (% of the fit); and, for each held-out region, the fit without it and
    the error of its predicted mean (% of the measured mean).  Chosen degree:
    the lowest in DEGREES whose worst hold-out error is within DEG_GAIN_PCT
    of the best.  For the chosen fit: mean residual (%) over gray1, gray2,
    sample, the paper and the chips; q = sample / straight-line blend of the
    chips at the sample (1.0 = light straight across), for the measurement,
    the new fit, and the model in force on the same grid.

    Returns:
        dict: file, mask (bool array), t (sample position between chips),
        rows (one dict per channel), plus '_img'/'_fit' arrays for figures.
    """
    import warnings
    c = probe.Capture(f)
    reps = levels_reps(f)
    shape = c.layer("white", c.labels("white")[0], "B")[0].shape
    mask = fit_mask(c, shape)
    roi = {n: rect_mask(shape, c.rects[n]) for n in ("gray1", "gray2",
                                                     "sample")}
    cx = {n: c.rects[n][0] + c.rects[n][2] / 2 for n in roi}
    t = (cx["sample"] - cx["gray1"]) / (cx["gray2"] - cx["gray1"])
    hold = _holdouts(c, shape)
    chips = mask & (np.arange(shape[1])[None, :] < c.rects["gray1"][0] +
                    c.rects["gray1"][2] + 15) | mask & \
        (np.arange(shape[1])[None, :] > c.rects["gray2"][0] - 15)
    areas = {**roi, "paper": mask & ~chips, "chips": chips}
    models = a1.models()
    out, imgs, fits = [], {}, {}
    for r in reps:
        if r["led"] == "white" or r["best_us"] is None:
            continue
        led, lay = r["led"], r["layer"]
        img, n = best_image(c, led, lay, r["best_us"])
        per = {}
        for deg in DEGREES:
            coef, terms, keep, surf = robust_fit(img, mask, deg)
            err = {}
            for hn, hm in hold.items():
                _, _, _, s2 = robust_fit(img, mask & ~hm, deg)
                err[hn] = float(100 * (s2[hm].mean() / img[hm].mean() - 1))
            per[deg] = dict(coef=coef, terms=terms, keep=keep, surf=surf,
                            rms=float(100 * np.sqrt(np.mean(
                                ((img - surf) / surf)[keep] ** 2))),
                            hold=err,
                            worst=max(abs(v) for v in err.values()))
        best = min(p["worst"] for p in per.values())
        deg = next(d for d in DEGREES if per[d]["worst"] <= best +
                   DEG_GAIN_PCT)
        p = per[deg]
        resid = {a: float(100 * np.mean(((img - p["surf"]) / p["surf"])
                                        [m & p["keep"]])) for a, m in
                 areas.items()}
        m = models.get((led, lay))
        q_old = None
        if m is not None and m.usable and hasattr(m, "coef"):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                q_old = float(_q(m.gain_at(c.bound, shape), roi, t))
        out.append(dict(
            led=led, layer=lay, exposure_us=r["best_us"], photos=n,
            median_dn=r["best_med"], degree=list(deg),
            terms=[list(tt) for tt in p["terms"]],
            coef=p["coef"].tolist(), domain=list(shape),
            norm_mean=float(p["surf"].mean()),
            kept=int(p["keep"].sum()), masked=int(mask.sum()),
            rms_pct=p["rms"], hold_pct=p["hold"],
            by_degree={f"{d[0]},{d[1]}": dict(rms_pct=per[d]["rms"],
                                              worst_hold_pct=per[d]["worst"])
                       for d in DEGREES},
            resid_pct=resid,
            q_measured=float(_q(img, roi, t)), q_new=float(_q(p["surf"],
                                                              roi, t)),
            q_in_force=q_old, in_force=bool(q_old is not None)))
        imgs[(led, lay)], fits[(led, lay)] = img, p["surf"]
    c.reader.close()
    return dict(file=f, bound=list(c.bound), t=float(t), mask=mask,
                rows=out, _img=imgs, _fit=fits)


def summarize_fits(res):
    """Print one line per channel."""
    print(f"\n{res['file']}: fits over {int(res['mask'].sum())} px "
          f"(paper + chips); t = {res['t']:.4f}")
    print("  channel        DN  deg  rms%  hold-out err % (g1, g2, samp)  "
          "resid % paper/chips   q meas   q new  q in force")
    for r in res["rows"]:
        h = r["hold_pct"]
        qo = f"{r['q_in_force']:.4f}" if r["q_in_force"] else "  none"
        print(f"  {r['led'] + '.' + r['layer']:14s} {r['median_dn']:4.0f} "
              f"{r['degree'][0]},{r['degree'][1]}  {r['rms_pct']:4.2f}  "
              f"{h['gray1']:+5.2f} {h['gray2']:+5.2f} {h['sample+20%']:+5.2f}"
              f"     {r['resid_pct']['paper']:+5.2f} "
              f"{r['resid_pct']['chips']:+5.2f}      {r['q_measured']:.4f} "
              f"{r['q_new']:.4f}  {qo}")


def json_fits(res):
    """The JSON-ready part of `fits_gray`'s result."""
    return {k: v for k, v in res.items() if not k.startswith("_") and
            k != "mask"} | {"mask_px": int(res["mask"].sum())}


ABOUT_FITS = """\
grayfield_study step 2 (fits_gray): flat-field fits from captures/gray011.h5
(gray paper in place of the cassette, 4 repeats per exposure).  NOT in force.
Per channel (LED.layer): exposure_us = the exposure the camera applied for
the photos used (the brightest set of >= 4 photos with no clipped pixel);
photos = how many were averaged; median_dn = their median signal over the
bound, DN (raw counts minus the dark level 64; bigger = brighter).
degree = (deg_y, deg_x); terms = (power of y, power of x) for each coef;
coordinates run -1..1 over the layer grid `domain` (rows, cols) of the
capture's own bound (stream x, y, w, h = `bound`); coef in DN; norm_mean =
the fit's mean over the grid (divide by it for a unit-mean shape).
mask_px / kept = pixels fitted (paper and chips, dark slot edges left out) /
kept after dropping outliers.  rms_pct = rms of (data - fit)/fit over kept
pixels, %.  hold_pct = with each region left out of the fit, (predicted
mean / measured mean - 1) in that region, %: gray1, gray2, and the sample
ROI grown 20 % on each side.  by_degree = rms and worst hold-out error for
every degree tried.  resid_pct = mean of (data - fit)/fit over gray1, gray2,
sample, the paper and the chips, % (a step between paper and chips shows
here).  q = sample mean / ((1 - t) gray1 mean + t gray2 mean), t = the
sample's position between the chips' centers: 1.0 = light falls in a
straight line from chip to chip; q_measured from the photos, q_new from the
new fit, q_in_force from the model now in `layermodels` on the same grid.
"""


def _save_json(name, obj, about):
    """Write grayfield_out/<name>.json with an 'about' block."""
    import json
    OUT.mkdir(exist_ok=True)
    p = OUT / f"{name}.json"
    p.write_text(json.dumps({"about": about, "rows": obj}, indent=1))
    print("wrote", p)


def show_fits(res, examples=(("green", "Gb"), ("violet", "R"),
                             ("amber", "B")), savefig=True):
    """
    Figure 1 (grayfield_fit_maps.png): for each example channel, the mean
    photo, the fit and the residual (data - fit)/fit in %, with the fitted
    area outlined.  Figure 2 (grayfield_fit_summary.png): per channel,
    stacked: worst hold-out error at the chosen degree; mean residual on the
    paper and on the chips; q measured, new fit and in force.
    """
    import matplotlib.pyplot as plt
    f = res["file"]
    fig, axs = plt.subplots(len(examples), 3, figsize=(14, 3.2 *
                                                        len(examples)))
    for i, key in enumerate(examples):
        img, fit = res["_img"][key], res["_fit"][key]
        r = next(r for r in res["rows"] if (r["led"], r["layer"]) == key)
        lo, hi = np.percentile(fit, [0.5, 99.5])
        name = f"{key[0]}.{key[1]}"
        for j, (a, title) in enumerate(((img, "mean photo, DN"),
                                        (fit, f"fit {r['degree']}, DN"))):
            im = axs[i, j].imshow(a, vmin=lo, vmax=hi, cmap="gray")
            axs[i, j].contour(res["mask"], [0.5], colors="tab:cyan",
                              linewidths=0.6)
            axs[i, j].set_title(f"{f} {name} {r['exposure_us']} us "
                                f"x{r['photos']}: {title}", fontsize=9)
            plt.colorbar(im, ax=axs[i, j], fraction=0.03)
        d = 100 * (img - fit) / fit
        d[~res["mask"]] = np.nan
        lim = max(3 * r["rms_pct"], 0.5)
        im = axs[i, 2].imshow(d, vmin=-lim, vmax=lim, cmap="RdBu_r")
        axs[i, 2].set_title(f"{name}: (photo - fit) / fit, %\n(red = "
                            f"brighter than fit); rms {r['rms_pct']:.2f} %",
                            fontsize=9)
        plt.colorbar(im, ax=axs[i, 2], fraction=0.03)
    for a in axs.ravel():
        a.set_xlabel("column, layer px", fontsize=8)
        a.set_ylabel("row, layer px", fontsize=8)
    fig.tight_layout()
    figs = [fig]
    rows = res["rows"]
    names = [f"{r['led']}.{r['layer']}" for r in rows]
    x = np.arange(len(rows))
    fig2, ax = plt.subplots(3, 1, figsize=(14, 9), sharex=True)
    for k, lab in (("gray1", "gray1 left out"), ("gray2", "gray2 left out"),
                   ("sample+20%", "sample +20 % left out")):
        ax[0].plot(x, [r["hold_pct"][k] for r in rows], "o", ms=4, label=lab)
    ax[0].axhline(0, color="k", lw=0.5)
    ax[0].set_ylabel("hold-out error, %\n(predicted / measured - 1)")
    ax[0].legend(fontsize=8, ncol=3)
    ax[1].plot(x, [r["resid_pct"]["paper"] for r in rows], "s", ms=4,
               label="paper")
    ax[1].plot(x, [r["resid_pct"]["chips"] for r in rows], "^", ms=4,
               label="chips")
    ax[1].axhline(0, color="k", lw=0.5)
    ax[1].set_ylabel("mean residual, %\n(photo - fit) / fit")
    ax[1].legend(fontsize=8)
    ax[2].plot(x, [r["q_measured"] for r in rows], "o", ms=4,
               label="measured (gray011 photos)")
    ax[2].plot(x, [r["q_new"] for r in rows], "x", ms=6,
               label="new fit")
    ax[2].plot(x, [r["q_in_force"] if r["q_in_force"] else np.nan
                   for r in rows], "D", ms=4, mfc="none",
               label="model in force (2026-10-28)")
    ax[2].axhline(1, color="k", lw=0.5)
    ax[2].set_ylabel("q = sample / straight-line\nblend of chips")
    ax[2].legend(fontsize=8)
    ax[2].set_xticks(x)
    ax[2].set_xticklabels(names, rotation=90, fontsize=8)
    ax[0].set_title(f"{f}: flat-field fits per channel (post section, "
                    f"brightest unclipped set of repeats)", fontsize=10)
    fig2.tight_layout()
    figs.append(fig2)
    if savefig:
        FIG.mkdir(exist_ok=True)
        for fg, nm, note in ((fig, "grayfield_fit_maps", NOTE_MAPS),
                             (fig2, "grayfield_fit_summary", NOTE_SUMMARY)):
            p = FIG / f"{nm}.png"
            fg.savefig(p, dpi=110, bbox_inches="tight")
            p.with_suffix(".txt").write_text(note.format(f=f))
            print("wrote", p)
    return figs


NOTE_MAPS = """\
grayfield_fit_maps.png  (grayfield_study.show_fits)

One row per example channel (LED.layer) of capture {f} (gray paper in place
of the cassette).  Left: the mean of the photos used (the brightest set of
at least 4 repeats with no clipped pixel), dark-corrected, in DN = raw
counts minus 64; brighter = more light.  Middle: the polynomial fitted to
it, same gray scale.  The cyan line outlines the pixels fitted: the gray
paper in the middle and the two gray chips at the sides; the darker slot
edges and the black above the stage are left out.  Right: (photo - fit) /
fit in percent over the fitted pixels; red = photo brighter than the fit,
blue = darker.  Paper texture shows as speckle; a smooth pattern would mean
the polynomial misses part of the light's shape.  Axes: layer pixels of the
bound crop (1 layer px = 2 x 2 camera px), row 0 at the top.
"""

NOTE_SUMMARY = """\
grayfield_fit_summary.png  (grayfield_study.show_fits)

One column per channel (LED.layer) of capture {f}, three stacked panels.
Top: hold-out error.  The fit is redone with one region left out (gray1,
gray2, or the sample ROI grown 20 % on each side) and asked to predict that
region's mean brightness: (predicted / measured - 1) in percent.  Near 0 =
the shape carries across the gap.  Middle: mean of (photo - fit) / fit, %,
over the paper and over the chips; if the paper and the chips do not have
the same reflectance, the two separate here.  Bottom: q = sample-ROI
brightness divided by the straight-line blend of the two chips at the
sample's position.  1.0 = light falls in a straight line from chip to chip;
above 1 = the sample is brighter than that line.  Circles: measured in
gray011's photos; crosses: the new fit; open diamonds: the model now in
force (fitted 2026-10-28 on gray cards), evaluated on the same grid.
"""


def run():
    """The steps, each behind an if 1 / if 0 guard."""
    if 0:   # 1: usable exposures per layer, gray001-005 (one photo each)
        for f in FILES:
            summarize_levels(levels(f), f)
    if 0:   # 1: the ROI figure
        show_rois("gray001")
    if 0:   # 1b: gray011, 4 repeats per exposure, grouped by applied us
        summarize_reps(levels_reps(FILE_REPS), FILE_REPS)
    if 1:   # 2: flat-field fits from gray011, all 36 channels (not in force)
        res = fits_gray()
        summarize_fits(res)
        _save_json("fits_gray011", json_fits(res), ABOUT_FITS)
        show_fits(res)


if __name__ == "__main__":
    sys.exit(run())
