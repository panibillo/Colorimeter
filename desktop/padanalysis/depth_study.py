"""
Step 3m of the color study: is the pad's interior a different color from
its surface?

THE QUESTION (Bill, 2026-11-22).  At low arsine only the pad's surface
reacts.  Hypothesis: at higher arsine the surface holds more orange and
brown, and the interior more yellow; the interior is read less completely,
both because light reaches it less and because the dyed surface above it
blocks light.  If so, the "yellow vs orange" amounts of the 3-color fit
(`color_study` 3l) partly measure depth, not chemistry.

WHAT IT COULD CHANGE.  How the color amounts are read: whether yellow and
orange are separate reaction products, or partly the same dye seen at
different depths.

WHEN TO STOP.  When the interior's color either matches one of the
reference colors (Y C1052, O C1054/C1067, B C1071) or is shown to differ
from all of them by more than replicate strips differ.

THE SAMPLES.  Bill shaved three exposed pads (2026-11-22): S1060 from
C1060 (80 ug/L), S1064 from C1064 (40 ug/L), S1070 from C1070 (100 ug/L).
The shaving is uneven: some of the original thickness remains, and the cut
runs gradually down to the back, so each shaved pad shows a range of
depths.  There is no pre-image of the shaved pad with the same fiber
pattern.

THE REFERENCE (Bill's choice).  Each shaved pad is divided by a smooth
model of its original strip's pre-image: R of the pre-image (pixel divided
by the gray-chip level at that pixel, `shading_review.frame`), its log
fitted over the pad interior by a polynomial of degree DEG_3M in the
across-pad and down-pad positions, then carried onto the shaved pad by
lining up the two pad rectangles (`white_study._carry`).  The paper texture
does not cancel, so each pixel's A carries about 0.006-0.008 A of texture
on top of camera noise.

    A = -log10( R_shaved / R_pre-image model ).   Bigger = darker, more dye;
    0 = as light as the dry pad.  mA = 0.001 A.

GREEN LAYERS.  From 3m on, the two green layers are averaged (Bill,
2026-11-22): R_G = (R_Gb + R_Gr) / 2, per pixel, before the log.  A of the
mean differs from the mean of the two A's by about d^2 / 8 for a Gb-Gr
difference d: 0.03 mA at d = 1.5 %, the largest seen (red LEDs).

Steps (in `run`):
    1  channels_3m, maps_3m: read every channel of one shaved pad, its
       original's pre-image model, and the original's post-image (the
       surface, A per pixel as in 3l).
    2  offset_3m: do the spots cut through to the back read like the dry
       pad?  The palest 5 % of the shaved pad's interior compared with the
       dry pad (A = 0 by construction) and with the bare strip below the
       pad on the same photo (a check only; the bare strip is never a
       reference).
    a  show_maps_3m: figure -> fig/depth_3m_maps_<sample>.png (+ .txt).

Run:  cd desktop/padanalysis && ../../.venv/bin/python3 -u depth_study.py
"""
import io
import json

import numpy as np

import analysis_1 as a1
import color_study as cst
import shading_review as sr
import white_study as ws

#: Shaved pad -> the strip it was cut from (Bill, 2026-11-22).
FILES_3M = {"S1064": "C1064", "S1060": "C1060", "S1070": "C1070"}
#: Camera layers.  "G" is the mean of the Gb and Gr layers' R.
LAYERS_3M = ("B", "G", "R")
#: LEDs, shortest wavelength first (white has no pre-image).
LEDS_3M = cst.PRE_LEDS
#: Degree of the pre-image model in each direction (across, down).  On
#: C1064 degree 1 and 2 give the same A within 1 mA (trial 2026-11-22).
DEG_3M = 2
#: Channels drawn in figure (a): yellow absorbs mostly violet to blue,
#: orange reaches green, brown reaches amber to red.
SHOW_3M = (("violet", "B"), ("royal_blue", "B"), ("cyan", "B"),
           ("green", "G"), ("amber", "G"), ("photo_red", "R"))
