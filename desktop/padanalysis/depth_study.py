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
C1060 (80 ug/L), S1064 from C1064 (40 ug/L), S1068 from C1068 (100 ug/L
in all: strip C1066 exposed a second time; C1068.h5 holds C1066's
pre-image).  S1068 was first saved as S1070 (renamed by Bill 2026-11-22).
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
    c  yellow_check_3m: do the shaved pad's most yellow pixels have the
       shape of a yellow reference strip?  Figure ->
       fig/depth_3m_yellow_check.png (+ .txt).
    b  ref_lists_3m, amounts_3m: every interior pixel, of the shaved pad
       and of the original's surface, fitted as an even darkening plus
       amounts of the reference colors Y, O, B (the 3-color fit), and with
       V added (the 4-color yardstick).  Figures -> fig/depth_3m_amounts.png,
       fig/depth_3m_shares.png (+ .txt).

Run:  cd desktop/padanalysis && ../../.venv/bin/python3 -u depth_study.py
"""
import io
import json

import numpy as np

import analysis_1 as a1
import chain_samples as cs
import color_study as cst
import shading_review as sr
import white_study as ws

#: Shaved pad -> the strip it was cut from (Bill, 2026-11-22).  S1068 was
#: first saved as S1070; C1070 (now C1070_original.h5) is not used.
FILES_3M = {"S1064": "C1064", "S1060": "C1060", "S1068": "C1068"}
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
        over the pad, DN), clipped (pixels left out at the clipping
        ceiling: allowed on up to a1.CLIP_OK_PAD of the pad, only when no
        exposure is free of clipping; Bill 2026-11-22).
    Raises:
        RuntimeError: a layer has no usable exposure (`a1.rung_verdict`).
    """
    led, lay = cell
    lays = ("Gb", "Gr") if lay == "G" else (lay,)
    fr = [sr.frame(samp, (led, x), sec, clip_ok=a1.CLIP_OK_PAD)
          for x in lays]
    R = np.mean([f["R"] for f in fr], axis=0)
    return dict(R=R, rung="/".join(f["rung"] for f in fr),
                photos=min(len(f["frames"]) for f in fr),
                clipped=sum(f["clipped"] for f in fr),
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


# ── step (b): each pixel as even darkening + reference colors ──────────

#: Reference strips, as in 3l: V = mean of the two 4 ug/L strips (violet
#: and royal_blue only), Y = C1052 (12.8 ug/L), O = C1054 (40), B = C1071
#: (320).  Each is that strip's mean A per channel over its interior.
REFS_3M = {"V": ("C1062", "C1063"), "Y": ("C1052",), "O": ("C1054",),
           "B": ("C1071",)}
#: The fits: the 3-color fit (Bill: exactly 3 reaction colors) and the
#: 4-color fit, kept only as a yardstick of possible improvement.
FITS_3M = {"Y O B": ("Y", "O", "B"), "V Y O B": ("V", "Y", "O", "B")}


def ref_lists_3m(chans, refs=REFS_3M):
    """
    Each reference color's list: its strip's mean A per channel over the
    interior (post-image / its own pre-image lined up, as 3l; G averaged),
    scaled so that its darkest channel is 1.  An amount of 0.5 then means
    "0.5 A in that color's darkest channel".

    Args:
        chans: list of (led, layer).
        refs: name -> strips averaged.

    Returns:
        (scaled, raw): dicts name -> list over chans (scaled to 1 at the
        darkest channel; raw, A).
    """
    scaled, raw = {}, {}
    for k, strips in refs.items():
        rows = []
        for s in strips:
            pre = cs.pre_source(s)
            zone = ws.zones_of(s, "")[0]["interior"]
            row = []
            for cell in chans:
                post = read_R(s, cell, "")
                pr = read_R(pre, cell, a1.PRE)
                on = ws._carry(pre, a1.PRE, s, "", pr["R"], post["R"].shape)
                with np.errstate(invalid="ignore", divide="ignore"):
                    A = -np.log10(post["R"] / on)
                row.append(float(np.nanmean(A[zone])))
            rows.append(row)
            a1.close_all()
        v = np.mean(rows, 0)
        raw[k] = v.tolist()
        scaled[k] = (v / v.max()).tolist()
    return scaled, raw


def fit_pixels(X, cols, w):
    """
    Weighted least squares of every pixel's list of A on the columns.

        A[c] = e + sum_k a_k * col_k[c] + leftover[c]   for every channel c

    e is the even darkening (the same A in every channel: shadows from the
    shaving's ridges, the paper's surface), a_k the amount of color k.
    Channel c is weighted by w[c] = 1 / (pre-image texture[c])^2, so a
    channel whose dry pad is rough counts less.

    Args:
        X: array (pixels, channels), A.
        cols: array (channels, k), the scaled reference lists.
        w: array (channels,), weights.

    Returns:
        (coef, left): coef array (pixels, 1 + k): e then the amounts;
        left array (pixels,), rms over channels of the leftover, A.
    """
    S = np.column_stack([np.ones(len(w)), cols])        # (channels, 1 + k)
    h = np.sqrt(w)
    coef, *_ = np.linalg.lstsq(S * h[:, None], (X * h).T, rcond=None)
    res = X - (S @ coef).T
    return coef.T, np.sqrt((res ** 2).mean(1))


def amounts_3m(maps, refs, fits=FITS_3M):
    """
    Step (b): every interior pixel of each shaved pad and of its original's
    surface, fitted by `fit_pixels` with each set of reference colors.

    Args:
        maps: dict shaved -> `maps_3m` result.
        refs: `ref_lists_3m` scaled lists, name -> {channel name: value}.
        fits: label -> reference names.

    Returns:
        dict shaved -> side ('surface', 'shaved') -> dict:
          rows, cols  pixel positions (layer px);
          channels    names used;
          fit label -> dict coef (pixels, 1 + k), left (pixels,),
                       median (list: e, amounts, leftover; A),
                       of_mean (the same fit on the pad's mean list).
    """
    out = {}
    for shaved, m in maps.items():
        names = [n for n in m["A_shaved"] if n in refs["Y"]]
        w = np.array([1 / m["texture"][n] ** 2 for n in names])
        out[shaved] = {}
        for side, key, zkey in (("surface", "A_surface", "int_surface"),
                                ("shaved", "A_shaved", "int_shaved")):
            z = m[zkey]
            X = np.stack([m[key][n][z] for n in names], 1)
            ok = np.isfinite(X).all(1)
            rr, cc = np.nonzero(z)
            d = dict(rows=rr[ok], cols=cc[ok], channels=names)
            for lab, ks in fits.items():
                C = np.array([[refs[k][n] for k in ks] for n in names])
                coef, left = fit_pixels(X[ok], C, w)
                cm, lm = fit_pixels(X[ok].mean(0, keepdims=True), C, w)
                d[lab] = dict(coef=coef, left=left,
                              median=np.median(coef, 0).tolist()
                              + [float(np.median(left))],
                              of_mean=cm[0].tolist() + [float(lm[0])])
            out[shaved][side] = d
    return out


def yellow_share(coef):
    """Y / (Y + O + B) per pixel from a 'Y O B' coef array (e, Y, O, B)."""
    t = coef[:, 1:4].sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return coef[:, 1] / t


def summarize_amounts_3m(am):
    """Print the median amounts per pad and side, and the leftover."""
    print("\nStep 3m (b): each interior pixel = even darkening e + amounts of"
          " the reference colors\n  (amount = A in that color's darkest "
          "channel; leftover = rms over channels, mA; medians over pixels)")
    for shaved, sides in am.items():
        for side, d in sides.items():
            for lab in FITS_3M:
                f = d[lab]
                ks = FITS_3M[lab]
                med = f["median"]
                print(f"  {shaved} {FILES_3M[shaved]} {side:8s} {lab:8s} "
                      f"e {med[0]:+.3f}  " + "  ".join(
                          f"{k} {v:+.3f}" for k, v in zip(ks, med[1:-1]))
                      + f"   leftover {1000 * med[-1]:5.1f} mA (p95 "
                      f"{1000 * np.percentile(f['left'], 95):5.1f})")
            ys = yellow_share(d["Y O B"]["coef"])
            print(f"  {'':15s} {side:8s} yellow share Y/(Y+O+B): median "
                  f"{np.nanmedian(ys):.2f}, 10th-90th pct "
                  f"{np.nanpercentile(ys, 10):.2f}-{np.nanpercentile(ys, 90):.2f}"
                  f";  fit of the mean list: " + " ".join(
                      f"{v:+.3f}" for v in d["Y O B"]["of_mean"]))


def _map(d, vals, shape):
    """Pixel values back onto a (rows, cols) array, NaN elsewhere."""
    a = np.full(shape, np.nan)
    a[d["rows"], d["cols"]] = vals
    return a


def show_amounts_3m(maps, am, savefig=True):
    """
    Figure (b1): maps of e, Y, O, B and the leftover (3-color fit), one row
    per pad and side.  Figure (b2): per shaved pad, the yellow share
    histogram and Y against O, surface vs shaved.
    """
    import matplotlib.pyplot as plt
    rows = [(s, side) for s in am for side in ("surface", "shaved")]
    labs = ("even e", "Y", "O", "B", "leftover, mA")
    cmaps = ("Greys", "YlOrBr", "Oranges", "copper_r", "viridis")
    vals = {}
    for s, side in rows:
        c, left = am[s][side]["Y O B"]["coef"], am[s][side]["Y O B"]["left"]
        vals[s, side] = [c[:, 0], c[:, 1], c[:, 2], c[:, 3], 1000 * left]
    lims = []
    for j in range(5):
        v = np.concatenate([vals[k][j] for k in rows])
        lo, hi = np.percentile(v, [1, 99])
        lims.append((min(lo, 0) if j < 4 else 0, hi))
    fig, axs = plt.subplots(len(rows), 6, figsize=(13, 2.4 * len(rows)),
                            layout="constrained")
    for i, (s, side) in enumerate(rows):
        f = s if side == "shaved" else FILES_3M[s]
        z = maps[s]["int_shaved" if side == "shaved" else "int_surface"]
        b = _box(f, "", z.shape, margin=1)
        im = _photo(f)
        axs[i, 0].imshow(im[2 * b[0].start:2 * b[0].stop,
                            2 * b[1].start:2 * b[1].stop])
        axs[i, 0].set_title(f"{f} ({'shaved' if side == 'shaved' else 'surface'})"
                            "\ncamera color photo", fontsize=8)
        d = am[s][side]
        for j in range(5):
            a = _map(d, vals[s, side][j], z.shape)
            h = axs[i, j + 1].imshow(a[b], cmap=cmaps[j], vmin=lims[j][0],
                                     vmax=lims[j][1])
            axs[i, j + 1].set_facecolor("0.85")
            axs[i, j + 1].set_title(f"{f} {labs[j]}", fontsize=8)
            if i == len(rows) - 1:
                fig.colorbar(h, ax=axs[:, j + 1], orientation="horizontal",
                             fraction=0.02, pad=0.01).set_label(
                    labs[j] + (" (A in the color's\ndarkest channel)"
                               if 0 < j < 4 else " (A)" if j == 0 else ""),
                    fontsize=7)
    for ax in axs.ravel():
        ax.set_xticks([])
        ax.set_yticks([])
    fig.suptitle("Step 3m (b1): each interior pixel = even darkening e + Y "
                 "C1052 + O C1054 + B C1071 (3-color fit); darker = more; "
                 "gray = not fitted (outside the interior)", fontsize=9)
    fig2, ax2 = plt.subplots(len(am), 2, figsize=(10, 3.2 * len(am)),
                             layout="constrained")
    for i, s in enumerate(am):
        for side, col in (("surface", "saddlebrown"), ("shaved", "goldenrod")):
            c = am[s][side]["Y O B"]["coef"]
            lab = f"{s if side == 'shaved' else FILES_3M[s]} {side}"
            ax2[i, 0].hist(np.clip(yellow_share(c), -0.5, 1.5),
                           np.linspace(-0.5, 1.5, 81), histtype="step",
                           color=col, label=lab, density=True)
            ax2[i, 1].scatter(c[:, 1], c[:, 2], s=3, alpha=0.4, color=col,
                              label=lab)
        ax2[i, 0].set_xlabel("yellow share Y / (Y + O + B)  (1 = all "
                             "yellow, 0 = no yellow)", fontsize=8)
        ax2[i, 0].set_ylabel("share of pixels (density)", fontsize=8)
        ax2[i, 0].legend(fontsize=7)
        ax2[i, 1].set_xlabel("Y amount (A in yellow's darkest channel)",
                             fontsize=8)
        ax2[i, 1].set_ylabel("O amount (A in orange's darkest channel)",
                             fontsize=8)
        ax2[i, 1].axhline(0, color="gray", lw=0.5)
        ax2[i, 1].axvline(0, color="gray", lw=0.5)
        ax2[i, 1].legend(fontsize=7, markerscale=3)
    fig2.suptitle("Step 3m (b2): surface vs shaved interior, 3-color fit; "
                  "one point per interior pixel", fontsize=9)
    if savefig:
        for name, f, note in (("depth_3m_amounts", fig, NOTE_AMOUNTS),
                              ("depth_3m_shares", fig2, NOTE_SHARES)):
            out = FIG / f"{name}.png"
            f.savefig(out, dpi=90, bbox_inches="tight")
            out.with_suffix(".txt").write_text(note + NOTE_FIT)
            print(f"fig saved to {out}")
    return fig, fig2


NOTE_FIT = """
The fit (depth_study.py, fit_pixels): for every interior pixel (8 or more
layer px from every pad edge), its list of A over the channels is
    A[c] = e + Y * y[c] + O * o[c] + B * b[c] + leftover[c]
where y, o, b are the reference strips' mean lists (Y C1052 12.8 ug/L, O
C1054 40 ug/L, B C1071 320 ug/L), each scaled to 1 in its darkest channel,
so an amount is "A in that color's darkest channel".  e is the even
darkening, the same in every channel (shadows from the shaving's ridges,
surface effects).  Channels are weighted by 1 / (dry-pad texture)^2.
A = -log10(R / dry-pad R): bigger = darker.  Shaved pads are divided by a
smooth model of the original strip's pre-image; surfaces by their own
pre-image lined up (as step 3l).  G = mean of the Gb and Gr layers.
C1068 is strip C1066 exposed a second time; its pre-image is C1066's.
"""

NOTE_AMOUNTS = """\
depth_3m_amounts.png  (depth_study.py, show_amounts_3m; step 3m (b1))

One row per pad: each original strip's surface (C file), then its shaved
pad (S file).  Columns: the camera's color photo; maps of the even
darkening e, the Y, O and B amounts, and the leftover (rms over channels of
measured minus fitted A, mA).  One color scale per column, shared by all
rows; darker = more.  Gray = not fitted.
"""

NOTE_SHARES = """\
depth_3m_shares.png  (depth_study.py, show_amounts_3m; step 3m (b2))

One row per shaved pad.  Left: histogram of each pixel's yellow share
Y / (Y + O + B), surface (brown) vs shaved interior (gold); 1 = all yellow,
0 = no yellow (values outside -0.5..1.5 are drawn at the ends).  Right: each
pixel's Y amount against its O amount.
"""


# ── step (c): do the most yellow interior pixels match yellow? ─────────

#: Pixels of the shaved pad taken as "deep yellow": yellow share
#: Y / (Y + O + B) at least this in the 3-color fit (step b).
SHARE_MIN_3M = 0.9
#: Candidate yellow references: C1052 (12.8 ug/L, the 3l yellow) and C1057
#: (5 ug/L, mostly surface; carries some V).
YELLOWS_3M = {"Y C1052": ("C1052",), "Y C1057": ("C1057",)}


def yellow_check_3m(m, d, yellows, shaved="S1064", share_min=SHARE_MIN_3M):
    """
    Step (c): do the shaved pad's most yellow pixels have the shape of a
    yellow reference?  (Bill's stop rule for 3m.)

    The pixels with yellow share >= share_min (step b) are averaged into
    one list of A over the channels, a_c.  For each yellow reference list
    y_c (raw A), the fit
        a_c = e + k * y_c + leftover_c
    (e even darkening, k how much of that yellow) is made with every
    channel weighted equally.  The question is whether the leftover is as
    small as the measurement allows.  Its yardsticks:
      se_c   the standard error of a_c: the spread of the selected pixels
             in channel c divided by sqrt(number of pixels), A (texture
             differs from pixel to pixel, so this is an upper bound for
             a mean list);
      1.7 mA the shape difference of the two 4 ug/L strips C1062 and
             C1063 (3l), the best agreement two strips have shown.

    Args:
        m: `maps_3m` result for `shaved`.
        d: `amounts_3m` result for `shaved`, side 'shaved'.
        yellows: name -> {channel name: raw A list value}.
        shaved, share_min: as above.

    Returns:
        dict: n (pixels), channels, a (mean list, A), se (A), and per
        yellow: e, k, fitted, leftover (per channel, A), rms (A).
    """
    c = d["Y O B"]["coef"]
    sel = yellow_share(c) >= share_min
    names = d["channels"]
    X = np.stack([m["A_shaved"][n][d["rows"], d["cols"]] for n in names], 1)
    Xs = X[sel]
    a = Xs.mean(0)
    se = Xs.std(0, ddof=1) / np.sqrt(len(Xs))
    out = dict(n=int(sel.sum()), channels=names, a=a.tolist(),
               se=se.tolist(), fits={})
    for lab, y in yellows.items():
        yv = np.array([y[n] for n in names])
        S = np.column_stack([np.ones(len(yv)), yv])
        coef, *_ = np.linalg.lstsq(S, a, rcond=None)
        fit = S @ coef
        left = a - fit
        out["fits"][lab] = dict(e=float(coef[0]), k=float(coef[1]),
                                fitted=fit.tolist(), leftover=left.tolist(),
                                rms=float(np.sqrt((left ** 2).mean())))
    return out


def summarize_yellow_check(res, shaved="S1064"):
    """Print step (c)'s table."""
    print(f"\nStep 3m (c): {shaved}'s {res['n']} most yellow interior pixels "
          f"(yellow share >= {SHARE_MIN_3M}) vs yellow references;\n  fit "
          "a = e + k * yellow list, all channels weighted equally; mA = "
          "0.001 A")
    labs = list(res["fits"])
    print("  channel         mean A  se mA | " + " | ".join(
        f"{lab}: leftover mA" for lab in labs))
    for i, n in enumerate(res["channels"]):
        print(f"  {n:15s} {res['a'][i]:+.3f}  {1000 * res['se'][i]:4.1f}  | "
              + " | ".join(f"{1000 * res['fits'][lab]['leftover'][i]:+14.1f}"
                           for lab in labs))
    for lab in labs:
        f = res["fits"][lab]
        print(f"  {lab}: e {f['e']:+.3f} A, k {f['k']:.3f}, leftover rms "
              f"{1000 * f['rms']:.1f} mA  (median se "
              f"{1000 * np.median(res['se']):.1f} mA; C1062 vs C1063 1.7 mA)")


def show_yellow_check(res, shaved="S1064", savefig=True):
    """
    Figure (c): the most yellow pixels' mean list beside each fitted yellow
    (top) and the leftover with +-2 standard errors (bottom), linked x.
    """
    import matplotlib.pyplot as plt
    names = res["channels"]
    x = np.arange(len(names))
    fig, axs = plt.subplots(2, 1, figsize=(11, 7), sharex=True,
                            layout="constrained")
    se2 = 2000 * np.array(res["se"])
    axs[0].errorbar(x, res["a"], yerr=np.array(se2) / 1000, fmt="o",
                    color="goldenrod", ms=4,
                    label=f"{shaved}, {res['n']} most yellow pixels (mean)")
    for (lab, f), col in zip(res["fits"].items(), ("darkorange", "olive")):
        axs[0].plot(x, f["fitted"], "-", color=col,
                    label=f"e + k x {lab}  (e {f['e']:+.3f}, k {f['k']:.2f})")
        axs[1].plot(x, 1000 * np.array(f["leftover"]), "o-", color=col,
                    ms=3, label=f"{lab}: rms {1000 * f['rms']:.1f} mA")
    axs[1].fill_between(x, -se2, se2, color="0.85",
                        label="+-2 standard errors of the mean list")
    axs[1].axhline(0, color="k", lw=0.6)
    axs[0].set_ylabel("A (bigger = darker)")
    axs[1].set_ylabel("leftover, mA\n(measured - fitted)")
    axs[1].set_xticks(x)
    axs[1].set_xticklabels(names, rotation=75, fontsize=8)
    axs[0].legend(fontsize=8)
    axs[1].legend(fontsize=8)
    fig.suptitle(f"Step 3m (c): do {shaved}'s most yellow interior pixels "
                 "(yellow share >= {:.1f}) have the shape of yellow?".format(
                     SHARE_MIN_3M), fontsize=9)
    if savefig:
        out = FIG / "depth_3m_yellow_check.png"
        fig.savefig(out, dpi=90, bbox_inches="tight")
        out.with_suffix(".txt").write_text(NOTE_YELLOW.format(
            shaved=shaved, share=SHARE_MIN_3M, n=res["n"]))
        print(f"fig saved to {out}")
    return fig


NOTE_YELLOW = """\
depth_3m_yellow_check.png  (depth_study.py, show_yellow_check; step 3m (c))

The question: where {shaved} is cut deepest, is its color the yellow of
the reference strips?  ({shaved} was shaved from C1064, 40 ug/L, whose
surface reads orange.)

The {n} interior pixels of {shaved} whose yellow share Y / (Y + O + B) is
{share} or more in the 3-color fit (step b, depth_3m_shares.png) are
averaged into one list of A over the channels (top, gold dots; bars = 2
standard errors).  A = -log10(R / dry-pad R), bigger = darker; G = mean of
the Gb and Gr layers.

Each yellow reference (C1052, 12.8 ug/L, the 3l yellow; C1057, 5 ug/L) is
fitted to it as  e + k x reference list  (e = an even darkening, the same
in every channel; k = how much of that yellow), all channels weighted
equally (lines, top).  Bottom: the leftover, measured minus fitted, mA
(0.001 A), with the band of +-2 standard errors of the mean list.  A
leftover inside the band, or near the 1.7 mA by which the two 4 ug/L strips
differ, means the shape matches.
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
        b     ref_lists_3m, amounts_3m -> terminal,
              color_out/depth_3m_amounts.json; show_amounts_3m ->
              fig/depth_3m_amounts.png, depth_3m_shares.png (+ .txt)
        c     yellow_check_3m -> terminal,
              color_out/depth_3m_yellow_check.json; show_yellow_check ->
              fig/depth_3m_yellow_check.png (+ .txt)
    """
    maps, dropped = {}, {}
    for shaved, orig in FILES_3M.items():     # steps 1 (needed by all)
        keep, dropped[shaved] = channels_3m(shaved, orig)
        maps[shaved] = maps_3m(shaved, orig, keep)
    for shaved, orig in FILES_3M.items():
        m = maps[shaved]
        if 0:   # step 2 and figure (a)  (DONE 2026-11-22)
            off = offset_3m(m)
            summarize_3m(shaved, orig, dropped[shaved], m, off)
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
                                 "the pad, same photo), A; NaN where the "
                                 "bare-strip region was not found (S1068)",
                    drypad_vs_bare="-log10(R dry pad / R bare strip) in the "
                                   "original's pre-image, A",
                    texture="rms of the pre-image minus its model over the "
                            "interior, A"),
                dropped=dropped[shaved], reads=m["reads"],
                texture=m["texture"], offset=off))
            show_maps_3m(shaved, orig, m)
    if 1:   # step (b)
        chans = sorted({tuple(n.split(".")) for m in maps.values()
                        for n in m["A_shaved"]},
                       key=lambda c: (LEDS_3M.index(c[0]),
                                      LAYERS_3M.index(c[1])))
        scaled, raw = ref_lists_3m(chans)
        names = [name_3m(c) for c in chans]
        refs = {k: dict(zip(names, v)) for k, v in scaled.items()}
        am = amounts_3m(maps, refs)
        summarize_amounts_3m(am)
        _save("depth_3m_amounts", dict(
            about=dict(
                what="Step 3m (b): each interior pixel = e + amounts of the "
                     "reference colors; depth_study.py amounts_3m",
                refs="reference lists, mean A per channel over the strip's "
                     "interior: raw (A) and scaled (1 in the darkest "
                     "channel); " + ", ".join(f"{k} = {'+'.join(v)}"
                                              for k, v in REFS_3M.items()),
                median="per pad and side, per fit: median over pixels of "
                       "e, the amounts (A in each color's darkest channel), "
                       "and the leftover (rms over channels, A)",
                of_mean="the same fit on the pad's mean list"),
            channels=names, refs_raw=raw, refs_scaled=scaled,
            pads={s: {side: {lab: dict(median=d[lab]["median"],
                                       of_mean=d[lab]["of_mean"])
                             for lab in FITS_3M} | dict(
                                 n_pixels=len(d["rows"]),
                                 channels=d["channels"])
                      for side, d in sides.items()}
                  for s, sides in am.items()}))
        show_amounts_3m(maps, am)
    if 1:   # step (c): the most yellow S1064 pixels vs yellow references
        ys, yraw = ref_lists_3m(chans, YELLOWS_3M)
        yel = {k: dict(zip(names, v)) for k, v in yraw.items()}
        res = yellow_check_3m(maps["S1064"], am["S1064"]["shaved"], yel)
        summarize_yellow_check(res)
        _save("depth_3m_yellow_check", dict(about=dict(
            what="Step 3m (c): S1064's most yellow interior pixels (yellow "
                 f"share >= {SHARE_MIN_3M}) vs yellow references; "
                 "depth_study.yellow_check_3m",
            a="mean A per channel of the selected pixels",
            se="standard error of a (pixel spread / sqrt(n)), A",
            fits="a = e + k * reference list (raw A), equal weights; "
                 "leftover per channel and rms, A"), **res))
        show_yellow_check(res)


if __name__ == "__main__":
    run()