#: Share of the shaved pad's interior, palest first, taken as the spots
#: cut through to the back (step 2).
PALE_FRAC_3M = 0.05
#: Layer pixels shown around the pad in the maps.
MARGIN_3M = 6
OUT = cst.OUT
FIG = cst.FIG


def name_3m(cell):
    """'led.layer', e.g. 'green.G'."""
    return f"{cell[0]}.{cell[1]}"


def read_R(samp, cell, sec):
    """
    R of one channel of one photo, the repeat photos averaged
    (`shading_review.frame`); for layer "G" the mean of the Gb and Gr R.

    Args:
        samp: file name, e.g. "S1064".
        cell: (led, layer), layer one of LAYERS_3M.
        sec: a1.PRE for the pre-image, "" for the post-image.

    Returns:
        dict: R (array rows x cols, NaN at hot pixels), rung (str, the
        exposure read; for G "Gb rung/Gr rung"), photos (number averaged
        per layer), exposure_us (float), dn (median dark-corrected signal
        over the pad, DN).
    Raises:
        RuntimeError: a layer has no usable exposure (`a1.rung_verdict`).
    """
    led, lay = cell
    lays = ("Gb", "Gr") if lay == "G" else (lay,)
    fr = [sr.frame(samp, (led, x), sec) for x in lays]
    R = np.mean([f["R"] for f in fr], axis=0)
    return dict(R=R, rung="/".join(f["rung"] for f in fr),
                photos=min(len(f["frames"]) for f in fr),
                exposure_us=fr[0]["exposure_us"],
                dn=float(np.nanmedian(np.mean([f["sig"] for f in fr], 0)
                                      [fr[0]["pad"]])))


def pad_coords(samp, sec, shape):
    """
    Each pixel's position on the pad: u across (-1 left edge, +1 right
    edge), v down (-1 top, +1 bottom), following the pad's tilt.

    Returns:
        (u, v): arrays of `shape`.
    """
    p = a1.pad_of(samp, sec)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]].astype(float)
    left = p.aL + p.m * (yy - p.yc)
    u = 2 * (xx - left) / (p.aR - p.aL) - 1
    v = 2 * (yy - p.top) / (p.bot - p.top) - 1
    return u, v


def smooth_pre(orig, cell, deg=DEG_3M):
    """
    The smooth model of one channel of the original strip's pre-image.

    log10 R is fitted over the pre-image's pad interior by a polynomial
    with every term u^i v^j, i, j = 0..deg (least squares, unweighted).

    Args:
        orig: the original strip, e.g. "C1064".
        cell: (led, layer).
        deg: polynomial degree in each direction.

    Returns:
        dict: model (array on the pre-image's grid, R), R (the measured
        pre-image R), texture (rms of measured minus model over the
        interior, A: paper texture plus camera noise), interior (bool).
    """
    pre = read_R(orig, cell, a1.PRE)
    R = pre["R"]
    zone, _, _ = ws.zones_of(orig, a1.PRE)
    m = zone["interior"] & np.isfinite(R) & (R > 0)
    u, v = pad_coords(orig, a1.PRE, R.shape)
    terms = [(i, j) for i in range(deg + 1) for j in range(deg + 1)]
    M = np.column_stack([u[m] ** i * v[m] ** j for i, j in terms])
    y = np.log10(R[m])
    c, *_ = np.linalg.lstsq(M, y, rcond=None)
    model = 10 ** sum(ci * u ** i * v ** j for ci, (i, j) in zip(c, terms))
    return dict(model=model, R=R, texture=float(np.std(y - M @ c)),
                interior=zone["interior"], read=pre)


def channels_3m(shaved, orig):
    """
    Channels readable in the shaved pad, the original's pre-image and the
    original's post-image.

    Returns:
        (keep, dropped): keep, list of (led, layer); dropped, dict name ->
        reason.
    """
    keep, dropped = [], {}
    for led in LEDS_3M:
        for lay in LAYERS_3M:
            cell = (led, lay)
            try:
                for f, sec in ((shaved, ""), (orig, a1.PRE), (orig, "")):
                    read_R(f, cell, sec)
                keep.append(cell)
            except Exception as e:
                dropped[name_3m(cell)] = f"{type(e).__name__}: {e}"
    a1.close_all()
    return keep, dropped


def maps_3m(shaved, orig, chans):
    """
    A maps of the shaved pad (interior) and of the original's surface.

    Args:
        shaved, orig: file names, e.g. "S1064", "C1064".
        chans: list of (led, layer).

    Returns:
        dict:
          A_shaved  dict name -> array on the shaved photo's grid:
                    -log10(R_shaved / pre-image model carried over), A;
          A_surface dict name -> array on the original post-image's grid:
                    -log10(R_post / R_pre lined up), A (as in 3l);
          R_shaved  dict name -> the shaved pad's measured R;
          R_bare    dict name -> median R of the bare strip below the pad
                    in the shaved photo;
          R_bare_pre dict name -> the same in the original's pre-image;
          R_drypad  dict name -> median of the pre-image model over the
                    pre-image's interior (the dry pad), R;
          texture   dict name -> pre-image texture, A (`smooth_pre`);
          reads     dict name -> [shaved rung, photos, exposure_us, DN];
          int_shaved, int_surface  bool arrays: the interiors (8 or more
                    layer px from every edge, `white_study.zones_of`);
          pad_shaved, pad_surface  bool arrays: the whole fitted pads.
    """
    out = {k: {} for k in ("A_shaved", "A_surface", "R_shaved", "R_bare",
                           "R_bare_pre", "R_drypad", "texture", "reads")}
    bare_s = a1._region(shaved, a1.ROIWHITE, "") & ~a1._hot(shaved, "")
    bare_p = a1._region(orig, a1.ROIWHITE, a1.PRE) & ~a1._hot(orig, a1.PRE)
    for cell in chans:
        n = name_3m(cell)
        s = read_R(shaved, cell, "")
        sm = smooth_pre(orig, cell)
        on = ws._carry(orig, a1.PRE, shaved, "", sm["model"], s["R"].shape)
        post = read_R(orig, cell, "")
        on_c = ws._carry(orig, a1.PRE, orig, "", sm["R"], post["R"].shape)
        with np.errstate(invalid="ignore", divide="ignore"):
            out["A_shaved"][n] = -np.log10(s["R"] / on)
            out["A_surface"][n] = -np.log10(post["R"] / on_c)
        out["R_shaved"][n] = s["R"]
        out["R_bare"][n] = float(np.nanmedian(s["R"][bare_s]))
        out["R_bare_pre"][n] = float(np.nanmedian(sm["R"][bare_p]))
        out["R_drypad"][n] = float(np.nanmedian(sm["model"][sm["interior"]]))
        out["texture"][n] = sm["texture"]
        out["reads"][n] = [s["rung"], s["photos"], s["exposure_us"], s["dn"]]
        a1.close_all()
    out["int_shaved"] = ws.zones_of(shaved, "")[0]["interior"]
    out["int_surface"] = ws.zones_of(orig, "")[0]["interior"]
    out["pad_shaved"] = a1.pad_of(shaved, "").mask(0)
    out["pad_surface"] = a1.pad_of(orig, "").mask(0)
    return out


def offset_3m(m, frac=PALE_FRAC_3M):
    """
    Step 2: do the spots cut through to the back read like the dry pad?

    The pale spots are the `frac` of the shaved pad's interior pixels with
    the smallest A averaged over all channels.

    Args:
        m: `maps_3m` result.
        frac: share of interior pixels taken as pale.

    Returns:
        dict: n_interior, n_pale; per channel name: surface (median A of
        the original's surface), shaved (median, 5th and 95th percentile
        of A over the shaved interior), pale (median A of the pale spots),
        pale_vs_bare (-log10(R pale spots / R bare strip), same photo, A),
        drypad_vs_bare (-log10(R dry pad / R bare strip) in the original's
        pre-image, A).  If the pale spots are cut through to the back, then
        pale_vs_bare is near 0; if the back reads like the dry pad, then
        pale is near 0.
    """
    names = list(m["A_shaved"])
    z = m["int_shaved"]
    X = np.stack([m["A_shaved"][n][z] for n in names], 1)   # (px, chans)
    ok = np.isfinite(X).all(1)
    X = X[ok]
    mean = X.mean(1)
    pale = mean <= np.quantile(mean, frac)
    rows = {}
    for k, n in enumerate(names):
        rs = m["R_shaved"][n][z][ok][pale]
        surf = m["A_surface"][n][m["int_surface"]]
        rows[n] = dict(
            surface=float(np.nanmedian(surf)),
            shaved=[float(np.median(X[:, k])),
                    float(np.percentile(X[:, k], 5)),
                    float(np.percentile(X[:, k], 95))],
            pale=float(np.median(X[pale, k])),
            pale_vs_bare=float(-np.log10(np.median(rs) / m["R_bare"][n])),
            drypad_vs_bare=float(-np.log10(m["R_drypad"][n]
                                           / m["R_bare_pre"][n])))
    return dict(n_interior=int(ok.sum()), n_pale=int(pale.sum()),
                channels=rows)


def summarize_3m(shaved, orig, dropped, m, off):
    """Print the channels read and step 2's table."""
    print(f"\nStep 3m: {shaved} (shaved from {orig}).  A = -log10(R / dry-pad"
          f" R), bigger = darker; mA = 0.001 A")
    print(f"  {len(m['A_shaved'])} channels; dropped: "
          + (", ".join(f"{k} ({v.split(': ', 1)[-1]})"
                       for k, v in dropped.items()) or "none"))
    print(f"  interior pixels {off['n_interior']}; pale spots = palest "
          f"{PALE_FRAC_3M:.0%} = {off['n_pale']} px")
    print("  channel         read (rung, photos, us, DN)   pre tex | surface"
          "   shaved p50   p5    p95 | pale   pale-bare drypad-bare")
    for n, r in off["channels"].items():
        rd = m["reads"][n]
        print(f"  {n:15s} {rd[0]:>7s} {rd[1]} {rd[2]:8.0f} {rd[3]:5.0f}"
              f"   {1000 * m['texture'][n]:5.1f} mA | {r['surface']:+.3f}"
              f"   {r['shaved'][0]:+.3f} {r['shaved'][1]:+.3f} "
              f"{r['shaved'][2]:+.3f} | {r['pale']:+.3f}  "
              f"{r['pale_vs_bare']:+.3f}    {r['drypad_vs_bare']:+.3f}")


def _photo(samp):
    """The color photo (RGB array) stored with a capture, and its crop x, y."""
    import h5py
    from PIL import Image
    with h5py.File(a1.CAPTURES / f"{samp}.h5") as f:
        g = f["photo"]
        im = np.asarray(Image.open(io.BytesIO(g[()].tobytes())).convert("RGB"))
    return im


def _box(samp, sec, shape, margin=MARGIN_3M):
    """Rows and columns (slices, layer px) around the pad, `margin` added."""
    p = a1.pad_of(samp, sec)
    tilt = abs(p.m) * (p.bot - p.top)
    r0, r1 = int(p.top - margin), int(np.ceil(p.bot + margin))
    c0, c1 = int(p.aL - tilt - margin), int(np.ceil(p.aR + tilt + margin))
    return (slice(max(r0, 0), min(r1, shape[0])),
            slice(max(c0, 0), min(c1, shape[1])))


def show_maps_3m(shaved, orig, m, chans=SHOW_3M, savefig=True):
    """
    Figure (a): the original's surface beside the shaved pad.

    Top row: the color photos (camera's own color picture).  Then one row
    per channel: A of the surface (original post-image / its own pre-image),
    A of the shaved pad (/ the pre-image model), on one shared color scale;
    the shaved pad's measured R; and the A histograms of the two interiors.
    """
    import matplotlib.pyplot as plt
    from matplotlib.colors import Normalize
    names = [name_3m(c) for c in chans if name_3m(c) in m["A_shaved"]]
    shp_s = m["int_shaved"].shape
    shp_c = m["int_surface"].shape
    bs, bc = _box(shaved, "", shp_s), _box(orig, "", shp_c)
    fig, axs = plt.subplots(len(names) + 1, 4,
                            figsize=(12, 2.7 * (len(names) + 1)),
                            layout="constrained",
                            gridspec_kw=dict(width_ratios=(1, 1, 1.2, 1.6)))
    for j, (f, b) in enumerate(((orig, bc), (shaved, bs))):
        im = _photo(f)
        axs[0, j].imshow(im[2 * b[0].start:2 * b[0].stop,
                            2 * b[1].start:2 * b[1].stop])
        axs[0, j].set_title(f"{f} {'post-image (surface)' if j == 0 else 'shaved (interior)'}\n"
                            "camera color photo", fontsize=8)
    for ax in axs[0, 2:]:
        ax.axis("off")
    for i, n in enumerate(names, start=1):
        As, Ac = m["A_shaved"][n], m["A_surface"][n]
        both = np.concatenate([As[m["int_shaved"]], Ac[m["int_surface"]]])
        lo, hi = np.nanpercentile(both, [1, 99])
        lo = min(lo, 0.0)
        norm = Normalize(lo, hi)
        for j, (A, b, zi, pd, lab) in enumerate((
                (Ac, bc, m["int_surface"], m["pad_surface"], f"{orig} surface"),
                (As, bs, m["int_shaved"], m["pad_shaved"], f"{shaved} shaved"))):
            h = axs[i, j].imshow(np.where(pd, A, np.nan)[b], cmap="YlOrBr",
                                 norm=norm)
            axs[i, j].set_facecolor("0.8")
            axs[i, j].contour(zi[b], levels=[0.5], colors="k", linewidths=0.6)
            axs[i, j].set_title(f"{lab}, {n}, A", fontsize=8)
        fig.colorbar(h, ax=axs[i, 1], fraction=0.08, pad=0.02).set_label(
            "A (darker\n= more dye)", fontsize=7)
        R = m["R_shaved"][n]
        h2 = axs[i, 2].imshow(R[bs], cmap="gray",
                              vmin=np.nanpercentile(R[bs], 1),
                              vmax=np.nanpercentile(R[bs], 99))
        axs[i, 2].contour(m["int_shaved"][bs], levels=[0.5], colors="r",
                          linewidths=0.6)
        axs[i, 2].set_title(f"{shaved} {n}, measured R\n(brighter = lighter)",
                            fontsize=8)
        fig.colorbar(h2, ax=axs[i, 2], fraction=0.08, pad=0.02).set_label(
            "R", fontsize=7)
        bins = np.linspace(lo, hi, 60)
        axs[i, 3].hist(Ac[m["int_surface"]], bins, histtype="step",
                       color="saddlebrown", label=f"{orig} surface")
        axs[i, 3].hist(As[m["int_shaved"]], bins, histtype="step",
                       color="goldenrod", label=f"{shaved} shaved")
        axs[i, 3].axvline(0, color="gray", lw=0.6, ls=":")
        axs[i, 3].set_xlabel(f"{n} A over the interior (right = darker)",
                             fontsize=7)
        axs[i, 3].set_ylabel("pixels", fontsize=8)
        axs[i, 3].tick_params(labelsize=7)
        if i == 1:
            axs[i, 3].legend(fontsize=7)
    for ax in axs[:, :3].ravel():
        ax.set_xticks([])
        ax.set_yticks([])
    fig.suptitle(f"Step 3m (a): {orig} surface vs {shaved} shaved interior.  "
                 "A = -log10(R / dry-pad R); gray = outside the pad;\n"
                 "black/red outline = interior (8+ layer px from every edge)",
                 fontsize=9)
    if savefig:
        out = FIG / f"depth_3m_maps_{shaved}.png"
        fig.savefig(out, dpi=90, bbox_inches="tight")
        out.with_suffix(".txt").write_text(NOTE_MAPS.format(
            shaved=shaved, orig=orig, deg=DEG_3M))
        print(f"fig saved to {out}")
    return fig


NOTE_MAPS = """\
depth_3m_maps_{shaved}.png  (depth_study.py, show_maps_3m; step 3m (a))

{shaved} is the pad of {orig}, shaved by hand after its post-image was
taken: some of the original thickness remains, and the cut runs unevenly
down to the back.  The question: is the interior a different color from
the surface?

Top row: the camera's own color photos (not a measurement), {orig}'s
post-image and {shaved}, cropped around the pad.

Then one row per channel (LED.layer; G = mean of the two green layers Gb
and Gr):
  col 1  A of {orig}'s surface: -log10(R_post / R_pre-image lined up), per
         pixel, as in step 3l.
  col 2  A of the shaved pad: -log10(R_shaved / R_model), where R_model is
         a smooth polynomial (degree {deg} across and down the pad) fitted
         to {orig}'s pre-image over its interior and carried onto the
         shaved pad by lining up the pad rectangles.  Paper texture does
         not cancel here (about 0.006-0.008 A per pixel).
         Cols 1 and 2 share one color scale: darker brown = bigger A =
         more dye; pale = 0 = as light as the dry pad.  Gray = outside
         the fitted pad (not drawn).
  col 3  the shaved pad's measured R (pixel / gray-chip level at that
         pixel), gray scale, brighter = lighter: the raw beside col 2.
  col 4  histograms of A over the two interiors (outlined in the maps: 8
         or more layer px from every edge).  Right = darker.
R = reflectance, the pixel divided by the gray-chip level at that pixel;
bigger = lighter.  A = absorbance scale, bigger = darker.
"""


def _save(name, obj):
    """Write color_out/<name>.json."""
    (OUT / f"{name}.json").write_text(json.dumps(obj, indent=1))
    print(f"saved {OUT / name}.json")


def run():
    """
    The study, step by step.  Turn each step on (1) or off (0).

        1, 2  channels_3m, maps_3m, offset_3m -> terminal,
              color_out/depth_3m_<shaved>.json
        a     show_maps_3m -> fig/depth_3m_maps_<shaved>.png (+ .txt)
    """
    for shaved in ("S1064",):
        orig = FILES_3M[shaved]
        if 1:   # steps 1, 2 and figure (a)
            keep, dropped = channels_3m(shaved, orig)
            m = maps_3m(shaved, orig, keep)
            off = offset_3m(m)
            summarize_3m(shaved, orig, dropped, m, off)
            _save(f"depth_3m_{shaved}", dict(
                about=dict(
                    what=f"Step 3m steps 1-2: {shaved} shaved from {orig}; "
                         "depth_study.py",
                    A="-log10(R / dry-pad R); bigger = darker",
                    G="mean of the Gb and Gr layers' R",
                    surface="median A over the original's post-image "
                            "interior (vs its own pre-image)",
                    shaved="median, 5th, 95th percentile of A over the "
                           "shaved interior (vs the pre-image model)",
                    pale=f"median A of the palest {PALE_FRAC_3M:.0%} of the "
                         "shaved interior (mean A over channels)",
                    pale_vs_bare="-log10(R pale spots / R bare strip below "
                                 "the pad, same photo), A",
                    drypad_vs_bare="-log10(R dry pad / R bare strip) in the "
                                   "original's pre-image, A",
                    texture="rms of the pre-image minus its model over the "
                            "interior, A"),
                dropped=dropped, reads=m["reads"], texture=m["texture"],
                offset=off))
        if 1:
            show_maps_3m(shaved, orig, m)


if __name__ == "__main__":
    run()
