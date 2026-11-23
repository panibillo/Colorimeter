"""
color_study.py -- chain step 3 of the proof-of-concept work plan (the
document's step 8): yellow and brown.

THE QUESTION
    Do two reference color lists, one for the yellow and one for the
    brown, describe the F/G/H stains?  It could change whether the chain
    needs a third amount, and it gives the matrix that turns each pixel's
    channels into an amount of yellow and an amount of brown.  It ends
    with that matrix saved, a map of yellow and brown per pad, and the
    size of whatever the two colors leave unexplained compared with the
    noise (work plan, step 3).  Bill also wants the change in yellow and
    in brown from C1047 (400 ug/L) to C1048 (the same strip re-exposed,
    800 ug/L in all) measured.

THE PARTS (each is a guarded block in `run()`)
    3a  the samples: chain_samples.py, the one sample list (done
        2026-11-13).
    3b  `pairing_check`, `show_pairing`: C1048's post-image divided by
        C1047's pre-image (Bill: "Use C1047 pre-image with C1048
        post-image").  C1048's pad is located on photo_red
        (chain_samples.PAD_FIT_CELLS), C1047's on every channel; the check
        is whether lining up the two leaves a false change at the edges.
    3b-ii `fit_basis_offsets`: Bill's question -- can a pad too dark for
        the usual all-channel fit be located on photo_red alone, plus an
        offset measured in its pre-image?
    3c  `yellow_brown`, `show_yellow_brown`: the reference lists, the
        matrix M, each pad's amounts of yellow and brown, and the
        leftover.  First pass 2026-11-13 (yellow C1042, brown C1048, with
        C1047 -> C1048).  Second pass 2026-11-15 on the new strips
        C1049-C1051 (yellow C1051, brown C1050, 4 frames averaged).
    3c-2 `show_scatter`: every pixel on two-channel graphs with the yellow
        and brown lines: is C1049's dot a mix of the two? (2026-11-15)
    3d  `color_count`: the check with principal components (2026-11-15).
    3e  `three_colors`: three reference colors, C1049's dot as the third.
    3f  `color_count_3f`: principal components again on C1052-C1055
        (2026-11-16), every LED and layer with a pre-image white: how many
        colors plus brightness.
    3f-2 `leave_one_out_3f`: the same with one strip left out.
    3g  `three_refs_3g`: yellow C1052, orange C1054, brown C1055 as
        reference colors; amounts and leftover per pixel.
    3h  `generic_white_3h`: Bill's question -- could strips without a full
        pre-image be divided by an average pre-image?  Measured on
        C1052-C1055 by using the other three strips' pre-images.
    3i  `count_3i`, `fit_3i`, `rank_3i`: seven strips C1057 ... C1055
        (5-600 ug/L, 2026-11-19): is there enough to tell yellow, orange
        and brown apart, each weighted equally, and which channels matter?

WORDS AND SYMBOLS
    R           a photo's reflectance at a pixel: the signal divided by
                the gray-chip level at that pixel (`shading_review.frame`).
                Bigger means lighter.
    A           absorbance, here A = -log10(R_post / R_pre), the pre-image
                lined up onto the post-image's pixels.  Bigger means
                darker (more dye).  0.01 A is about 2.3 % less light.
    channel     LED name . camera layer, e.g. photo_red.R.
    pairing     a post-image and the pre-image it is divided by.
    interior    pad pixels 8 or more layer pixels from every edge.
    bands 0-1   pad pixels within 2 layer pixels of their nearest edge
                (corners left out); white_study.zones_of.

Run with:  timeout -k 10 600 ../../.venv/bin/python3 -u color_study.py
"""
import json
import sys
from pathlib import Path

import numpy as np

import analysis_1 as a1
import chain_samples as cs
import shading_review as sr
import white_study as ws

HERE = Path(__file__).resolve().parent
OUT = HERE / "color_out"
FIG = HERE / "fig"

#: The pairings compared in 3b: (label, post-image file, pre-image file).
PAIRINGS = [("C1047 own pre-image", "C1047", "C1047"),
            ("C1048 with C1047's pre-image", "C1048", cs.pre_source("C1048"))]
#: Channels checked in 3b: one the dye barely absorbs, one it absorbs
#: strongly.
CHECK_CELLS = (("photo_red", "R"), ("green", "B"))
#: Edges, in white_study's order: left, right, top, bottom.
EDGE_NAMES = {"L": "left", "R": "right", "T": "top", "B": "bottom"}


def pair_A(post, pre, cell):
    """
    A for one pairing and channel, on the post-image's pixels.

    Args:
        post: file whose post-image is used.
        pre: file whose pre-image is used (lined up onto the post-image by
            the two pad fits, `white_study._carry`).
        cell: (led, layer).

    Returns:
        dict: R_pre (pre-image, its own pixels), R_post, R_pre_on_post,
        A (all arrays), zone (white_study.zones_of groups on the
        post-image), nearest (index of each pixel's nearest edge).
    """
    Rpost = np.array(sr.frame(post, cell, "")["R"], float)
    Rpre = np.array(sr.frame(pre, cell, a1.PRE)["R"], float)
    on = ws._carry(pre, a1.PRE, post, "", Rpre, Rpost.shape)
    with np.errstate(invalid="ignore", divide="ignore"):
        A = -np.log10(Rpost / on)
    zone, nearest, _ = ws.zones_of(post, "")
    return dict(R_pre=Rpre, R_post=Rpost, R_pre_on_post=on, A=A,
                zone=zone, nearest=nearest)


def pairing_check(pairings=PAIRINGS, cells=CHECK_CELLS):
    """
    Step 3b: does lining up C1047's pre-image onto C1048's post-image
    leave a false change at the edges?  Compared with C1047's own pairing.

    How, for each pairing and channel:
        1. A on the post-image's pixels (`pair_A`).
        2. The interior median of A.
        3. For each edge: the median of A over bands 0-1 of that edge,
           minus the interior median.  This strip has a lighter rim, about
           2-5 px wide, all round (less dye near the edges), so the edges
           read lighter in both pairings; what points to a misfit in
           lining up is a difference between the two pairings at one edge
           and not at the opposite one.
        4. The pad fits' widths (layer px) and which channels located them.

    Returns:
        list of dicts: pairing, post, pre, cell, A_interior, edge_minus_
        interior (dict edge -> A), width_post, width_pre, fit_cells_post,
        fit_cells_pre.
    """
    out = []
    for label, post, pre in pairings:
        for cell in cells:
            d = pair_A(post, pre, cell)
            A, zone, near = d["A"], d["zone"], d["nearest"]
            ok = np.isfinite(A)
            a_in = float(np.median(A[zone["interior"] & ok]))
            edges = {}
            for i, e in enumerate(ws.EDGES):
                m = zone["bands 0-1"] & (near == i) & ok
                edges[e] = float(np.median(A[m]) - a_in) if m.any() else None
            pp, pr = a1.pad_of(post, ""), a1.pad_of(pre, a1.PRE)
            out.append(dict(pairing=label, post=post, pre=pre,
                            cell=a1.cell_name(cell), A_interior=a_in,
                            edge_minus_interior=edges,
                            width_post=pp.width, width_pre=pr.width,
                            fit_cells_post=len(pp.cells),
                            fit_cells_pre=len(pr.cells)))
    a1.close_all()
    return out


def summarize_pairing(rows):
    """Print the 3b table."""
    print("Step 3b: lining up, C1047 own pairing against C1048 with "
          "C1047's pre-image")
    print("  A = -log10(R_post / R_pre lined up), darker +.  Edge columns: "
          "median A in bands 0-1 of that edge minus the interior median.")
    print(f"  {'pairing':32s}{'channel':>13s}{'interior':>10s}"
          + "".join(f"{EDGE_NAMES[e]:>9s}" for e in ws.EDGES)
          + f"{'width post/pre, px':>22s}")
    for r in rows:
        e = r["edge_minus_interior"]
        print(f"  {r['pairing']:32s}{r['cell']:>13s}{r['A_interior']:>10.4f}"
              + "".join(f"{e[k]:>+9.4f}" if e[k] is not None else
                        f"{'-':>9s}" for k in ws.EDGES)
              + f"{r['width_post']:>12.2f} / {r['width_pre']:.2f}")


def show_pairing(cell=("photo_red", "R"), pairings=PAIRINGS, savefig=True):
    """
    Check figure for 3b, one row per pairing: the pre-image as taken, the
    post-image, the pre-image lined up onto the post-image, and A.  The
    fitted pad of each photo is drawn in red.  R panels share one gray
    scale; the A panels share one color scale.

    Saved as fig/color_3b_pairing_<channel>.png, with a plain-language
    .txt beside it.
    """
    import matplotlib.pyplot as plt
    rows = [(label, post, pre, pair_A(post, pre, cell))
            for label, post, pre in pairings]
    rmax = max(np.nanpercentile(d["R_post"], 99.5) for *_, d in rows)
    amed = [np.nanmedian(d["A"][d["zone"]["interior"]]) for *_, d in rows]
    lo, hi = min(amed) - 0.08, max(amed) + 0.08
    name = a1.cell_name(cell)
    fig, axs = plt.subplots(len(rows), 4, figsize=(13, 3.6 * len(rows)))
    for (label, post, pre, d), ax in zip(rows, axs):
        panels = [(d["R_pre"], f"{pre} pre {name}, R", pre, a1.PRE),
                  (d["R_post"], f"{post} post {name}, R", post, ""),
                  (d["R_pre_on_post"], f"{pre} pre lined up onto "
                   f"{post} post", post, ""),
                  (d["A"], f"A = -log10(post / pre lined up)", post, "")]
        for k, (img, title, f, sec) in enumerate(panels):
            a = ax[k]
            if k < 3:
                a.imshow(img, cmap="gray", vmin=0, vmax=rmax)
            else:
                im = a.imshow(img, cmap="viridis", vmin=lo, vmax=hi)
                fig.colorbar(im, ax=a, fraction=0.046,
                             label="A (bigger = darker)")
            a.contour(a1.pad_of(f, sec).mask(0), levels=[0.5], colors="r",
                      linewidths=0.7)
            p = a1.pad_of(f, sec)
            a.set_xlim(p.aL - 12, p.aR + 12)
            a.set_ylim(p.bot + 10, p.top - 10)
            a.set_title(title, fontsize=8)
        ax[0].set_ylabel(label, fontsize=9)
    fig.suptitle(f"Step 3b: C1047 pre-image with C1047 and with C1048 "
                 f"post-images, {name}; red = fitted pad", fontsize=10)
    fig.tight_layout()
    if savefig:
        FIG.mkdir(exist_ok=True)
        out = FIG / f"color_3b_pairing_{name}.png"
        fig.savefig(out, dpi=100)
        out.with_suffix(".txt").write_text(PAIRING_NOTE.format(name=name))
        print(f"fig saved to {out}")
    a1.close_all()
    return fig


PAIRING_NOTE = """\
color_3b_pairing_{name}.png -- what the panels show
(made by color_study.py, show_pairing, 2026-11-13)

Two rows.  Top: strip C1047 (400 ug/L), its post-image divided by its own
pre-image, as the chain normally does.  Bottom: C1048, the same strip after
a second exposure to arsine (800 ug/L in all), divided by C1047's
pre-image (Bill: the C1048 file's own pre-image shows the already-stained
strip, so it is not a clean reference).

Columns, left to right:
  1. the pre-image, R: the photo divided by the gray chips at each pixel.
     Lighter = more light back.  Gray scale shared by the first three
     columns.
  2. the post-image, R, same scale.
  3. the pre-image moved onto the post-image's pixels ("lined up"), using
     the two fitted pads (white_study._carry).  If lining up is right, its
     pad sits exactly on the post-image's pad.
  4. A = -log10(post / lined-up pre), absorbance: bigger means darker,
     more dye.  Color scale shared by both rows.

Red outline: the fitted pad of the photo in that panel.  C1048's pad is
located on photo_red only (chain_samples.PAD_FIT_CELLS), because the dye
is so dark that the usual average of all channels loses its edges; C1047's
on all channels.  Axes: layer pixels (one layer pixel = 2 sensor pixels).

What to look for: in column 4, a thin light or dark line along one side
and not the opposite one means the two pads were not lined up exactly.
The strip has a lighter rim, about 2-5 px wide, all round (less dye near
the edges, most at the top); it shows in both rows and is real.
"""


# ── 3b-ii: photo_red-only fits against all-channel fits (Bill) ─────────

#: The channel a dark pad is located on (chain_samples.PAD_FIT_CELLS).
RED = (("photo_red", "R"),)
#: Fitted sides compared, in this order.
SIDE_NAMES = ("left", "right", "top", "bottom")


def _sides(p, y):
    """A pad fit's left and right columns at row y, and its top and bottom
    rows, layer px."""
    return np.array([p.aL + p.m * (y - p.yc), p.aR + p.m * (y - p.yc),
                     p.top, p.bot])


def fit_basis_offsets(sets=None):
    """
    Bill (2026-11-13): can the offset of a photo_red-only pad fit from the
    usual all-channel fit be measured in the pre-image, so that a
    post-image could be located on photo_red alone (a pad too dark for the
    all-channel fit) and still sit where the all-channel fit would put it?

    How, for every file holding both images (chain_samples, own
    pre-image):
        1. Pre-image: the usual fit (`analysis_1.pad_of`, all channels) and
           a photo_red-only fit (same layout, guided by itself).
        2. Post-image: the usual fit (guided by the usual pre-image fit)
           and a photo_red-only fit (guided by the photo_red pre-image fit).
        3. offset = all-channel minus photo_red-only, for the left and
           right sides (at the pad's middle row), the top and the bottom.
        4. The test: the post-image offset minus the same file's
           pre-image offset.  Near 0 means the pre-image offset carries
           over, and photo_red-only plus that offset finds the all-channel
           position.

    Returns:
        list of dicts: holder, file, offset_pre, offset_post, post_minus_pre
        (each [left, right, top, bottom], layer px), and edge_rms of the
        four fits (all_pre, red_pre, all_post, red_post).
    """
    from padrect import PadRect
    sets = cs.sets_with_own_pre() if sets is None else sets
    out = []
    for hold, samples in sets.items():
        for smp, files in samples.items():
            for f in files:
                lay = a1.CAP_LAYOUT.get(a1._cap_style(f))
                try:
                    ap, aq = a1.pad_of(f, a1.PRE), a1.pad_of(f, "")
                    rp = PadRect(a1.open_sample(f, a1.PRE), rung=a1.PAD_RUNG,
                                 layout=lay, cells=RED)
                    rp.guide_sides()
                    rq = PadRect(a1.open_sample(f, ""), rung=a1.PAD_RUNG,
                                 layout=lay, prior=rp, cells=RED)
                except Exception as e:
                    print(f"  {f}: skipped ({e})")
                    continue
                op = _sides(ap, (ap.top + ap.bot) / 2) - _sides(
                    rp, (ap.top + ap.bot) / 2)
                oq = _sides(aq, (aq.top + aq.bot) / 2) - _sides(
                    rq, (aq.top + aq.bot) / 2)
                out.append(dict(holder=hold, file=f, offset_pre=op.tolist(),
                                offset_post=oq.tolist(),
                                post_minus_pre=(oq - op).tolist(),
                                edge_rms=[ap.edge_rms, rp.edge_rms,
                                          aq.edge_rms, rq.edge_rms]))
            a1.close_all()
    return out


def summarize_offsets(rows):
    """Print the 3b-ii summary: the pre-image offsets and how well they
    carry over to the post-image."""
    A = np.array([r["offset_pre"] for r in rows])
    D = np.array([r["post_minus_pre"] for r in rows])
    E = np.array([r["edge_rms"] for r in rows])
    print("Step 3b-ii: pad fit on all channels minus fit on photo_red only, "
          "layer px (+ = all-channel fit further right or down)")
    print(f"  {len(rows)} files.  {'':28s}" + "".join(f"{n:>9s}"
                                                     for n in SIDE_NAMES))
    for lab, v in (("pre-image offset, mean", A.mean(0)),
                   ("pre-image offset, sd", A.std(0, ddof=1)),
                   ("post minus pre offset, mean", D.mean(0)),
                   ("post minus pre offset, sd", D.std(0, ddof=1)),
                   ("post minus pre, largest |.|", np.abs(D).max(0))):
        print(f"  {lab:38s}" + "".join(f"{x:>+9.2f}" for x in v))
    for h in sorted({r["holder"] for r in rows}):
        Ah = np.array([r["offset_pre"] for r in rows if r["holder"] == h])
        print(f"  holder {h} ({len(Ah)} files), pre-image offset mean"
              + "".join(f"{x:>+9.2f}" for x in Ah.mean(0)))
    print("  edge rms, median px: pre all %.2f, red %.2f; post all %.2f, "
          "red %.2f" % tuple(np.median(E, 0)))


ABOUT_OFFSETS = {
    "what": "Step 3b-ii (Bill's question, 2026-11-13): offset of a "
            "photo_red-only pad fit from the usual all-channel fit, in the "
            "pre-image and the post-image of each file.  "
            "color_study.fit_basis_offsets().",
    "offset_pre, offset_post": "[left, right, top, bottom]: all-channel "
                               "fit minus photo_red-only fit, layer pixels "
                               "(one layer pixel = 2 sensor pixels); left "
                               "and right at the pad's middle row; + = "
                               "all-channel fit further right or down",
    "post_minus_pre": "offset_post - offset_pre, layer pixels: how well "
                      "the pre-image offset predicts the post-image one",
    "edge_rms": "rms of each fit's edge points about its straight sides, "
                "layer pixels: [all pre, red pre, all post, red post]",
}


# ── 3c: the yellow and brown reference colors, and the amounts ─────────
#
# Chain step 8 (tex/chain_unified.tex): each pixel's list of absorbances,
# one per channel, is written as  A = gamma*1 + c_Y*y + c_B*b + leftover,
# where 1 is the list of all ones (an even darkening in every channel:
# brightness), y the yellow reference list and b the brown one.  With
# S = [1 y b] (one column each), the matrix M = (S^T S)^-1 S^T turns a
# pixel's list into (gamma, c_Y, c_B) in one multiplication.

#: The channels used: each pre-image LED's main layer, and all three green
#: layers (the two greens are never averaged).  Only channels present in
#: the pre-images can be used.
CHANNELS = (("violet", "B"), ("royal_blue", "B"), ("cyan", "B"),
            ("green", "Gb"), ("green", "Gr"), ("green", "B"),
            ("photo_red", "R"))
#: The reference pads.  2026-11-13 first pass: yellow C1042, brown C1048
#: (older strips; their pre-images clip on the pad in five channels).
#: 2026-11-15 (Bill): yellow from C1051 (12 ug/L, all yellow, perhaps not
#: the deepest yellow possible), brown from C1050 (600 ug/L, all brown),
#: both with 4 averaged frames per channel and no clipping.
YELLOW_REF, BROWN_REF = "C1051", "C1050"
#: The pads used with these references: the three strips of 2026-11-15
#: (holder H, 4 repeat frames).  C1049 (20 ug/L) has a dark dot in the
#: center that Bill expects to be a mix of yellow and brown, with the
#: deepest yellow nearest the dot.
NEW_FILES = {"C1051": "C1051", "C1049": "C1049", "C1050": "C1050"}


def _usable(f, cell, sec):
    try:
        return a1.rung_verdict(f, cell, sec)[0] is not None
    except Exception:
        return False


def first_files(sets=None):
    """Sample -> its first file (its first post-image), from chain_samples."""
    sets = cs.SETS if sets is None else sets
    return {smp: files[0] for v in sets.values() for smp, files in v.items()}


def usable_channels(files, channels=CHANNELS):
    """
    The channels usable (a readable exposure, `analysis_1.rung_verdict`)
    in every post-image of `files` and in the pre-image each is paired
    with.  Prints the ones dropped and why.
    """
    keep = []
    for cell in channels:
        bad = [f for f in files if not (_usable(f, cell, "") and _usable(
            cs.pre_source(f), cell, a1.PRE))]
        if bad:
            print(f"  {a1.cell_name(cell)} dropped: not usable in {bad}")
        else:
            keep.append(cell)
    return keep


def pad_lists(f, channels):
    """
    Every pad pixel's list of absorbances for one post-image.

    Returns:
        (A, zone, pad): A array (channels, rows, cols), A = -log10(R_post /
        R_pre lined up), with the pre-image from chain_samples.pre_source;
        zone, the white_study.zones_of groups; pad, bool array of the pad
        pixels (interior, bands and corners) where every channel is finite.
    """
    pre = cs.pre_source(f)
    A = np.stack([pair_A(f, pre, cell)["A"] for cell in channels])
    zone, _, _ = ws.zones_of(f, "")
    pad = np.zeros(A.shape[1:], bool)
    for zn in ws.ZONES + ("corner",):
        pad |= zone[zn]
    pad &= np.isfinite(A).all(0)
    return A, zone, pad


def unmix_matrix(*refs):
    """
    S = [1 refs...] (one column each) and M = (S^T S)^-1 S^T; M S is the
    identity.  unmix_matrix(y, b) for two colors, (y, b, d) for three.
    """
    S = np.column_stack([np.ones(len(refs[0]))] + list(refs))
    return S, np.linalg.inv(S.T @ S) @ S.T


def yellow_brown(files=None, channels=None):
    """
    Step 3c: the reference lists y and b, the matrix M, and each pad's
    amounts of yellow and brown.

    How:
        1. Channels: `usable_channels` over every first post-image.
        2. y: the mean list over YELLOW_REF's interior; b: the same over
           BROWN_REF's.  (Means over about 900 pixels, so their noise is
           small.)
        3. S = [1 y b], M = (S^T S)^-1 S^T (`unmix_matrix`).
        4. For every pad pixel: (gamma, c_Y, c_B) = M A.  c_Y = 1 means as
           much yellow as YELLOW_REF's interior on average; c_B = 1 as much
           brown as BROWN_REF's.  gamma is an even darkening of every
           channel, in A.
        5. leftover = A - S (M A): what the two colors and brightness
           cannot describe; its size per pixel is the root mean square
           over the channels, in A.

    Returns:
        dict: channels, y, b, M (rows gamma, c_Y, c_B), pads (list of
        dicts: sample, file, pre, conc, n, interior medians of gamma, c_Y,
        c_B, pad means of c_Y and c_B, leftover rms median over the
        interior, A).
    """
    files = files or NEW_FILES
    chans = channels or usable_channels(list(files.values()))
    if len(chans) < 3:
        raise ValueError(
            f"step 3c needs at least 3 usable channels (brightness, yellow, "
            f"brown), found {len(chans)}: {[a1.cell_name(c) for c in chans]}."
            f"  Since C1039 the pre-images clip on the pad in violet.B, "
            f"royal_blue.B, cyan.B, green.Gb and green.Gr (2026-11-13).")
    ref = {}
    for smp in (YELLOW_REF, BROWN_REF):
        A, zone, pad = pad_lists(files[smp], chans)
        z = zone["interior"] & pad
        ref[smp] = A[:, z].mean(1)
    y, b = ref[YELLOW_REF], ref[BROWN_REF]
    S, M = unmix_matrix(y, b)
    rows = []
    for smp, f in files.items():
        A, zone, pad = pad_lists(f, chans)
        X = A[:, pad]                                 # channels x pixels
        g, cy, cb = M @ X
        left = X - S @ np.vstack([g, cy, cb])
        rms = np.sqrt((left ** 2).mean(0))
        inner = zone["interior"][pad]
        rows.append(dict(sample=smp, file=f, pre=cs.pre_source(f),
                         conc=cs.concentration(smp), n=int(pad.sum()),
                         gamma=float(np.median(g[inner])),
                         c_Y=float(np.median(cy[inner])),
                         c_B=float(np.median(cb[inner])),
                         c_Y_pad_mean=float(cy.mean()),
                         c_B_pad_mean=float(cb.mean()),
                         leftover_rms=float(np.median(rms[inner]))))
        a1.close_all()
    return dict(channels=[a1.cell_name(c) for c in chans], y=y.tolist(),
                b=b.tolist(), M=M.tolist(), pads=rows)


def summarize_yellow_brown(res):
    """Print the 3c reference lists, the matrix and the table of pads."""
    ch = res["channels"]
    print("Step 3c: reference lists, A (bigger = darker)")
    print(f"  {'':10s}" + "".join(f"{c:>13s}" for c in ch))
    for name, v in (("yellow y", res["y"]), ("brown b", res["b"])):
        print(f"  {name:10s}" + "".join(f"{x:>13.4f}" for x in v))
    y, b = np.array(res["y"]), np.array(res["b"])
    ang = np.degrees(np.arccos(y @ b / np.linalg.norm(y) / np.linalg.norm(b)))
    print(f"  angle between y and b: {ang:.0f} deg (0 = same color)")
    print("  M, rows gamma, c_Y, c_B (each a weighted sum of the channels):")
    for name, r in zip(("gamma", "c_Y", "c_B"), res["M"]):
        print(f"  {name:10s}" + "".join(f"{x:>+13.3f}" for x in r))
    print(f"\n  {'sample':8s}{'ug/L':>7s}{'gamma A':>9s}{'c_Y':>8s}{'c_B':>8s}"
          f"{'c_Y pad':>9s}{'c_B pad':>9s}{'leftover A':>12s}{'pixels':>8s}"
          "   (c_ = interior medians; pad = mean over the whole pad)")
    for r in res["pads"]:
        c = "-" if r["conc"] is None else f"{r['conc']:g}"
        print(f"  {r['sample']:8s}{c:>7s}{r['gamma']:>+9.4f}{r['c_Y']:>8.3f}"
              f"{r['c_B']:>8.3f}{r['c_Y_pad_mean']:>9.3f}"
              f"{r['c_B_pad_mean']:>9.3f}{r['leftover_rms']:>12.4f}"
              f"{r['n']:>8d}")
    by = {r["sample"]: r for r in res["pads"]}
    if "C1047" in by and "C1048" in by:
        a, b2 = by["C1047"], by["C1048"]
        print(f"\n  C1047 -> C1048 (pad means): yellow {a['c_Y_pad_mean']:.3f}"
              f" -> {b2['c_Y_pad_mean']:.3f}, brown {a['c_B_pad_mean']:.3f}"
              f" -> {b2['c_B_pad_mean']:.3f}")


def true_color(f):
    """
    A plain color picture of a post-image, for looking at only: the white
    LED's R, Gr and B layers, each divided by the mean of its two gray
    chips, so all pictures share one scale and a gray chip shows as mid
    gray.  Not used in any number.  The white frame is read directly (its
    first frame), because in Gr it clips on the pad (26 % on C1051), which
    the screens in `sr.frame` reject; a clipped pixel shows as white here.

    Returns:
        array (rows, cols, 3), values 0-1 (red, green, blue).
    """
    c = a1.open_sample(f, "")
    lab = c.labels("white")[0]
    chips = a1._region(f, a1.ROIGRAY1, "") | a1._region(f, a1.ROIGRAY2, "")
    out = []
    for lay in ("R", "Gr", "B"):
        sig = c.layer("white", lab, lay)[0]
        out.append(sig / np.mean(sig[chips]) * GRAY_SHOWN)
    return np.clip(np.nan_to_num(np.dstack(out)), 0, 1)


#: Display level of a gray chip in `true_color` (0-1).
GRAY_SHOWN = 0.3


def _amount_maps(f, chans, S, M):
    """c_Y, c_B and leftover maps (rows, cols), NaN off the pad."""
    A, zone, pad = pad_lists(f, chans)
    maps = np.full((3,) + A.shape[1:], np.nan)
    X = A[:, pad]                                # channels x pixels
    g, cy, cb = M @ X                            # each: one value per pixel
    left = X - S @ np.vstack([g, cy, cb])        # channels x pixels
    maps[0][pad], maps[1][pad] = cy, cb
    maps[2][pad] = np.sqrt((left ** 2).mean(0))  # rms over the channels
    return maps


def show_yellow_brown(res, savefig=True):
    """
    Step 3c approval figure: for every pad (columns), a plain color
    picture (`true_color`), then the yellow amount c_Y, the brown amount
    c_B and the leftover, on shared scales.  Saved as
    fig/color_3c_yellow_brown.png, with a plain-language .txt beside it.
    """
    import matplotlib.pyplot as plt
    chans = [tuple(c.split(".")) for c in res["channels"]]
    S, M = unmix_matrix(np.array(res["y"]), np.array(res["b"]))
    pads = sorted(res["pads"], key=lambda r: (r["conc"] is None,
                                              r["conc"] or 0))
    fig, axs = plt.subplots(4, len(pads), figsize=(2.3 * len(pads) + 1.6, 10),
                            squeeze=False)
    rows = (("yellow amount c_Y", -0.5, 2.5, "YlOrBr"),
            ("brown amount c_B", -0.5, 2.5, "copper_r"),
            ("leftover, A (rms over channels)", 0, 0.05, "Greys"))
    for j, r in enumerate(pads):
        maps = _amount_maps(r["file"], chans, S, M)
        p = a1.pad_of(r["file"], "")
        c = "?" if r["conc"] is None else f"{r['conc']:g}"
        panels = [(true_color(r["file"]), None)] + [
            (m, spec) for m, spec in zip(maps, rows)]
        for i, (m, spec) in enumerate(panels):
            ax = axs[i, j]
            if spec is None:
                ax.imshow(m)
            else:
                im = ax.imshow(m, cmap=spec[3], vmin=spec[1], vmax=spec[2])
                if j == len(pads) - 1:
                    fig.colorbar(im, ax=axs[i, :], fraction=0.03, pad=0.02,
                                 label=spec[0])
            ax.set_xlim(p.aL - 3, p.aR + 3)
            ax.set_ylim(p.bot + 3, p.top - 3)
            ax.set_xticks([]); ax.set_yticks([])
            if i == 0:
                ax.set_title(f"{r['sample']}, {c} ug/L, post", fontsize=9)
        a1.close_all()
    for i, lab in enumerate(("white LED\nphoto", "yellow", "brown",
                             "leftover")):
        axs[i, 0].set_ylabel(lab, fontsize=9)
    fig.suptitle(f"Step 3c: amounts of yellow (1 = {YELLOW_REF} interior "
                 f"average) and brown (1 = {BROWN_REF} interior average), "
                 "and what they leave over", fontsize=10)
    if savefig:
        FIG.mkdir(exist_ok=True)
        out = FIG / "color_3c_yellow_brown.png"
        fig.savefig(out, dpi=100)
        out.with_suffix(".txt").write_text(YB_NOTE.format(
            y=YELLOW_REF, b=BROWN_REF, ch=", ".join(res["channels"])))
        print(f"fig saved to {out}")
    return fig


YB_NOTE = """\
color_3c_yellow_brown.png -- what the panels show
(made by color_study.py, show_yellow_brown; second pass 2026-11-15)

One column per strip, its post-image, ordered by arsenic (ug/L in the
column title).  Each channel is the average of 4 repeat photos.

Top row: a plain color picture, for the eye only: the white LED photo,
each camera layer divided by its gray chips.

The other rows come from each pixel's absorbances in these channels:
{ch}.
A = -log10(post-image / pre-image lined up), bigger = darker.  One matrix
multiplication (chain step 8) splits each pixel's list into an even
darkening of every channel (not shown), an amount of yellow and an amount
of brown.

Second row, yellow amount c_Y: 1 = as much yellow as the average of
{y}'s interior (the yellow reference).  0 = none.  Darker = more.
Below 0 (palest) means the pixel cannot be a positive mix of the two
references.

Third row, brown amount c_B: 1 = as much brown as the average of {b}'s
interior (the brown reference).  Darker = more.

Bottom row, leftover: what the even darkening, the yellow and the brown
together cannot describe, per pixel, as the root mean square over the
channels, in A.  Camera noise alone, after averaging 4 photos, gives
about 0.003-0.005 A per channel here (post and pre-image together).  More
than that means a third color, or a pixel at the edge where the channels
see slightly different spots.

Axes: the pad, layer pixels (one layer pixel = 2 sensor pixels).
"""

ABOUT_YB = {
    "what": "Step 3c: yellow and brown reference lists, the unmixing "
            "matrix, and each pad's amounts.  color_study.yellow_brown().",
    "A": "absorbance, -log10(R_post / R_pre lined up), bigger = darker; "
         "each R from the average of a channel's repeat frames",
    "channels": "LED.layer of each entry in y, b and the columns of M",
    "y, b": f"yellow and brown reference lists: mean A over the interior "
            f"of {YELLOW_REF} (yellow) and of {BROWN_REF} (brown)",
    "M": "rows gamma, c_Y, c_B: M = (S^T S)^-1 S^T with S = [1 y b]; "
         "(gamma, c_Y, c_B) = M A for a pixel's list A",
    "gamma": "even darkening of every channel, A (interior median)",
    "c_Y, c_B": "amounts of yellow and brown, no units: 1 = the reference "
                "pad's interior average (interior medians)",
    "c_Y_pad_mean, c_B_pad_mean": "the same, mean over every pad pixel",
    "leftover_rms": "median over the interior of the per-pixel root mean "
                    "square of A - S (M A), A",
    "conc": "arsenic, ug/L (chain_samples.concentration)",
    "n": "pad pixels used",
}


# ── 3c-2: every pixel on two-channel graphs, with the yellow and brown
#    lines ──────────────────────────────────────────────────────────────
#
# On a graph of one channel's A against another's, a pure color is a
# straight line from (0, 0): twice the dye, twice the A in both channels.
# A pixel that is a mix of yellow and brown (positive amounts of each)
# lies in the wedge between the two lines.  An even darkening moves a
# pixel along the 45-degree diagonal.  A pixel outside the wedge, by more
# than its noise, is not a mix of these two references.

#: The x axis of every panel: the channel the stains absorb most strongly
#: of the ones with little noise.
SCATTER_X = ("royal_blue", "B")
#: The y axes, one panel each.
SCATTER_Y = (("violet", "B"), ("cyan", "B"), ("green", "Gb"),
             ("photo_red", "R"))


def show_scatter(res, zone_name="interior", savefig=True):
    """
    Step 3c-2: every pixel of every pad on two-channel graphs, x =
    SCATTER_X, y = each of SCATTER_Y, with the yellow and brown reference
    lines drawn from (0, 0).  C1049's pixels are colored by their distance
    from the dot's center: a pixel's A in SCATTER_X (darker = nearer).

    Args:
        res: yellow_brown() result (channels, y, b, pads).
        zone_name: white_study zone whose pixels are drawn ('interior' =
            8 or more layer px from every edge).
    Saved as fig/color_3c2_scatter.png with a .txt beside it.
    """
    import matplotlib.pyplot as plt
    chans = [tuple(c.split(".")) for c in res["channels"]]
    ix = chans.index(SCATTER_X)
    y, b = np.array(res["y"]), np.array(res["b"])
    fig, axs = plt.subplots(2, 2, figsize=(11, 9.5), sharex=True)
    xmax = 0
    marks = {YELLOW_REF: ("tab:olive", "o"), BROWN_REF: ("saddlebrown", "s")}
    for r in sorted(res["pads"], key=lambda r: r["conc"] or 0):
        A, zone, pad = pad_lists(r["file"], chans)
        z = zone[zone_name] & pad
        X = A[:, z]
        xmax = max(xmax, np.percentile(X[ix], 99.9))
        for k, cell in enumerate(SCATTER_Y):
            ax = axs.flat[k]
            iy = chans.index(cell)
            lab = f"{r['sample']} {r['conc']:g} ug/L ({z.sum()} px)"
            if r["sample"] in marks:
                col_, m = marks[r["sample"]]
                ax.scatter(X[ix], X[iy], s=3, c=col_, marker=m, alpha=0.35,
                           lw=0, label=lab)
            else:
                sc = ax.scatter(X[ix], X[iy], s=4, c=X[ix], cmap="viridis",
                                vmin=0.25, vmax=0.8, alpha=0.7, lw=0,
                                label=lab)
        a1.close_all()
    t = np.linspace(0, 3, 50)
    for k, cell in enumerate(SCATTER_Y):
        ax = axs.flat[k]
        iy = chans.index(cell)
        ax.plot(t * y[ix], t * y[iy], color="goldenrod", lw=1.5,
                label=f"yellow line ({YELLOW_REF} mean x amount)")
        ax.plot(t * b[ix], t * b[iy], color="saddlebrown", lw=1.5,
                label=f"brown line ({BROWN_REF} mean x amount)")
        ax.plot([0, 1], [0, 1], color="gray", lw=0.8, ls=":",
                label="even darkening (45 deg)")
        ax.set_ylabel(f"{a1.cell_name(cell)} post, A  (bigger = darker)")
        ax.set_xlim(0, xmax * 1.05)
        ax.set_ylim(min(-0.02, ax.get_ylim()[0]), None)
        ax.grid(alpha=0.3)
    for ax in axs[1]:
        ax.set_xlabel(f"{a1.cell_name(SCATTER_X)} post, A  "
                      "(bigger = darker)")
    axs.flat[0].legend(fontsize=7, loc="upper left", markerscale=3)
    fig.colorbar(sc, ax=axs, fraction=0.02, pad=0.02,
                 label=f"C1049 pixels: {a1.cell_name(SCATTER_X)} A "
                       "(darker = nearer the dot's center)")
    fig.suptitle(f"Step 3c-2: every {zone_name} pad pixel, post-image A "
                 "in two channels; a mix of yellow and brown lies between "
                 "the two lines", fontsize=10)
    if savefig:
        FIG.mkdir(exist_ok=True)
        out = FIG / "color_3c2_scatter.png"
        fig.savefig(out, dpi=100)
        out.with_suffix(".txt").write_text(SCATTER_NOTE.format(
            x=a1.cell_name(SCATTER_X), y=YELLOW_REF, b=BROWN_REF,
            zone=zone_name))
        print(f"fig saved to {out}")
    return fig


SCATTER_NOTE = """\
color_3c2_scatter.png -- what the graphs show
(made by color_study.py, show_scatter, 2026-11-15)

Each dot is one pad pixel ({zone} pixels: 8 or more layer pixels from
every edge) of a post-image.  Every channel is the average of 4 repeat
photos.  Both axes are absorbance, A = -log10(post-image / pre-image lined
up): 0 = unchanged paper, bigger = darker.  0.1 A is about 21 % less
light.

x axis, every panel: {x}, the channel the stains darken most of those
with little noise.  y axis: one other channel per panel.

Lines, all from (0, 0):
  yellow line: the average color of {y}'s interior, scaled up and down.
      A pixel with only that yellow, in any amount, lies on it.
  brown line: the same for {b}'s interior.
  dotted 45-degree line: the direction of an even darkening (the same
      added A in both channels).
A pixel that is a mix of the yellow and the brown (positive amounts of
each) lies in the wedge between the yellow and brown lines, shifted at
most a little along the dotted direction.  A cloud that leaves the wedge,
by more than its own width, is not a mix of these two references.

Colors: {y} olive circles, {b} brown squares.  C1049's pixels are colored
by their own x value, so the dot's center (darkest) is yellow-green and
the rest of the pad is purple.
"""


# ── 3d: how many colors?  Principal components in noise units ──────────
#
# The question: how many separate color directions carry signal in the
# pixels of C1049-C1051?  Two (yellow and brown) means the two-color model
# is enough; three means a third color (e.g. C1049's dot).
#
# Method, in words:
#   1. Each pixel has a list of values, one per channel.
#   2. Each channel is divided by its own camera noise (`frame_noise`), so
#      every value is in "noise units".  Pure noise then has a spread of 1
#      in every direction.
#   3. The even darkening (the same A added to every channel) is removed
#      from every pixel's list, because chain step 8 measures it
#      separately (gamma).
#   4. The principal components are the directions, at right angles to
#      each other, that hold the most spread, then the most of what is
#      left, and so on.  Each one's spread is the mean squared length of
#      the pixels along it, in noise units squared.  About 1 = noise only.
#
# Two versions:
#   A  "through zero": the channels with their own pre-image white, A =
#      -log10(post / pre-image lined up).  Spread is measured from A = 0
#      (no dye), as tex/chain_unified.tex step 8 asks.
#   B  "from the average": every usable channel, from the post-image
#      alone, -log10(R_post).  A channel without a pre-image white differs
#      from its true A by a constant (its unknown white).  Measuring from
#      the average over all pixels removes any constant, so the unknown
#      white drops out -- if the dry pad reads the same on every strip
#      (`white_agreement` checks that on the channels that have a white).

#: Every LED in the post-images, in order of wavelength.
ALL_LEDS = ("violet", "royal_blue", "blue", "cyan", "green", "amber",
            "red_orange", "red", "photo_red", "white")
#: The camera layers tried for every LED; a layer the Pi did not store, or
#: that clips, on any of the pads is left out (`usable_post_channels`).
LAYERS = ("B", "Gb", "Gr", "R")
#: Channels with a pre-image white on every new strip (version A).
WHITE_CHANNELS = (("violet", "B"), ("royal_blue", "B"), ("cyan", "B"),
                  ("green", "B"), ("green", "Gb"), ("green", "Gr"),
                  ("photo_red", "Gb"), ("photo_red", "Gr"),
                  ("photo_red", "R"))
#: C1049's dot center: interior pixels darker than this in royal_blue.B,
#: A.  (74 pixels; the rest of the pad is 0.25-0.40 A.)
DOT_SAMPLE, DOT_MIN_A = "C1049", 0.65


def frame_noise(f, cell, sec, fr=None):
    """
    Camera noise of one channel's frame average, per pixel, in A.

    From the repeat frames (`shading_review.frame`'s 'frames'): at each
    inner-pad pixel, the spread (standard deviation) of log10(frame /
    the pixel's mean over the frames); squared, averaged over the pixels,
    square-rooted, then divided by sqrt(number of frames).  NaN if the
    channel has only one frame.  `fr`: that channel's `sr.frame` result,
    if already read (saves reading it again).
    """
    fr = sr.frame(f, cell, sec) if fr is None else fr
    c = a1.open_sample(f, sec)
    if len(fr["frames"]) < 2:
        return float("nan")
    st = np.array([c.layer(cell[0], lab, cell[1])[0][fr["inner"]]
                   for lab in fr["frames"]])        # (frames, pixels)
    L = np.log10(st / st.mean(0))
    return float(np.sqrt(np.nanmean(L.var(0, ddof=1)) / len(st)))


def usable_post_channels(files, leds=ALL_LEDS, layers=LAYERS):
    """
    Channels `rung_verdict` accepts in the post-image of every file, and
    that have repeat frames there (so their camera noise can be measured).
    On C1049-C1051 the white LED has one frame, so it is left out; its Gb
    and Gr layers also clip on C1051.
    """
    out = []
    for led in leds:
        for lay in layers:
            cell = (led, lay)
            if all(_usable(f, cell, "") and len(sr.frame(f, cell, "")["frames"])
                   > 1 for f in files):
                out.append(cell)
    return out


def pca_data(files, chans, version):
    """
    Every interior pad pixel's list, in A, and the camera noise per
    channel.

    Args:
        files: sample -> file.
        chans: list of (led, layer).
        version: 'A' (A = -log10(post / pre-image lined up)) or 'B'
            (-log10(R_post), no white).

    Returns:
        dict: X array (pixels, channels), A; sigma array (channels,), the
        camera noise of one pixel's value, A (version A: post and
        pre-image noise combined, sqrt(post^2 + pre^2), the median over
        the files); sample array (pixels,) of str; dot array (pixels,)
        bool, C1049's dot center; where list of (sample, rows, cols) for
        drawing maps.
    """
    X, smp, dot, where, sig = [], [], [], [], []
    for s, f in files.items():
        Aw, zone, pad = pad_lists(f, WHITE_CHANNELS)     # for the dot mask
        z = zone["interior"] & pad
        if version == "A":
            A = np.stack([Aw[WHITE_CHANNELS.index(c)] for c in chans])
        else:
            A = np.stack([-np.log10(np.array(sr.frame(f, c, "")["R"], float))
                          for c in chans])
        z &= np.isfinite(A).all(0)
        X.append(A[:, z].T)
        smp += [s] * int(z.sum())
        rb = Aw[WHITE_CHANNELS.index(("royal_blue", "B"))][z]
        dot.append((rb > DOT_MIN_A) if s == DOT_SAMPLE else np.zeros(z.sum(), bool))
        rr, cc = np.nonzero(z)
        where.append((s, rr, cc))
        n = [frame_noise(f, c, "") ** 2 + (frame_noise(f, c, a1.PRE) ** 2
             if version == "A" else 0.0) for c in chans]
        sig.append(np.sqrt(n))
        a1.close_all()
    return dict(X=np.vstack(X), sigma=np.nanmedian(sig, 0),
                sample=np.array(smp), dot=np.concatenate(dot), where=where)


def noise_pca(X, sigma, through_zero, remove_even=True):
    """
    Principal components in noise units, with the even darkening removed
    (or kept, for step 3f's count of colors plus brightness).

    Args:
        X: array (pixels, channels), A.
        sigma: array (channels,), camera noise of one pixel's value, A.
        through_zero: True to measure spread from A = 0 (version A), False
            from the average over all pixels (version B).
        remove_even: True (3d) to take out the even darkening first; False
            to keep it, so it shows up as one of the directions.

    Returns:
        dict:
          spread  array (channels - 1,), or (channels,) when the darkening
                  is kept: mean squared length of the pixels
                  along each direction, noise units squared (1 = noise);
          dirs    array (directions, channels): each direction, in noise
                  units (unit length);
          dirs_A  the same directions turned back into A per channel
                  (dirs * sigma), each scaled to largest entry 1, for
                  reading which channels a direction uses;
          Z       array (pixels, channels): the pixels in noise units,
                  darkening removed (and the average, if not through zero);
          u       array (channels,): the even-darkening direction in noise
                  units (1/sigma, unit length).
    """
    Z = X / sigma                                   # (pixels, channels)
    u = (1 / sigma) / np.linalg.norm(1 / sigma)     # darkening direction
    if remove_even:
        Z = Z - np.outer(Z @ u, u)                  # remove darkening
    if not through_zero:
        Z = Z - Z.mean(0)                           # remove the average
    # SVD: Z = U s Vt; rows of Vt are the directions, s^2/pixels the spread
    _, s, Vt = np.linalg.svd(Z, full_matrices=False)
    k = len(sigma) - 1 if remove_even else len(sigma)
    dA = Vt[:k] * sigma
    dA = dA / np.abs(dA).max(1, keepdims=True)
    return dict(spread=s[:k] ** 2 / len(Z), dirs=Vt[:k], dirs_A=dA, Z=Z,
                u=u)


def leftover_after(Z, dirs, m, removed=1):
    """Per pixel, the length left after the first m directions, noise
    units, divided by sqrt(channels left) so noise alone gives about 1.
    `removed`: directions taken out before the analysis (1 = the even
    darkening, as in 3d; 0 when it was kept)."""
    P = Z - (Z @ dirs[:m].T) @ dirs[:m]
    return np.sqrt((P ** 2).sum(1) / (Z.shape[1] - removed - m))


def white_agreement(files, chans=WHITE_CHANNELS):
    """
    Version B's assumption: does the dry pad read the same on every strip?
    Per channel, the pre-image interior mean of R (gray-chip ratio) on
    each strip, and the largest difference between strips in A.
    """
    rows = []
    for c in chans:
        m = {}
        for s, f in files.items():
            fr = sr.frame(f, c, a1.PRE)
            m[s] = float(np.nanmean(fr["R"][fr["inner"]]))
        v = np.array(list(m.values()))
        rows.append(dict(channel=a1.cell_name(c), R=m,
                         range_A=float(np.log10(v.max() / v.min()))))
    a1.close_all()
    return rows


def color_count(files=None):
    """
    Step 3d: both versions of the principal components.

    Returns:
        dict with, for 'A' and 'B': channels, sigma (A), spread, dirs_A,
        the leftover per pixel after 2 and after 3 directions (median over
        each sample, and over C1049's dot center), and whether each
        reference list (C1051 mean, C1050 mean, C1049 dot mean) lies in
        the plane of the first two directions; plus white_agreement.
    """
    files = files or NEW_FILES
    out = {"white_agreement": white_agreement(files)}
    for version, chans in (("A", list(WHITE_CHANNELS)),
                           ("B", usable_post_channels(list(files.values())))):
        d = pca_data(files, chans, version)
        p = noise_pca(d["X"], d["sigma"], through_zero=(version == "A"))
        left = {m: leftover_after(p["Z"], p["dirs"], m) for m in (1, 2, 3, 4)}
        groups = {s: d["sample"] == s for s in files}
        groups["C1049 dot center"] = d["dot"]
        groups["C1049 outside the dot"] = (d["sample"] == "C1049") & ~d["dot"]
        # reference lists: mean of each group in noise units; how far off
        # the plane of the first two directions, against the mean's noise
        refs = {}
        for g, sel in groups.items():
            zm = p["Z"][sel].mean(0)
            off = zm - (zm @ p["dirs"][:2].T) @ p["dirs"][:2]
            refs[g] = dict(n=int(sel.sum()),
                           off_plane=float(np.linalg.norm(off)),
                           off_plane_in_mean_noise=float(
                               np.linalg.norm(off) * np.sqrt(sel.sum())))
        out[version] = dict(
            channels=[a1.cell_name(c) for c in chans],
            sigma=d["sigma"].tolist(), spread=p["spread"].tolist(),
            dirs_A=p["dirs_A"].tolist(),
            leftover={g: {m: float(np.median(left[m][sel]))
                          for m in left} for g, sel in groups.items()},
            refs=refs)
        out[version]["_maps"] = (d["where"], d["sample"], left)
    return out


def summarize_color_count(res):
    """Print the 3d tables."""
    print("Step 3d. Dry pad on each strip (pre-image interior mean R):")
    for r in res["white_agreement"]:
        print(f"  {r['channel']:14s}" + "".join(
            f"{s} {v:.4f}  " for s, v in r["R"].items())
            + f"  largest difference {r['range_A']:.4f} A")
    for v in ("A", "B"):
        r = res[v]
        print(f"\nVersion {v}: {len(r['channels'])} channels "
              f"({'through zero' if v == 'A' else 'from the average'}).")
        print("  camera noise per pixel, A: " + ", ".join(
            f"{c} {s:.4f}" for c, s in zip(r["channels"], r["sigma"])))
        print("  spread along each direction, noise units squared "
              "(about 1 = noise only):")
        print("   " + "  ".join(f"{i+1}: {s:.1f}" for i, s in
                                enumerate(r["spread"])))
        print("  leftover per pixel after keeping m directions, noise units "
              "(about 1 = noise only), medians:")
        print(f"   {'group':24s}{'px':>6s}" + "".join(
            f"{'m=' + str(m):>8s}" for m in (1, 2, 3, 4)))
        for g, lm in r["leftover"].items():
            print(f"   {g:24s}{r['refs'][g]['n']:6d}" + "".join(
                f"{lm[m]:8.2f}" for m in (1, 2, 3, 4)))
        print("  group means off the plane of directions 1-2: noise units "
              "of one pixel / of the group's mean:")
        for g, x in r["refs"].items():
            print(f"   {g:24s}{x['off_plane']:8.2f} / "
                  f"{x['off_plane_in_mean_noise']:8.1f}")


def show_color_count(res, savefig=True):
    """
    Step 3d figures.
      fig/color_3d_spread.png: spread along each direction, both versions,
          log scale, with the noise level.
      fig/color_3d_directions_B.png: the first four directions of version
          B as bars over the channels (A per channel, largest = 1).
      fig/color_3d_leftover.png: leftover maps after 2 and after 3
          directions, both versions, per pad.
    Each with a .txt beside it.
    """
    import matplotlib.pyplot as plt
    FIG.mkdir(exist_ok=True)
    saved = []
    # 1. spread
    fig, axs = plt.subplots(2, 1, figsize=(8, 7), sharex=True)
    for ax, v in zip(axs, ("A", "B")):
        sp = res[v]["spread"]
        ax.semilogy(np.arange(1, len(sp) + 1), sp, "o-")
        ax.axhline(1, color="gray", ls=":", label="noise only (1)")
        ax.set_ylabel("spread, noise units squared")
        ax.set_title(f"Version {v}: {len(res[v]['channels'])} channels, "
                     + ("through zero, own pre-image white" if v == "A" else
                        "from the average, post-image only"), fontsize=9)
        ax.grid(alpha=0.3, which="both")
        ax.legend(fontsize=8)
    axs[1].set_xlabel("direction number (largest spread first)")
    fig.suptitle("Step 3d: C1049-C1051 interior pixels, spread along each "
                 "color direction (even darkening removed)", fontsize=10)
    saved.append(("color_3d_spread", fig))
    # 2. directions of version B
    r = res["B"]
    fig, axs = plt.subplots(4, 1, figsize=(11, 9), sharex=True)
    x = np.arange(len(r["channels"]))
    for i, ax in enumerate(axs):
        ax.bar(x, r["dirs_A"][i], color="tab:blue")
        ax.axhline(0, color="k", lw=0.6)
        ax.set_ylabel(f"direction {i+1}\n(spread "
                      f"{r['spread'][i]:.0f})", fontsize=9)
        ax.grid(alpha=0.3, axis="y")
    axs[-1].set_xticks(x)
    axs[-1].set_xticklabels(r["channels"], rotation=70, fontsize=8)
    fig.suptitle("Step 3d version B: the first four color directions, as A "
                 "per channel (largest entry = 1); the sign of a direction "
                 "is arbitrary", fontsize=10)
    fig.tight_layout()
    saved.append(("color_3d_directions_B", fig))
    # 3. leftover maps
    files = list(NEW_FILES)
    fig, axs = plt.subplots(4, len(files), figsize=(2.4 * len(files) + 1.5,
                                                     10), squeeze=False)
    for i, (v, m) in enumerate((("A", 2), ("A", 3), ("B", 2), ("B", 3))):
        where, smp, left = res[v]["_maps"]
        for j, (s, rr, cc) in enumerate(where):
            img = np.full(a1.pad_of(NEW_FILES[s], "").mask(0).shape, np.nan)
            img[rr, cc] = left[m][smp == s]
            ax = axs[i, j]
            im = ax.imshow(img, cmap="magma", vmin=0, vmax=4)
            p = a1.pad_of(NEW_FILES[s], "")
            ax.set_xlim(p.aL - 2, p.aR + 2); ax.set_ylim(p.bot + 2, p.top - 2)
            ax.set_xticks([]); ax.set_yticks([])
            if i == 0:
                ax.set_title(f"{s} post", fontsize=9)
            if j == 0:
                ax.set_ylabel(f"version {v}\nafter {m} directions",
                              fontsize=9)
    fig.colorbar(im, ax=axs, fraction=0.03,
                 label="leftover per pixel, noise units (1 = noise only)")
    fig.suptitle("Step 3d: what is left after keeping 2 or 3 color "
                 "directions", fontsize=10)
    saved.append(("color_3d_leftover", fig))
    a1.close_all()
    if savefig:
        for name, f in saved:
            out = FIG / f"{name}.png"
            f.savefig(out, dpi=100)
            out.with_suffix(".txt").write_text(PCA_NOTE)
            print(f"fig saved to {out}")


PCA_NOTE = """\
color_3d_*.png -- step 3d, how many color directions carry signal
(made by color_study.py, show_color_count, 2026-11-15)

Pixels: every interior pad pixel (8 or more layer pixels from every edge)
of the post-images of C1049 (20 ug/L, dark dot), C1050 (600 ug/L) and
C1051 (12 ug/L).  Each channel is the average of 4 repeat photos.

Noise units: each channel's value is divided by its own camera noise per
pixel (from the spread between the 4 repeat photos).  In these units,
pure camera noise has a spread of about 1 in every direction.

Even darkening removed: the part of each pixel's list that is the same
added A in every channel is taken out first (chain step 8 measures it
separately).

Version A (9 channels with a pre-image white): A = -log10(post /
pre-image lined up), 0 = no dye; spread is measured from 0.
Version B (every channel the Pi stored, unclipped, with repeat photos,
21; the white LED had one photo): the
post-image alone, -log10(post / gray chips); spread is measured from the
average over all pixels, which removes each channel's unknown white.

color_3d_spread.png: y axis, the spread along each direction (mean
squared distance of the pixels along it), noise units squared, log scale.
x axis, the directions, largest first.  A direction near the dotted line
at 1 holds only noise; well above it, real color differences.

color_3d_directions_B.png: each panel one direction, as the change in A
per channel that moving along it makes (largest = 1).  The sign is
arbitrary: a direction and its mirror image are the same direction.

color_3d_leftover.png: per pixel, what is left after keeping the first 2
(or 3) directions, noise units, scaled so that noise alone gives about 1.
Bright = the kept directions do not describe that pixel.
"""

ABOUT_3D = {
    "what": "Step 3d: principal components of C1049-C1051 interior "
            "pixels in noise units, even darkening removed. "
            "color_study.color_count().",
    "A / B": "A: 9 channels with a pre-image white, A = -log10(post/pre "
             "lined up), through zero.  B: every usable post-image "
             "channel, -log10(R_post), from the average.",
    "sigma": "camera noise of one pixel's value, A (from 4 repeat frames)",
    "spread": "mean squared length of the pixels along each direction, "
              "noise units squared; about 1 = noise only",
    "dirs_A": "each direction as A per channel, largest entry 1; sign "
              "arbitrary",
    "leftover": "median per group of the per-pixel leftover after m "
                "directions, noise units, about 1 = noise only",
    "refs": "group means' distance off the plane of directions 1-2: per "
            "pixel noise units, and in units of the mean's own noise",
    "white_agreement": "pre-image interior mean R per strip and the "
                       "largest difference between strips, A",
}


def _json_ready(res):
    """color_count result without the map arrays."""
    return {k: ({kk: vv for kk, vv in v.items() if kk != "_maps"}
                if isinstance(v, dict) else v) for k, v in res.items()}


# ── 3e: three reference colors: yellow, brown and the dot's dark yellow ─
#
# Step 3d found a third color direction, at C1049's dot.  Bill's idea
# (2026-11-15): an arsenic atom holding two mercury bromide groups may give
# its own color, a darker yellow (tex/chain_unified.tex step 9, H2).  If
# each molecule absorbs its own form's color, the absorbances of the many
# molecules at a pixel still add, so the model becomes
#     A = gamma*1 + c_Y*y + c_B*b + c_D*d + leftover,
# with d the dot center's average list, S = [1 y b d], M = (S^T S)^-1 S^T.

def three_colors(files=None, channels=WHITE_CHANNELS):
    """
    Step 3e: amounts of yellow, brown and the dot's color, and the
    leftover with two and with three reference colors.

    References (means over interior pixels, A): y = C1051, b = C1050,
    d = C1049's dot center (royal_blue.B A > DOT_MIN_A).  c_D = 1 means as
    much of the dot's color as its center's average.

    Returns:
        dict: channels, y, b, d, M3 (rows gamma, c_Y, c_B, c_D), row
        lengths of M2 and M3 (noise multipliers), pads (per sample:
        interior medians of every amount and of the leftover, A, with two
        and three references; for C1049 also the dot center and outside).
    """
    files = files or NEW_FILES
    chans = list(channels)
    data = {s: pad_lists(f, chans) for s, f in files.items()}
    a1.close_all()

    def mean_over(s, extra=None):
        A, zone, pad = data[s]
        z = zone["interior"] & pad
        if extra is not None:
            z &= extra(A)
        return A[:, z].mean(1)
    ib = chans.index(("royal_blue", "B"))
    is_dot = lambda A: A[ib] > DOT_MIN_A
    y, b = mean_over(YELLOW_REF), mean_over(BROWN_REF)
    d = mean_over(DOT_SAMPLE, is_dot)
    S2, M2 = unmix_matrix(y, b)
    S3, M3 = unmix_matrix(y, b, d)
    pads = []
    for s, (A, zone, pad) in data.items():
        z = zone["interior"] & pad
        groups = {s: z}
        if s == DOT_SAMPLE:
            groups[f"{s} dot center"] = z & is_dot(A)
            groups[f"{s} outside the dot"] = z & ~is_dot(A)
        for g, sel in groups.items():
            X = A[:, sel]
            row = dict(group=g, n=int(sel.sum()), conc=cs.concentration(s))
            for tag, S_, M_ in (("2", S2, M2), ("3", S3, M3)):
                c = M_ @ X
                left = X - S_ @ c
                row[f"leftover_{tag}"] = float(np.median(
                    np.sqrt((left ** 2).mean(0))))
                for name, v in zip(("gamma", "c_Y", "c_B", "c_D"), c):
                    row[f"{name}_{tag}"] = float(np.median(v))
            pads.append(row)
    return dict(channels=[a1.cell_name(c) for c in chans], y=y.tolist(),
                b=b.tolist(), d=d.tolist(), M3=M3.tolist(),
                row_len_2=np.linalg.norm(M2, axis=1).tolist(),
                row_len_3=np.linalg.norm(M3, axis=1).tolist(), pads=pads)


def summarize_three_colors(res):
    """Print the 3e reference lists, noise multipliers and amounts."""
    print("Step 3e: reference lists, A (bigger = darker)")
    print(f"  {'':12s}" + "".join(f"{c:>13s}" for c in res["channels"]))
    for n in ("y", "b", "d"):
        lab = {"y": "yellow y", "b": "brown b", "d": "dot d"}[n]
        print(f"  {lab:12s}" + "".join(f"{x:>13.4f}" for x in res[n]))
    print("  row lengths of M (noise in each amount per unit of channel "
          "noise): two colors gamma/c_Y/c_B "
          + "/".join(f"{x:.1f}" for x in res["row_len_2"])
          + "; three colors gamma/c_Y/c_B/c_D "
          + "/".join(f"{x:.1f}" for x in res["row_len_3"]))
    print(f"\n  {'group':22s}{'px':>5s}   two colors: {'c_Y':>6s}{'c_B':>6s}"
          f"{'left A':>8s}   three colors: {'gamma':>7s}{'c_Y':>6s}{'c_B':>6s}"
          f"{'c_D':>6s}{'left A':>8s}   (interior medians)")
    for r in res["pads"]:
        print(f"  {r['group']:22s}{r['n']:5d}   {'':12s}{r['c_Y_2']:6.2f}"
              f"{r['c_B_2']:6.2f}{r['leftover_2']:8.4f}   {'':14s}"
              f"{r['gamma_3']:+7.3f}{r['c_Y_3']:6.2f}{r['c_B_3']:6.2f}"
              f"{r['c_D_3']:6.2f}{r['leftover_3']:8.4f}")


def show_three_colors(res, savefig=True):
    """
    Step 3e figures.
      fig/color_3e_maps.png: per pad (columns): color picture, c_Y, c_B,
          c_D, then the leftover with two references and with three, on
          one scale (before and after).
      fig/color_3e_dot_profile.png: C1049, every amount and the leftover
          against distance from the dot's center (ring averages), stacked
          panels sharing the x axis.
    Each with a .txt beside it.
    """
    import matplotlib.pyplot as plt
    chans = [tuple(c.split(".")) for c in res["channels"]]
    y, b, d = (np.array(res[k]) for k in ("y", "b", "d"))
    S2, M2 = unmix_matrix(y, b)
    S3, M3 = unmix_matrix(y, b, d)
    files = list(NEW_FILES)
    fig, axs = plt.subplots(6, len(files), figsize=(2.4 * len(files) + 2,
                                                     14), squeeze=False)
    specs = (("yellow c_Y", -0.25, 1.5, "YlOrBr"),
             ("brown c_B", -0.25, 1.5, "copper_r"),
             ("dot color c_D", -0.25, 1.5, "Oranges"),
             ("leftover, 2 refs, A", 0, 0.03, "Greys"),
             ("leftover, 3 refs, A", 0, 0.03, "Greys"))
    prof = None
    for j, s in enumerate(files):
        A, zone, pad = pad_lists(NEW_FILES[s], chans)
        maps = np.full((5,) + A.shape[1:], np.nan)
        X = A[:, pad]
        c3 = M3 @ X
        maps[0][pad], maps[1][pad], maps[2][pad] = c3[1], c3[2], c3[3]
        for k, (S_, M_) in ((3, (S2, M2)), (4, (S3, M3))):
            left = X - S_ @ (M_ @ X)
            maps[k][pad] = np.sqrt((left ** 2).mean(0))
        p = a1.pad_of(NEW_FILES[s], "")
        panels = [(true_color(NEW_FILES[s]), None)] + list(zip(maps, specs))
        for i, (m, sp) in enumerate(panels):
            ax = axs[i, j]
            if sp is None:
                ax.imshow(m)
            else:
                im = ax.imshow(m, cmap=sp[3], vmin=sp[1], vmax=sp[2])
                if j == len(files) - 1:
                    fig.colorbar(im, ax=axs[i, :], fraction=0.03, pad=0.02,
                                 label=sp[0])
            ax.set_xlim(p.aL - 3, p.aR + 3); ax.set_ylim(p.bot + 3, p.top - 3)
            ax.set_xticks([]); ax.set_yticks([])
            if i == 0:
                ax.set_title(f"{s}, {cs.concentration(s):g} ug/L, post",
                             fontsize=9)
        if s == DOT_SAMPLE:
            prof = (A, zone, pad, maps, c3)
        a1.close_all()
    for i, lab in enumerate(("white LED\nphoto", "yellow", "brown",
                             "dot color", "leftover\n2 references",
                             "leftover\n3 references")):
        axs[i, 0].set_ylabel(lab, fontsize=9)
    fig.suptitle("Step 3e: three reference colors: yellow (1 = C1051), "
                 "brown (1 = C1050), dot color (1 = C1049 dot center)",
                 fontsize=10)
    out = [("color_3e_maps", fig)]
    # profile from the dot's center
    A, zone, pad, maps, c3 = prof
    ib = chans.index(("royal_blue", "B"))
    z = zone["interior"] & pad
    core = z & (A[ib] > DOT_MIN_A)
    rr, cc = np.nonzero(core)
    r0, c0 = rr.mean(), cc.mean()
    R, C = np.indices(A.shape[1:])
    dist = np.hypot(R - r0, C - c0)
    sel = pad & ~zone["bands 0-1"] & ~zone["corner"]
    edges = np.arange(0, 26, 1.0)
    mid = 0.5 * (edges[1:] + edges[:-1])

    def ring(m):
        return [np.nanmean(m[sel & (dist >= a) & (dist < b2)])
                if (sel & (dist >= a) & (dist < b2)).sum() >= 5 else np.nan
                for a, b2 in zip(edges[:-1], edges[1:])]
    fig2, ax2 = plt.subplots(3, 1, figsize=(8, 9), sharex=True)
    for m, lab, colr in ((maps[0], "yellow c_Y", "goldenrod"),
                         (maps[1], "brown c_B", "saddlebrown"),
                         (maps[2], "dot color c_D", "darkorange")):
        ax2[0].plot(mid, ring(m), "o-", color=colr, label=lab, ms=3)
    ax2[0].set_ylabel("amount (1 = reference)")
    ax2[0].legend(fontsize=8)
    ax2[1].plot(mid, ring(A[ib]), "o-", color="tab:purple", ms=3,
                label="royal_blue.B")
    ax2[1].plot(mid, ring(A[chans.index(("green", "Gb"))]), "o-",
                color="tab:green", ms=3, label="green.Gb")
    ax2[1].plot(mid, ring(A[chans.index(("photo_red", "R"))]), "o-",
                color="tab:red", ms=3, label="photo_red.R")
    ax2[1].set_ylabel("A, post (bigger = darker)")
    ax2[1].legend(fontsize=8)
    ax2[2].plot(mid, ring(maps[3]), "o-", color="gray", ms=3,
                label="2 references")
    ax2[2].plot(mid, ring(maps[4]), "o-", color="k", ms=3,
                label="3 references")
    ax2[2].set_ylabel("leftover, A (rms over channels)")
    ax2[2].legend(fontsize=8)
    ax2[2].set_xlabel("distance from the dot's center, layer px "
                      "(ring averages, 1 px wide; edge bands 0-1 left out)")
    for a in ax2:
        a.grid(alpha=0.3)
    fig2.suptitle("Step 3e: C1049 post, amounts against distance from the "
                  "dot's center", fontsize=10)
    out.append(("color_3e_dot_profile", fig2))
    if savefig:
        FIG.mkdir(exist_ok=True)
        for name, f in out:
            pth = FIG / f"{name}.png"
            f.savefig(pth, dpi=100)
            pth.with_suffix(".txt").write_text(THREE_NOTE.format(
                ch=", ".join(res["channels"])))
            print(f"fig saved to {pth}")


THREE_NOTE = """\
color_3e_*.png -- step 3e, three reference colors
(made by color_study.py, show_three_colors, 2026-11-15)

Each pixel's absorbances in these channels: {ch}.
A = -log10(post-image / pre-image lined up), bigger = darker; every
channel is the average of 4 repeat photos.  One matrix multiplication
splits each pixel's list into an even darkening of every channel (not
shown), and amounts of three reference colors:
  yellow c_Y: 1 = the average of C1051's interior (12 ug/L);
  brown c_B: 1 = the average of C1050's interior (600 ug/L);
  dot color c_D: 1 = the average of C1049's dot center (20 ug/L; interior
      pixels darker than 0.65 A in royal_blue.B).
0 = none of that color.  Below 0 means the pixel's color lies outside
what positive amounts of the three can make.

color_3e_maps.png: columns = strips; rows = a plain color picture (white
LED, for the eye only), the three amounts, then the leftover (what the
darkening and the reference colors cannot describe, root mean square
over the channels, A) with two references (yellow, brown) and with three,
on one scale.  Camera noise alone gives about 0.004 A here.

color_3e_dot_profile.png: C1049 only.  x axis, distance from the dot's
center (the average position of its darkest pixels), in layer pixels
(one layer pixel = 2 sensor pixels).  Each point is the average over a
ring 1 px wide.  Top: the three amounts.  Middle: A in three channels.
Bottom: the leftover with two and with three references.
"""

ABOUT_3E = {
    "what": "Step 3e: three reference colors (yellow C1051, brown C1050, "
            "dot center C1049), color_study.three_colors().",
    "A": "absorbance, -log10(R_post / R_pre lined up), bigger = darker",
    "y, b, d": "reference lists: mean A over C1051's interior, C1050's "
               "interior, and C1049's interior pixels with royal_blue.B "
               "A > 0.65",
    "M3": "rows gamma, c_Y, c_B, c_D; M = (S^T S)^-1 S^T, S = [1 y b d]",
    "row_len_2, row_len_3": "length of each row of M with two / three "
                            "references: noise in that amount per unit "
                            "of channel noise",
    "pads": "per group, interior medians: gamma (A), amounts (1 = "
            "reference), leftover rms over channels (A); suffix _2 = two "
            "references, _3 = three",
}


# ── step 3f: how many colors on the strips of 2026-11-16 ───────────────
#
# THE QUESTION: how many independent directions of color change stand above
# camera noise on C1052-C1055?  Bill's hypothesis (2026-11-15/16): yellow
# (a bonding site holding 1 As atom), brown, and a third, darker,
# orange-like color (2 atoms), plus overall brightness -- so 4 directions
# with the even darkening kept, 3 with it removed.  It decides whether the
# unmixing matrix needs 2 or 3 reference colors, and which channels the
# instrument has to capture.  It ends when what is left after keeping k
# directions is about 1 noise unit everywhere, C1054's orange dots included.
#
# WHY IT WORKS: a pixel's A in one channel is about the sum over the dyes of
# (amount of that dye) x (that dye's A in that channel), plus an even
# darkening (the same A in every channel).  So every pixel's list of A
# values lies in the space spanned by a few fixed lists, one per dye plus
# the list of all ones.  The principal components find, one at a time, the
# direction the pixels spread along most.  Measured in noise units, pure
# camera noise spreads about 1 along every direction, so the number of
# directions well above 1 is the number of fixed lists the data needs.

#: The strips of 2026-11-16 (holder H; every LED but white in the
#: pre-image; all four camera layers saved; 4 repeat photos per LED).
#: sample -> file.  C1054's capture was written as C1054-a.h5 and renamed
#: C1054.h5 on 2026-11-16; the abandoned first try that had the name is now
#: captures/abandoned/C1054_20261116_1225.h5.
FILES_3F = {"C1052": "C1052", "C1053": "C1053", "C1054": "C1054",
            "C1055": "C1055"}
#: Arsenic in each sample, ug/L (Bill, 2026-11-16; also in the local
#: samples.manual_read).
AMOUNT_3F = {"C1052": 12.8, "C1053": 20, "C1054": 40, "C1055": 600}
#: LEDs with a pre-image (the white LED has none), shortest wavelength first.
PRE_LEDS = tuple(led for led in ALL_LEDS if led != "white")
#: Besides the median, the leftover per strip is also reported at this
#: percentile of its pixels, so a local dot pattern is not hidden.
LEFT_PCTL = 95
#: Numbers of kept directions for which the leftover is reported.
KEEP_M = (1, 2, 3, 4, 5, 6)
#: Numbers of directions drawn as bars and as maps.
SHOW_DIRS = 5
SHOW_SCORES = 4


def white_channels_3f(files, leds=PRE_LEDS, layers=LAYERS, clip_ok=0.0,
                      one_photo=False):
    """
    Channels with a usable flat-field model (`analysis_1.models`) and
    usable (`analysis_1.rung_verdict`) in both the pre-image and the
    post-image of every file, with repeat photos in both (so their camera
    noise can be measured).

    Args:
        files: list of file names.
        leds, layers: what to try.  Layer "G" = the mean of Gb and Gr
            (`frame_g`); it needs both.
        clip_ok: share of the pad allowed at the clipping ceiling when no
            exposure is free of it (`analysis_1.rung_verdict`); 0 = strict.
        one_photo: True accepts a channel read from a single photo (no
            repeats; its own camera noise is then not measured).

    Returns:
        (keep, dropped): keep, list of (led, layer), LED order of `leds`
        then layer order; dropped, dict channel name -> list of str, the
        reasons it was left out.
    """
    keep, dropped = [], {}
    for led in leds:
        for lay in layers:
            cell, why = (led, lay), []
            parts = [(led, x) for x in (("Gb", "Gr") if lay == "G" else (lay,))]
            ms = [a1.models().get(c) for c in parts]
            if any(m is None or not m.usable for m in ms):
                # no flat-field fit: the weak layers, where the LED barely
                # reaches the layer (calibration p90 15-86 DN); the
                # gray-chip divisor cannot be built without the fit
                dropped[a1.cell_name(cell)] = ["no usable flat-field model"]
                continue
            for f in files:
                for sec in ("", a1.PRE):
                    tag = f"{f} {'pre' if sec else 'post'}"
                    for part in parts:
                        try:
                            rung, reason = a1.rung_verdict(f, part, sec,
                                                           clip_ok=clip_ok)
                        except Exception as e:      # e.g. layer not stored
                            rung, reason = None, f"{type(e).__name__}: {e}"
                        if rung is None:
                            why.append(f"{tag}: {reason}")
                        elif not one_photo and len(a1.repeat_labels(
                                f, part, rung, sec, clip_ok=clip_ok)) < 2:
                            why.append(f"{tag}: one photo")
            if why:
                dropped[a1.cell_name(cell)] = why
            else:
                keep.append(cell)
    a1.close_all()
    return keep, dropped


def frame_g(f, cell, sec, clip_ok=0.0):
    """
    `shading_review.frame` for one channel; layer "G" is the mean of the Gb
    and Gr layers' R, per pixel, before any log (Bill, 2026-11-22: average
    the two greens from now on).  A of the mean differs from the mean of
    the two A's by about d^2 / 8 for a Gb-Gr difference d: 0.03 mA at
    d = 1.5 %, the largest seen (red LEDs).

    Returns:
        dict: R (array), frames (list: the photos averaged; for G the
        shorter of the two layers' lists), rung (for G "Gb rung/Gr rung"),
        inner (bool array).
    """
    led, lay = cell
    if lay != "G":
        return sr.frame(f, cell, sec, clip_ok=clip_ok)
    a, b = (sr.frame(f, (led, x), sec, clip_ok=clip_ok) for x in ("Gb", "Gr"))
    return dict(R=(a["R"] + b["R"]) / 2,
                frames=min(a["frames"], b["frames"], key=len),
                rung=f"{a['rung']}/{b['rung']}", inner=a["inner"])


def pca_data_3f(files, chans, clip_ok=0.0):
    """
    Every interior pad pixel's list of A, and each channel's camera noise.

    For each strip and channel the post-image and its own pre-image are
    read once (`sr.frame`, the 4 repeat photos averaged on the signal);
    A = -log10(R_post / R_pre lined up onto the post-image), exactly as
    `pair_A`; and the noise of both averages is measured from the same
    reads (`frame_noise`).

    Args:
        files: dict sample -> file.
        chans: list of (led, layer); layer "G" = mean of Gb and Gr
            (`frame_g`), whose camera noise is not measured (NaN).
        clip_ok: as `white_channels_3f`.

    Returns:
        dict:
          X       array (pixels, channels), A, bigger = darker;
          sigma   array (channels,), camera noise of one pixel's A: post
                  and pre-image noise combined, sqrt(post^2 + pre^2), the
                  median over the strips, A;
          sigma_by_strip  array (strips, channels), the same per strip, A;
          sample  array (pixels,) of str;
          where   list of (sample, rows, cols), for drawing maps;
          photos  dict sample -> channel name -> [post rung, post photos,
                  pre rung, pre photos].
    """
    X, smp, where, sig, photos = [], [], [], [], {}
    for s, f in files.items():
        pre = cs.pre_source(f)
        A, noise, info = [], [], {}
        for cell in chans:
            fpost = frame_g(f, cell, "", clip_ok)
            fpre = frame_g(pre, cell, a1.PRE, clip_ok)
            Rpost = np.array(fpost["R"], float)
            Rpre = np.array(fpre["R"], float)
            on = ws._carry(pre, a1.PRE, f, "", Rpre, Rpost.shape)
            with np.errstate(invalid="ignore", divide="ignore"):
                A.append(-np.log10(Rpost / on))
            noise.append(float("nan") if cell[1] == "G" else
                         np.hypot(frame_noise(f, cell, "", fpost),
                                  frame_noise(pre, cell, a1.PRE, fpre)))
            info[a1.cell_name(cell)] = [fpost["rung"], len(fpost["frames"]),
                                        fpre["rung"], len(fpre["frames"])]
        A = np.stack(A)                             # (channels, rows, cols)
        zone, _, _ = ws.zones_of(f, "")
        z = zone["interior"] & np.isfinite(A).all(0)
        X.append(A[:, z].T)                         # (pixels, channels)
        smp += [s] * int(z.sum())
        rr, cc = np.nonzero(z)
        where.append((s, rr, cc))
        sig.append(noise)
        photos[s] = info
        a1.close_all()
    sig = np.array(sig)
    return dict(X=np.vstack(X), sigma=np.median(sig, 0), sigma_by_strip=sig,
                sample=np.array(smp), where=where, photos=photos)


_D3F = {}    # (files, options) key -> (kept, dropped, pca_data_3f result)


def data_3f(files=None, layers=LAYERS, clip_ok=0.0, one_photo=False):
    """
    `white_channels_3f` and `pca_data_3f` for `files`, read once per run
    and shared by steps 3f, 3f-2, 3g and 3h.

    Returns:
        (keep, dropped, d): the channels, the dropped channels with
        reasons, and `pca_data_3f`'s dict.
    """
    files = files or FILES_3F
    key = (tuple(files.items()), tuple(layers), clip_ok, one_photo)
    if key not in _D3F:
        keep, dropped = white_channels_3f(list(files.values()),
                                          layers=layers, clip_ok=clip_ok,
                                          one_photo=one_photo)
        _D3F[key] = (keep, dropped, pca_data_3f(files, keep, clip_ok))
    return _D3F[key]


def one_layer_per_led(chans, sigma):
    """
    For each LED, the one usable layer with the smallest camera noise (A),
    LED order kept.  Used to check that the four layers of one LED are not
    just repeating each other.
    """
    best = {}
    for c, s in zip(chans, sigma):
        if c[0] not in best or s < best[c[0]][1]:
            best[c[0]] = (c, s)
    return [best[led][0] for led in PRE_LEDS if led in best]


def _pca_run(d, idx, remove_even):
    """
    One principal-component run on the channels `idx` of `pca_data_3f`'s
    result, through zero (A = 0 means no dye).  Each direction's sign is
    set so that its largest entry is positive (the sign is arbitrary).

    Returns:
        dict: channels, spread, dirs_A (as in `noise_pca`), leftover
        (strip -> m -> [median, LEFT_PCTL percentile], noise units, 1 =
        noise only), and '_maps' (where, sample, leftover per pixel per m,
        scores) for the figures; scores array (pixels, SHOW_SCORES), each
        pixel's position along directions 1.., noise units.
    """
    X, sigma = d["X"][:, idx], d["sigma"][idx]
    p = noise_pca(X, sigma, through_zero=True, remove_even=remove_even)
    dirs, dA = p["dirs"].copy(), p["dirs_A"].copy()
    for i in range(len(dA)):                    # largest entry positive
        if dA[i][np.argmax(np.abs(dA[i]))] < 0:
            dirs[i], dA[i] = -dirs[i], -dA[i]
    rem = 1 if remove_even else 0
    ms = [m for m in KEEP_M if m < len(sigma) - rem]
    left = {m: leftover_after(p["Z"], dirs, m, rem) for m in ms}
    strips = list(dict.fromkeys(d["sample"]))
    lev = {s: {m: [float(np.median(left[m][d["sample"] == s])),
                   float(np.percentile(left[m][d["sample"] == s],
                                       LEFT_PCTL))] for m in ms}
           for s in strips}
    scores = p["Z"] @ dirs[:SHOW_SCORES].T
    return dict(spread=p["spread"].tolist(), dirs_A=dA.tolist(),
                leftover=lev,
                _maps=(d["where"], d["sample"], left, scores))


def color_count_3f(files=None):
    """
    Step 3f: how many color directions C1052-C1055 need.

    Three runs, all through zero, in noise units:
      'all, darkening kept'     every usable channel; hypothesis: 4
                                directions (yellow, brown, orange,
                                brightness);
      'all, darkening removed'  the same with the even darkening taken out
                                first (as in 3d); hypothesis: 3;
      'one layer per LED, darkening kept'  the least noisy layer of each
                                LED; if it finds the same count, the
                                layers are not just repeating each other.

    Returns:
        dict: channels (names), dropped (name -> reasons), sigma (A per
        channel, median over the strips), sigma_by_strip, photos, n_pixels
        per strip, and runs: run name -> `_pca_run` result plus its
        channel names.
    """
    files = files or FILES_3F
    keep, dropped, d = data_3f(files)
    names = [a1.cell_name(c) for c in keep]
    one = one_layer_per_led(keep, d["sigma"])
    plan = {"all, darkening kept": (list(range(len(keep))), False),
            "all, darkening removed": (list(range(len(keep))), True),
            "one layer per LED, darkening kept":
                ([keep.index(c) for c in one], False)}
    runs = {}
    for name, (idx, rem) in plan.items():
        runs[name] = _pca_run(d, idx, rem)
        runs[name]["channels"] = [names[i] for i in idx]
    return dict(channels=names, dropped=dropped, sigma=d["sigma"].tolist(),
                sigma_by_strip={s: v.tolist() for s, v in
                                zip(files, d["sigma_by_strip"])},
                photos=d["photos"],
                n_pixels={s: int((d["sample"] == s).sum()) for s in files},
                runs=runs)


def summarize_3f(res):
    """Print the 3f tables."""
    print(f"Step 3f: {', '.join(f'{s} ({AMOUNT_3F[s]} ug/L)' for s in FILES_3F)}")
    print(f"  interior pixels per strip: {res['n_pixels']}")
    print(f"  {len(res['channels'])} channels kept; "
          f"{len(res['dropped'])} dropped:")
    for c, why in res["dropped"].items():
        print(f"    {c:16s} {why[0]}" + (f" (+{len(why)-1} more)"
                                         if len(why) > 1 else ""))
    print("  camera noise of one pixel's A (post and pre combined, median "
          "over strips), A:")
    for c, s in zip(res["channels"], res["sigma"]):
        print(f"    {c:16s} {s:.4f}")
    for name, r in res["runs"].items():
        print(f"\n  Run '{name}', {len(r['channels'])} channels.")
        print("    spread along directions 1-10, noise units squared "
              "(1 = noise only): " + ", ".join(f"{v:.1f}" for v in
                                              r["spread"][:10]))
        ms = list(next(iter(r["leftover"].values())))
        print(f"    leftover per pixel after m directions, noise units "
              f"(median / {LEFT_PCTL}th percentile):")
        print("      " + " " * 8 + "".join(f"   m={m:<9d}" for m in ms))
        for s, lv in r["leftover"].items():
            print(f"      {s:8s}" + "".join(
                f"{lv[m][0]:5.2f}/{lv[m][1]:<6.2f} " for m in ms))


def _json_ready_3f(res):
    """color_count_3f result without the per-pixel arrays."""
    out = dict(res)
    out["runs"] = {k: {kk: vv for kk, vv in v.items() if kk != "_maps"}
                   for k, v in res["runs"].items()}
    return out


def _pad_axes(ax, f):
    """Zoom a map axis onto file f's fitted post-image pad."""
    p = a1.pad_of(f, "")
    ax.set_xlim(p.aL - 2, p.aR + 2)
    ax.set_ylim(p.bot + 2, p.top - 2)
    ax.set_xticks([])
    ax.set_yticks([])


def _strip_maps(res_run, files, values):
    """Per strip, a (rows, cols) image of `values` (one per pixel), NaN off
    the interior."""
    where, smp, _, _ = res_run["_maps"]
    out = {}
    for s, rr, cc in where:
        img = np.full(a1.pad_of(files[s], "").mask(0).shape, np.nan)
        img[rr, cc] = values[smp == s]
        out[s] = img
    return out


def show_3f(res, files=None, savefig=True):
    """
    Step 3f figures, each with a .txt beside it (NOTE_3F):
      fig/color_3f_spread.png: spread along each direction, the three
          runs stacked, log scale, with the noise level 1.
      fig/color_3f_directions.png: the first SHOW_DIRS directions of the
          run 'all, darkening kept', as A per channel (largest = 1).
      fig/color_3f_scores.png: each strip's plain color picture, then
          each pixel's position along directions 1-SHOW_SCORES.
      fig/color_3f_leftover.png: the plain color picture, then the
          leftover after 2, 3, 4 and 5 directions (run 'all, darkening
          kept').
    """
    import matplotlib.pyplot as plt
    files = files or FILES_3F
    FIG.mkdir(exist_ok=True)
    strips = list(files)
    saved = []
    # 1. spread, three runs stacked with one x axis
    fig, axs = plt.subplots(len(res["runs"]), 1, figsize=(8, 8), sharex=True)
    for ax, (name, r) in zip(axs, res["runs"].items()):
        sp = r["spread"]
        ax.semilogy(np.arange(1, len(sp) + 1), sp, "o-", ms=4)
        ax.axhline(1, color="gray", ls=":", label="camera noise only (1)")
        ax.set_ylabel("spread,\nnoise units squared", fontsize=9)
        ax.set_title(f"{name}: {len(r['channels'])} channels", fontsize=9)
        ax.grid(alpha=0.3, which="both")
        ax.legend(fontsize=8)
    axs[-1].set_xlabel("direction number (largest spread first)")
    fig.suptitle("Step 3f: C1052-C1055 post vs own pre-image, A, interior "
                 "pixels: spread along each color direction", fontsize=10)
    fig.tight_layout()
    saved.append(("color_3f_spread", fig))
    # 2. directions of the main run
    r = res["runs"]["all, darkening kept"]
    lay_color = {"B": "tab:blue", "Gb": "tab:green", "Gr": "tab:olive",
                 "R": "tab:red"}
    ch = r["channels"]
    x = np.arange(len(ch))
    cols = [lay_color[c.split(".")[1]] for c in ch]
    fig, axs = plt.subplots(SHOW_DIRS, 1, figsize=(11, 10), sharex=True)
    for i, ax in enumerate(axs):
        ax.bar(x, r["dirs_A"][i], color=cols)
        ax.axhline(0, color="k", lw=0.6)
        for j in range(1, len(ch)):             # line between LEDs
            if ch[j].split(".")[0] != ch[j - 1].split(".")[0]:
                ax.axvline(j - 0.5, color="gray", lw=0.5)
        ax.set_ylabel(f"direction {i+1}\n(spread {r['spread'][i]:.0f})",
                      fontsize=9)
        ax.grid(alpha=0.3, axis="y")
    axs[-1].set_xticks(x)
    axs[-1].set_xticklabels(ch, rotation=70, fontsize=8)
    fig.suptitle("Step 3f, all channels, darkening kept: the first "
                 f"{SHOW_DIRS} color directions as A per channel (largest "
                 "entry = +1; bar color = camera layer: blue B, green Gb, "
                 "olive Gr, red R)", fontsize=9)
    fig.tight_layout()
    saved.append(("color_3f_directions", fig))
    # 3. scores and 4. leftover maps: plain picture on top, strips across
    pics = {s: true_color(files[s]) for s in strips}
    sc = r["_maps"][3]
    rows = [(f"direction {i+1}\nposition, noise units", sc[:, i])
            for i in range(SHOW_SCORES)]
    left = r["_maps"][2]
    lrows = [(f"leftover after {m}\ndirections, noise units", left[m])
             for m in (2, 3, 4, 5) if m in left]
    for name, rws, kind in (("color_3f_scores", rows, "score"),
                            ("color_3f_leftover", lrows, "left")):
        fig, axs = plt.subplots(len(rws) + 1, len(strips),
                                figsize=(2.6 * len(strips) + 1.5,
                                         2.2 * (len(rws) + 1)),
                                squeeze=False)
        for j, s in enumerate(strips):
            axs[0, j].imshow(pics[s])
            _pad_axes(axs[0, j], files[s])
            axs[0, j].set_title(f"{s} post, {AMOUNT_3F[s]:g} ug/L",
                                fontsize=9)
        axs[0, 0].set_ylabel("white LED\n(for the eye)", fontsize=9)
        for i, (lab, vals) in enumerate(rws, start=1):
            maps = _strip_maps(r, files, vals)
            if kind == "score":
                lim = float(np.nanpercentile(np.abs(vals), 99))
                lo, hi, cmap = (0, lim, "magma") if i == 1 else \
                    (-lim, lim, "RdBu_r")
            else:
                lo, hi, cmap = 0, 4, "magma"
            for j, s in enumerate(strips):
                im = axs[i, j].imshow(maps[s], cmap=cmap, vmin=lo, vmax=hi)
                _pad_axes(axs[i, j], files[s])
            axs[i, 0].set_ylabel(lab, fontsize=8)
            fig.colorbar(im, ax=list(axs[i]), fraction=0.03, pad=0.01)
        fig.suptitle("Step 3f, all channels, darkening kept: " +
                     ("each interior pixel's position along each direction"
                      if kind == "score" else "what is left after keeping "
                      "k directions (1 = camera noise only)"), fontsize=10)
        saved.append((name, fig))
    a1.close_all()
    if savefig:
        for name, f in saved:
            out = FIG / f"{name}.png"
            f.savefig(out, dpi=100)
            out.with_suffix(".txt").write_text(NOTE_3F)
            print(f"fig saved to {out}")


NOTE_3F = """\
color_3f_*.png -- step 3f, how many color directions the strips of
2026-11-16 need (made by color_study.py, color_count_3f and show_3f)

Strips: C1052 12.8 ug/L, C1053 20 ug/L, C1054 40 ug/L (file C1054.h5, was C1054-a.h5),
C1055 600 ug/L; holder H.  Pixels: every interior pad pixel (8 or more
layer pixels from every edge) of each post-image.

A (absorbance) = -log10(post-image / the strip's own pre-image lined up),
per channel (LED . camera layer).  Bigger A = darker, more dye; 0 = no
change.  Every channel is the average of 4 repeat photos in both images.
Channels: every LED but white (no pre-image) x every camera layer that is
usable in both images of all four strips.

Noise units: each channel's A is divided by its camera noise per pixel
(post and pre-image combined, from the spread between the 4 repeat
photos).  In these units pure camera noise spreads about 1 along every
direction.  Paper texture that does not cancel between pre and post
images, and small misalignment, add to that, so the last directions sit
somewhat above 1 (3d found 2.5-3.9).

Through zero: spread is measured from A = 0 (no dye), not from the average.
Darkening kept / removed: the even darkening is the same added A in every
channel (overall brightness).  'Kept' leaves it in, so it can show up as a
direction; 'removed' takes it out first, as step 3d did.

color_3f_spread.png: y axis, the spread along each direction (mean squared
distance of the pixels along it), noise units squared, log scale; x axis,
directions, largest first.  Top: all channels, darkening kept (Bill's
hypothesis predicts 4 directions well above the rest: yellow, brown,
orange and brightness).  Middle: darkening removed (predicts 3).  Bottom:
one layer per LED (the least noisy), darkening kept: the same count here
means the four layers of one LED are not just repeating each other.

color_3f_directions.png: each panel one direction, drawn as the change in
A per channel that moving along it makes, scaled so the largest entry is
+1.  The sign is arbitrary (a direction and its mirror are the same
direction).  Gray lines separate LEDs; LEDs run from violet (shortest
wavelength) to photo_red (longest).

color_3f_scores.png: top row, a plain picture from the white LED (post
only, for the eye, not used in any number).  Below, each pixel's position
along directions 1-4, noise units: where on the pad each direction is
found.  Direction 1 runs from 0 up (darker); the others are centered on 0,
red and blue being opposite signs.

color_3f_leftover.png: top row as above.  Below, per pixel, what is left
after keeping the first k directions: the length of the rest, noise
units, divided by sqrt(number of directions left) so that noise alone gives
about 1.  Bright = the kept directions do not describe that pixel.
"""

ABOUT_3F = {
    "what": "Step 3f: principal components of C1052-C1055 interior pixels, "
            "through zero, noise units; color_study.color_count_3f().",
    "A": "-log10(post / own pre-image lined up), bigger = darker",
    "channels": "LED.layer usable in pre and post of all four strips",
    "dropped": "channel -> reasons it was left out",
    "sigma": "camera noise of one pixel's A, post and pre combined, "
             "median over the strips, A",
    "photos": "strip -> channel -> [post rung, post photos averaged, pre "
              "rung, pre photos averaged]",
    "runs": "run name -> spread (noise units squared, 1 = noise only), "
            "dirs_A (A per channel, largest entry +1), leftover (strip -> "
            "m -> [median, 95th percentile], noise units, 1 = noise only)",
}


# ── step 3f-2: does the third direction rest on one strip? ─────────────

def leave_one_out_3f(files=None, ks=(2, 3, 4)):
    """
    Step 3f-2: find the directions with one strip left out, then measure
    every strip -- the left-out one included -- against them.

    If the left-out strip's leftover after 3 directions stays near the
    others' (about 2 noise units), its color lies in the space the other
    three strips already span: the third direction does not rest on it
    alone.  If it jumps (like C1054's 10.5 after 2 directions in 3f), that
    strip is the only one carrying the third color.

    All 22 channels, through zero, darkening kept, noise units (as the
    first run of 3f).

    Returns:
        list of dict per left-out strip: left_out, spread (first 6
        directions of the other three strips, noise units squared),
        leftover (strip -> k -> [median, LEFT_PCTL percentile], noise
        units, 1 = noise only).
    """
    files = files or FILES_3F
    _, _, d = data_3f(files)
    Z = d["X"] / d["sigma"]                       # (pixels, channels)
    rows = []
    for out in files:
        train = d["sample"] != out
        _, s, Vt = np.linalg.svd(Z[train], full_matrices=False)
        lev = {}
        for k in ks:
            left = leftover_after(Z, Vt, k, removed=0)
            lev[k] = {sm: [float(np.median(left[d["sample"] == sm])),
                           float(np.percentile(left[d["sample"] == sm],
                                               LEFT_PCTL))] for sm in files}
        rows.append(dict(left_out=out,
                         spread=(s[:6] ** 2 / train.sum()).tolist(),
                         leftover=lev))
    return rows


def summarize_leave_one_out(rows):
    """Print the 3f-2 table."""
    print("Step 3f-2: directions found with one strip left out; leftover "
          f"per pixel, noise units, median ({LEFT_PCTL}th percentile)")
    for r in rows:
        print(f"\n  left out {r['left_out']}: spread of the other three "
              "along directions 1-6: " + ", ".join(f"{v:.0f}" for v in
                                                  r["spread"]))
        for k, lv in r["leftover"].items():
            print(f"    after {k}: " + "  ".join(
                f"{s}{'*' if s == r['left_out'] else ' '} {v[0]:5.2f} "
                f"({v[1]:5.2f})" for s, v in lv.items()))
    print("  * = the strip left out of finding the directions")


ABOUT_3F2 = {
    "what": "Step 3f-2: color_study.leave_one_out_3f(); directions found "
            "without one strip, every strip measured against them.",
    "spread": "first 6 directions of the other three strips, noise units "
              "squared",
    "leftover": "strip -> k -> [median, 95th percentile] of the per-pixel "
                "leftover after k directions, noise units, 1 = noise only",
}


# ── step 3g: three reference colors on C1052-C1055 ─────────────────────
#
# Each pixel's list of A (one per channel) is written as
#     A = gamma*1 + c_Y*y + c_B*b + c_O*o + leftover,
# where 1 is the list of all ones (even darkening), and y, b, o are the
# reference lists: the average A over the interior of one strip each.
# With S = [1 y b o] (one column each), M = (S^T S)^-1 S^T turns a pixel's
# list into (gamma, c_Y, c_B, c_O) in one multiplication (`unmix_matrix`).
# c = 1 means as much of that color as its reference strip's average.
#
# Caution: each reference strip gets its own color as 1 and the others as
# 0 on average, by construction.  The tests are C1053 (not a reference),
# and the pattern inside each strip (the dots).

#: The reference strips (Bill, 2026-11-16, first pass): yellow from the
#: lowest arsenic, orange from C1054 (Bill sees much orange), brown from the
#: highest.  None of them is surely a pure color.
REFS_3G = {"yellow": "C1052", "orange": "C1054", "brown": "C1055"}


def three_refs_3g(files=None):
    """
    Step 3g: the reference lists, the matrix M, and per strip the amounts
    and the leftover with two references (yellow, brown) and with three
    (yellow, brown, orange).  Both keep the even-darkening column.

    Returns:
        dict: channels; y, b, o (A per channel); M2, M3 (rows gamma, c_Y,
        c_B[, c_O]); row_len_2, row_len_3 (length of each row of M: how
        much one unit of channel noise, the same in every channel, moves
        that amount); strips (per strip: n, conc, and for each amount and
        the leftover the median, 5th and 95th percentile; leftover is the
        root mean square over the channels, A); and '_maps' (per pixel
        amounts and leftover) for `show_3g`.
    """
    files = files or FILES_3F
    keep, _, d = data_3f(files)
    X, smp = d["X"], d["sample"]                   # (pixels, channels)
    ref = {n: X[smp == s].mean(0) for n, s in REFS_3G.items()}
    y, b, o = ref["yellow"], ref["brown"], ref["orange"]
    S2, M2 = unmix_matrix(y, b)
    S3, M3 = unmix_matrix(y, b, o)
    per_px = {}
    for tag, S_, M_ in (("2", S2, M2), ("3", S3, M3)):
        c = M_ @ X.T                               # (amounts, pixels)
        left = X.T - S_ @ c                        # (channels, pixels)
        per_px[tag] = dict(c=c, left=np.sqrt((left ** 2).mean(0)))
    names = {"2": ("gamma", "c_Y", "c_B"), "3": ("gamma", "c_Y", "c_B",
                                                 "c_O")}

    def stats(v):
        return [float(np.median(v)), float(np.percentile(v, 5)),
                float(np.percentile(v, 95))]
    strips = {}
    for s in files:
        sel = smp == s
        row = dict(n=int(sel.sum()), conc=AMOUNT_3F[s])
        for tag in ("2", "3"):
            for nm, v in zip(names[tag], per_px[tag]["c"]):
                row[f"{nm}_{tag}"] = stats(v[sel])
            row[f"leftover_{tag}"] = stats(per_px[tag]["left"][sel])
        strips[s] = row
    return dict(channels=[a1.cell_name(c) for c in keep], y=y.tolist(),
                b=b.tolist(), o=o.tolist(), M2=M2.tolist(), M3=M3.tolist(),
                row_len_2=np.linalg.norm(M2, axis=1).tolist(),
                row_len_3=np.linalg.norm(M3, axis=1).tolist(),
                strips=strips, _maps=(d["where"], smp, per_px))


def summarize_3g(res):
    """Print the 3g reference lists, noise multipliers and amounts."""
    print("Step 3g: reference lists, A (bigger = darker), "
          + ", ".join(f"{n} = {s} interior mean" for n, s in REFS_3G.items()))
    for c, y, o, b in zip(res["channels"], res["y"], res["o"], res["b"]):
        print(f"  {c:16s} yellow {y:7.4f}   orange {o:7.4f}   brown {b:7.4f}")
    print("  row lengths of M (noise in each amount per unit of channel "
          "noise): two colors gamma/c_Y/c_B "
          + "/".join(f"{x:.2f}" for x in res["row_len_2"])
          + "; three colors gamma/c_Y/c_B/c_O "
          + "/".join(f"{x:.2f}" for x in res["row_len_3"]))
    print("\n  per strip, median [5th, 95th percentile] over interior pixels;"
          " leftover = rms over channels, A")
    for s, r in res["strips"].items():
        print(f"  {s} ({r['conc']:g} ug/L, {r['n']} px)")
        for tag, nm in (("2", ("gamma", "c_Y", "c_B")),
                        ("3", ("gamma", "c_Y", "c_B", "c_O"))):
            print(f"    {tag} refs: " + "  ".join(
                f"{n} {r[f'{n}_{tag}'][0]:+.3f} [{r[f'{n}_{tag}'][1]:+.3f},"
                f"{r[f'{n}_{tag}'][2]:+.3f}]" for n in nm)
                + f"  leftover {r[f'leftover_{tag}'][0]:.4f} "
                f"[{r[f'leftover_{tag}'][1]:.4f},{r[f'leftover_{tag}'][2]:.4f}]")


def show_3g(res, files=None, savefig=True):
    """
    Step 3g figures (each with NOTE_3G beside it as .txt):
      fig/color_3g_refs.png: the three reference lists, A per channel;
          below, the same scaled to largest = 1, to compare their shapes.
      fig/color_3g_maps.png: per strip, the plain picture, then c_Y, c_O,
          c_B, gamma and the leftover with two and with three references.
    """
    import matplotlib.pyplot as plt
    files = files or FILES_3F
    FIG.mkdir(exist_ok=True)
    saved = []
    ch = res["channels"]
    x = np.arange(len(ch))
    look = {"yellow": ("y", "goldenrod"), "orange": ("o", "darkorange"),
            "brown": ("b", "saddlebrown")}
    fig, axs = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    for n, (k, col) in look.items():
        v = np.array(res[k])
        lab = f"{n} ({REFS_3G[n]}, {AMOUNT_3F[REFS_3G[n]]:g} ug/L)"
        axs[0].plot(x, v, "o-", color=col, label=lab)
        axs[1].plot(x, v / v.max(), "o-", color=col, label=lab)
    for ax in axs:
        for j in range(1, len(ch)):
            if ch[j].split(".")[0] != ch[j - 1].split(".")[0]:
                ax.axvline(j - 0.5, color="gray", lw=0.5)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    axs[0].set_ylabel("A, interior mean\n(bigger = darker)")
    axs[1].set_ylabel("A scaled to\nlargest = 1")
    axs[1].set_xticks(x)
    axs[1].set_xticklabels(ch, rotation=70, fontsize=8)
    fig.suptitle("Step 3g: the three reference colors, post vs own pre-image, "
                 "A per channel (LEDs violet -> photo_red)", fontsize=10)
    fig.tight_layout()
    saved.append(("color_3g_refs", fig))
    # maps
    where, smp, per_px = res["_maps"]
    strips = list(files)
    rows = [("c_Y yellow", per_px["3"]["c"][1], (0, 1.5), "magma"),
            ("c_O orange", per_px["3"]["c"][3], (0, 1.5), "magma"),
            ("c_B brown", per_px["3"]["c"][2], (0, 1.5), "magma"),
            ("gamma, A", per_px["3"]["c"][0], (-0.05, 0.05), "RdBu_r"),
            ("leftover, 2 refs\nA", per_px["2"]["left"], (0, 0.03), "magma"),
            ("leftover, 3 refs\nA", per_px["3"]["left"], (0, 0.03), "magma")]
    fig, axs = plt.subplots(len(rows) + 1, len(strips),
                            figsize=(2.6 * len(strips) + 1.5,
                                     2.1 * (len(rows) + 1)), squeeze=False)
    for j, s in enumerate(strips):
        axs[0, j].imshow(true_color(files[s]))
        _pad_axes(axs[0, j], files[s])
        axs[0, j].set_title(f"{s} post, {AMOUNT_3F[s]:g} ug/L", fontsize=9)
    axs[0, 0].set_ylabel("white LED\n(for the eye)", fontsize=9)
    run = {"_maps": (where, smp, None, None)}
    for i, (lab, vals, (lo, hi), cmap) in enumerate(rows, start=1):
        maps = _strip_maps(run, files, vals)
        for j, s in enumerate(strips):
            im = axs[i, j].imshow(maps[s], cmap=cmap, vmin=lo, vmax=hi)
            _pad_axes(axs[i, j], files[s])
        axs[i, 0].set_ylabel(lab, fontsize=8)
        fig.colorbar(im, ax=list(axs[i]), fraction=0.03, pad=0.01)
    fig.suptitle("Step 3g: amounts of yellow (C1052 = 1), orange (C1054 = 1) "
                 "and brown (C1055 = 1), even darkening, and leftover",
                 fontsize=10)
    saved.append(("color_3g_maps", fig))
    a1.close_all()
    if savefig:
        for name, f in saved:
            out = FIG / f"{name}.png"
            f.savefig(out, dpi=100)
            out.with_suffix(".txt").write_text(NOTE_3G)
            print(f"fig saved to {out}")


NOTE_3G = """\
color_3g_*.png -- step 3g, three reference colors on the strips of
2026-11-16 (made by color_study.py, three_refs_3g and show_3g)

A (absorbance) = -log10(post-image / the strip's own pre-image lined up),
per channel (LED . camera layer); bigger = darker; 4 repeat photos
averaged; 22 channels (see color_3f_*.txt).  Interior pad pixels only.

Reference lists: the average A over one strip's interior --
  yellow y: C1052 (12.8 ug/L);  orange o: C1054 (40 ug/L);
  brown b: C1055 (600 ug/L).
None is surely a pure color.

One matrix multiplication splits each pixel's list into
  gamma: an even darkening, the same A in every channel;
  c_Y, c_O, c_B: amounts of the three reference colors, 1 = as much as
  the reference strip's average, 0 = none.  Below 0 means the pixel's
  color lies outside what positive amounts of the three can make.
By construction each reference strip averages 1 of its own color and 0
of the other two; the real tests are C1053 and the pattern inside each
strip.

color_3g_refs.png: top, each reference list, A per channel; bottom, the
same divided by its largest value, so the shapes (which light each color
takes most) can be compared.  LEDs run from violet (shortest wavelength)
to photo_red (longest); gray lines separate LEDs.

color_3g_maps.png: columns = strips.  Rows: a plain picture from the white
LED (for the eye only), c_Y, c_O, c_B (scale 0-1.5), gamma (A, -0.05 to
+0.05), and the leftover (root mean square over the channels of what the
fit cannot describe, A, scale 0-0.03) with two references (yellow and
brown) and with three.  Camera noise alone gives about 0.004 A; paper
texture about 0.006-0.008 A.
"""

ABOUT_3G = {
    "what": "Step 3g: color_study.three_refs_3g(); references yellow "
            "C1052, orange C1054, brown C1055 (interior means).",
    "A": "-log10(post / own pre-image lined up), bigger = darker",
    "y, o, b": "reference lists, A per channel",
    "M2, M3": "rows gamma, c_Y, c_B[, c_O]; M = (S^T S)^-1 S^T, "
              "S = [1 y b (o)]",
    "row_len_2, row_len_3": "length of each row of M: noise in that amount "
                            "per unit of channel noise",
    "strips": "per strip: [median, 5th, 95th percentile] over interior "
              "pixels of each amount (1 = reference) and of the leftover "
              "(rms over channels, A); suffix _2 two references, _3 three",
}


# ── step 3h: would a generic (average) pre-image do? ───────────────────
#
# Bill, 2026-11-16: many archives have good post-images but an incomplete
# or missing pre-image.  Could they be divided by a generic pre-image (an
# average dry pad) instead, adding some noise but many more strips?  For
# now the aim is telling colors apart, not calibrating to arsenic.
#
# THE TEST: on the four strips that do have full pre-images, divide each
# post-image by the average of the OTHER three strips' pre-images, lined up
# onto it (`white_study._carry`), and compare with dividing by its own.
# The difference,
#     error = A_generic - A_own = log10(R_generic / R_own),
# is exactly what a generic white would add.  Two parts matter:
#   1. its average over the pad, per channel: a false color list added to
#      the whole strip.  Turned into amounts with 3g's matrix, it says how
#      far the strip's yellow / orange / brown would move.
#   2. its spread from pixel to pixel: the dry pad's own pattern (paper
#      texture), which no longer cancels.  It adds noise to each pixel.
# The four strips are one paper lot, one holder, one day: older archives
# (other holders, other lots, other calibrations) can only do worse, so
# these numbers are a lower bound on the error.

def generic_white_3h(files=None, refs=None):
    """
    Step 3h: the error a generic pre-image (the average of the other
    strips' pre-images) adds, per strip.

    Args:
        files: sample -> file (the strips with full pre-images).
        refs: the `three_refs_3g` result, for turning the average error
            into amounts.

    Returns:
        dict: channels; strips: per strip,
          mean_err   list per channel, interior mean of the error, A;
          pixel_err  list per channel, spread (standard deviation) of the
                     error over interior pixels, A;
          shift_3    the mean error turned into (gamma, c_Y, c_B, c_O)
                     with 3g's M3 (how far the strip's amounts move);
          own_3      the strip's own median amounts (3g), to compare;
          pixel_noise_3  the per-pixel error turned into amounts: the
                     spread over pixels of M3 @ error, per amount.
    """
    files = files or FILES_3F
    keep, _, _ = data_3f(files)
    M3 = np.array(refs["M3"]) if refs else None
    Rpre, Rpost = {}, {}
    for s, f in files.items():
        for c in keep:
            Rpost[s, c] = np.array(sr.frame(f, c, "")["R"], float)
            Rpre[s, c] = np.array(sr.frame(cs.pre_source(f), c, a1.PRE)["R"],
                                  float)
        a1.close_all()
    out = {}
    for s, f in files.items():
        zone, _, _ = ws.zones_of(f, "")
        z = zone["interior"]
        E = []
        for c in keep:
            shape = Rpost[s, c].shape
            own = ws._carry(cs.pre_source(f), a1.PRE, f, "", Rpre[s, c],
                            shape)
            others = [ws._carry(cs.pre_source(g), a1.PRE, f, "",
                                Rpre[t, c], shape)
                      for t, g in files.items() if t != s]
            gen = np.mean(others, axis=0)
            with np.errstate(invalid="ignore", divide="ignore"):
                E.append(np.log10(gen / own))
        E = np.stack(E)                            # (channels, rows, cols)
        z = z & np.isfinite(E).all(0)
        Ez = E[:, z]                               # (channels, pixels)
        row = dict(n=int(z.sum()), mean_err=Ez.mean(1).tolist(),
                   pixel_err=Ez.std(1).tolist())
        if M3 is not None:
            row["shift_3"] = (M3 @ Ez.mean(1)).tolist()
            row["pixel_noise_3"] = (M3 @ (Ez - Ez.mean(1, keepdims=True))
                                    ).std(1).tolist()
            row["own_3"] = [refs["strips"][s][f"{n}_3"][0] for n in
                            ("gamma", "c_Y", "c_B", "c_O")]
        out[s] = row
    a1.close_all()
    return dict(channels=[a1.cell_name(c) for c in keep], strips=out)


def summarize_3h(res):
    """Print the 3h tables."""
    print("Step 3h: error from dividing by the average of the OTHER strips' "
          "pre-images instead of the strip's own, A (interior pixels)")
    print(f"  {'channel':16s}" + "".join(f"{s:>18s}" for s in res["strips"]))
    print(f"  {'':16s}" + "".join(f"{'mean   pixel sd':>18s}"
                                   for _ in res["strips"]))
    for i, c in enumerate(res["channels"]):
        print(f"  {c:16s}" + "".join(
            f"{r['mean_err'][i]:+9.4f}{r['pixel_err'][i]:8.4f} "
            for r in res["strips"].values()))
    print("\n  in amounts (3g matrix, three references): the strip's own "
          "median, the shift a generic white adds to the whole strip, and "
          "the per-pixel noise it adds")
    for s, r in res["strips"].items():
        if "shift_3" not in r:
            continue
        print(f"  {s}: " + "  ".join(
            f"{n} own {o:+.3f} shift {sh:+.3f} px-noise {pn:.3f}"
            for n, o, sh, pn in zip(("gamma", "c_Y", "c_B", "c_O"),
                                    r["own_3"], r["shift_3"],
                                    r["pixel_noise_3"])))


ABOUT_3H = {
    "what": "Step 3h: color_study.generic_white_3h(); each strip's post "
            "divided by the mean of the other three strips' pre-images, "
            "against its own pre-image.",
    "error": "A_generic - A_own = log10(R_generic / R_own), A; positive = "
             "the generic white reads the strip darker",
    "mean_err, pixel_err": "per channel, interior mean and standard "
                           "deviation over pixels of the error, A",
    "shift_3": "M3 @ mean error: change in (gamma, c_Y, c_B, c_O) for the "
               "whole strip; amounts in units of the reference strips",
    "pixel_noise_3": "standard deviation over pixels of M3 @ (error - its "
                     "mean): per-pixel noise added to each amount",
    "own_3": "the strip's own median amounts from 3g, for comparison",
}


# ── step 3i: seven strips, 5-600 ug/L ──────────────────────────────────
#
# THE QUESTION (Bill, 2026-11-19): with C1056-C1058 added, is there enough
# data to tell yellow, orange and brown apart well -- each color's amount
# counted equally -- and which LED-layer channels matter for that?  Not yet
# a calibration to treatments.standard_conc, but is it on track for one?
#
# PARTS
#   count   principal components on all 7 strips (as 3f), and each strip
#           measured against the directions of the other six (as 3f-2).
#   fit     three reference colors, yellow = the palest strip (C1057, the
#           work plan's rule), orange = C1054, brown = the darkest (C1055).
#           Each reference list is scaled so its darkest channel is 1, so
#           every amount is in the same unit: A in that color's darkest
#           channel.  An error of 0.01 then means the same A whichever
#           color it is in -- the "equal weight" Bill asked for.
#   noise   per-pixel noise of every channel, and how it is shared between
#           channels, from the difference between each interior pixel and
#           its right-hand neighbor.  Dye changes little over one pixel, so
#           the difference holds camera noise and paper texture (twice
#           their variance).  Independent of the fit.
#   rank    channels removed one at a time, each time the one whose loss
#           hurts the worst of the three colors least; once per channel and
#           once per whole LED (capture time is spent per LED, not layer).

#: The seven holder-H strips with full 9-LED pre-images, 4 photos per LED,
#: in order of arsenic.  sample -> file.
FILES_3I = {"C1057": "C1057", "C1052": "C1052", "C1053": "C1053",
            "C1054": "C1054", "C1056": "C1056", "C1058": "C1058",
            "C1055": "C1055"}
#: Reference strips.  Yellow: the palest (lowest arsenic, work plan step
#: 3); orange: C1054 (3g); brown: the darkest (highest arsenic).
REFS_3I = {"yellow": "C1057", "orange": "C1054", "brown": "C1055"}
COLORS = ("yellow", "orange", "brown")


def conc_3i(files):
    """Sample -> treatments.standard_conc (ug/L), via chain_samples."""
    return {s: cs.concentration(s) for s in files}


def count_3i(files=None):
    """
    The 3f count and the 3f-2 leave-one-out on all strips: all channels,
    through zero, darkening kept, noise units.

    Returns:
        dict: channels, dropped, spread (directions 1-8, noise units
        squared), leftover (strip -> k -> [median, LEFT_PCTL percentile]
        after k = 3, 4 directions found on all strips), loo (strip -> k ->
        median leftover of that strip against the directions found
        without it), lists (strip -> its interior mean A per channel).
    """
    files = files or FILES_3I
    keep, dropped, d = data_3f(files)
    p = noise_pca(d["X"], d["sigma"], through_zero=True, remove_even=False)
    lev = {}
    for k in (3, 4):
        left = leftover_after(p["Z"], p["dirs"], k, removed=0)
        for s in files:
            sel = d["sample"] == s
            lev.setdefault(s, {})[k] = [float(np.median(left[sel])),
                                        float(np.percentile(left[sel],
                                                            LEFT_PCTL))]
    loo = {r["left_out"]: {k: r["leftover"][k][r["left_out"]][0]
                           for k in r["leftover"]}
           for r in leave_one_out_3f(files, ks=(3, 4))}
    lists = {s: d["X"][d["sample"] == s].mean(0).tolist() for s in files}
    return dict(channels=[a1.cell_name(c) for c in keep], dropped=dropped,
                spread=p["spread"][:8].tolist(), leftover=lev, loo=loo,
                lists=lists)


def neighbor_noise(files=None, **opt):
    """
    Per-pixel noise of every channel, and how it is shared between them,
    from right-hand-neighbor differences.

    For each strip, every pair of interior pixels side by side in a row:
    D = A(row, col+1) - A(row, col), one list over the channels.  If both
    pixels hold the same dye, D is the difference of two independent
    noise draws, so its covariance is twice the noise covariance.

    Returns:
        C  array (channels, channels): noise covariance of one pixel's A,
           A squared; its diagonal square-rooted is each channel's noise
           (camera + texture), A.
        n  number of neighbor pairs used.
    """
    files = files or FILES_3I
    keep, _, d = data_3f(files, **opt)     # opt: `data_3f`'s options
    D = []
    for s, rr, cc in d["where"]:
        Xs = d["X"][d["sample"] == s]              # (pixels, channels)
        pos = {(r, c): i for i, (r, c) in enumerate(zip(rr, cc))}
        pairs = [(i, pos[(r, c + 1)]) for i, (r, c) in
                 enumerate(zip(rr, cc)) if (r, c + 1) in pos]
        a, b = np.array(pairs).T
        D.append(Xs[b] - Xs[a])
    D = np.vstack(D)
    return np.cov(D, rowvar=False) / 2, len(D)


def _wfit(S, C):
    """
    Weighted unmixing matrix and its per-pixel errors.

    Each channel's equation is weighted by 1 / its noise variance (the
    diagonal of C), so a noisy channel counts less:
        M = (S^T W S)^-1 S^T W,  W = diag(1 / C_kk).
    The amounts' noise covariance is then M C M^T (C keeps the noise
    shared between channels, e.g. texture seen by all layers of one LED).

    Returns:
        (M, err): M array (amounts, channels); err array (amounts,), the
        per-pixel standard error of each amount (same unit as the
        amounts).  (None, inf) if the channels cannot separate the
        columns of S.
    """
    w = 1 / np.diag(C)
    G = S.T @ (S * w[:, None])
    if np.linalg.matrix_rank(G) < S.shape[1] or np.linalg.cond(G) > 1e10:
        return None, np.full(S.shape[1], np.inf)
    M = np.linalg.solve(G, S.T * w)
    return M, np.sqrt(np.diag(M @ C @ M.T))


def fit_3i(files=None):
    """
    Three reference colors on all strips, weighted by the neighbor noise.

    Reference lists: interior mean A of REFS_3I's strips, each divided by
    its own largest value, so 1 unit of a color = A of 1 in its darkest
    channel.  S = [1 y o b].

    Returns:
        dict: channels; refs (color -> scaled list), peak (color -> the
        reference strip's A in that color's darkest channel, and which
        channel); noise_A (per channel, A); n_pairs; err_full (per-pixel
        error of gamma, Y, O, B with every channel, A); strips (per strip:
        conc, n, [median, 5th, 95th percentile] of gamma and each amount,
        leftover rms over channels (A) median and 95th percentile, and the
        mean amount over the interior); '_fit' (S, C, M, per-pixel amounts
        and leftover) for the other 3i functions.
    """
    files = files or FILES_3I
    keep, _, d = data_3f(files)
    X, smp = d["X"], d["sample"]
    names = [a1.cell_name(c) for c in keep]
    raw = {c: X[smp == REFS_3I[c]].mean(0) for c in COLORS}
    refs = {c: raw[c] / raw[c].max() for c in COLORS}
    S = np.column_stack([np.ones(len(keep))] + [refs[c] for c in COLORS])
    C, npairs = neighbor_noise(files)
    M, err = _wfit(S, C)
    amt = X @ M.T                                  # (pixels, 4)
    left = np.sqrt(((X - amt @ S.T) ** 2).mean(1))
    conc = conc_3i(files)
    strips = {}
    for s in files:
        sel = smp == s
        row = dict(conc=conc[s], n=int(sel.sum()))
        for j, nm in enumerate(("gamma",) + COLORS):
            v = amt[sel, j]
            row[nm] = [float(np.median(v)), float(np.percentile(v, 5)),
                       float(np.percentile(v, 95))]
            row[f"{nm}_mean"] = float(v.mean())
        row["leftover"] = [float(np.median(left[sel])),
                           float(np.percentile(left[sel], LEFT_PCTL))]
        strips[s] = row
    return dict(channels=names,
                refs={c: refs[c].tolist() for c in COLORS},
                peak={c: [float(raw[c].max()), names[int(raw[c].argmax())]]
                      for c in COLORS},
                noise_A=np.sqrt(np.diag(C)).tolist(), n_pairs=npairs,
                err_full=err.tolist(), strips=strips,
                _fit=dict(S=S, C=C, M=M, amt=amt, left=left,
                          where=d["where"], sample=smp, keep=keep))


def rank_3i(fit):
    """
    Which channels matter, with the three colors weighted equally.

    Backward removal: start with every channel; at each step try leaving
    out each remaining channel (or whole LED), refit the weighted matrix
    (`_wfit`), and drop the one that leaves the smallest WORST per-pixel
    error among yellow, orange and brown.  Stop when the colors can no
    longer be separated.

    Returns:
        dict 'channel' and 'led': each a list of steps, first = all kept:
        removed (name or None), kept (names), err (per-pixel error of
        yellow, orange, brown, A in each color's darkest channel), worst.
    """
    S, C, keep = fit["_fit"]["S"], fit["_fit"]["C"], fit["_fit"]["keep"]
    names = [a1.cell_name(c) for c in keep]

    def errs(idx):
        _, e = _wfit(S[idx], C[np.ix_(idx, idx)])
        return e[1:]

    out = {}
    for mode in ("channel", "led"):
        if mode == "channel":
            groups = {n: [i] for i, n in enumerate(names)}
        else:
            groups = {}
            for i, c in enumerate(keep):
                groups.setdefault(c[0], []).append(i)
        cur = list(groups)
        idx = lambda g: sorted(i for k in g for i in groups[k])
        e = errs(idx(cur))
        steps = [dict(removed=None, kept=list(cur), err=e.tolist(),
                      worst=float(e.max()))]
        while len(cur) > 1:
            best = None
            for k in cur:
                trial = [x for x in cur if x != k]
                e = errs(idx(trial))
                if np.isfinite(e).all() and (best is None or
                                             e.max() < best[1].max()):
                    best = (k, e)
            if best is None:
                break
            cur.remove(best[0])
            steps.append(dict(removed=best[0], kept=list(cur),
                              err=best[1].tolist(),
                              worst=float(best[1].max())))
        out[mode] = steps
    return out


def summarize_3i(cnt, fit, rank):
    """Print the 3i tables."""
    conc = conc_3i(FILES_3I)
    print("Step 3i: " + ", ".join(f"{s} {conc[s]:g}" for s in FILES_3I)
          + " ug/L")
    print(f"  {len(cnt['channels'])} channels; dropped: "
          + ", ".join(cnt["dropped"]))
    print("  spread along directions 1-8 (all strips, darkening kept), noise "
          "units squared: " + ", ".join(f"{v:.0f}" for v in cnt["spread"]))
    print("  leftover per pixel, noise units, median: after 3 / after 4 "
          "directions (all strips) | the strip against the other six's 3 / 4")
    for s in FILES_3I:
        lv, lo = cnt["leftover"][s], cnt["loo"][s]
        print(f"    {s} ({conc[s]:>5g}): {lv[3][0]:5.2f} / {lv[4][0]:5.2f}"
              f"   |  {lo[3]:6.2f} / {lo[4]:6.2f}")
    print("\n  references (scaled so the darkest channel = 1): "
          + "; ".join(f"{c} {REFS_3I[c]}, {fit['peak'][c][0]:.3f} A at "
                      f"{fit['peak'][c][1]}" for c in COLORS))
    print(f"  noise per pixel from {fit['n_pairs']} neighbor pairs, A: "
          + ", ".join(f"{c} {v:.4f}" for c, v in zip(fit["channels"],
                                                     fit["noise_A"])))
    print("  per-pixel error with all channels, A (gamma, yellow, orange, "
          "brown): " + ", ".join(f"{v:.4f}" for v in fit["err_full"]))
    print("\n  amounts, A in each color's darkest channel: median [5th, 95th "
          "percentile] over interior pixels; leftover rms A median (95th)")
    for s, r in fit["strips"].items():
        print(f"    {s} {r['conc']:>5g}: " + "  ".join(
            f"{nm} {r[nm][0]:+.3f} [{r[nm][1]:+.3f},{r[nm][2]:+.3f}]"
            for nm in ("gamma",) + COLORS)
            + f"  left {r['leftover'][0]:.4f} ({r['leftover'][1]:.4f})")
    for mode in ("led", "channel"):
        print(f"\n  backward removal by {mode}: removed -> per-pixel error "
              "yellow / orange / brown, A (worst)")
        for st in rank[mode]:
            e = st["err"]
            print(f"    {str(st['removed']):16s} {len(st['kept']):2d} kept: "
                  f"{e[0]:.4f} / {e[1]:.4f} / {e[2]:.4f}  ({st['worst']:.4f})")
        print(f"    last kept: {rank[mode][-1]['kept']}")


def show_3i(cnt, fit, rank, files=None, savefig=True):
    """
    Step 3i figures (each with NOTE_3I beside it as .txt):
      fig/color_3i_lists.png: every strip's interior mean A per channel,
          and the same scaled to largest = 1.
      fig/color_3i_amounts.png: yellow, orange and brown amounts and the
          leftover per strip against standard_conc (log scale).
      fig/color_3i_maps.png: per strip the plain picture, the three
          amounts, gamma and the leftover.
      fig/color_3i_channels.png: per-pixel error of each color as
          channels (top) or whole LEDs (bottom) are removed.
    """
    import matplotlib.pyplot as plt
    files = files or FILES_3I
    FIG.mkdir(exist_ok=True)
    conc = conc_3i(files)
    strips = list(files)
    ccol = {"yellow": "goldenrod", "orange": "darkorange",
            "brown": "saddlebrown"}
    shade = plt.cm.viridis(np.linspace(0, 0.9, len(strips)))
    saved = []
    # 1. lists
    ch = cnt["channels"]
    x = np.arange(len(ch))
    fig, axs = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    for s, col in zip(strips, shade):
        v = np.array(cnt["lists"][s])
        axs[0].plot(x, v, "o-", ms=3, color=col, label=f"{s} {conc[s]:g} ug/L")
        axs[1].plot(x, v / v.max(), "o-", ms=3, color=col)
    for ax in axs:
        for j in range(1, len(ch)):
            if ch[j].split(".")[0] != ch[j - 1].split(".")[0]:
                ax.axvline(j - 0.5, color="gray", lw=0.5)
        ax.grid(alpha=0.3)
    axs[0].legend(fontsize=8)
    axs[0].set_ylabel("A, interior mean\n(bigger = darker)")
    axs[1].set_ylabel("A scaled to\nlargest = 1")
    axs[1].set_xticks(x)
    axs[1].set_xticklabels(ch, rotation=70, fontsize=8)
    fig.suptitle("Step 3i: each strip's average color, post vs own "
                 "pre-image, A per channel", fontsize=10)
    fig.tight_layout()
    saved.append(("color_3i_lists", fig))
    # 2. amounts against concentration
    cx = np.array([conc[s] for s in strips])
    fig, axs = plt.subplots(4, 1, figsize=(7, 10), sharex=True)
    for ax, c in zip(axs, COLORS):
        md = np.array([fit["strips"][s][c][0] for s in strips])
        lo = np.array([fit["strips"][s][c][1] for s in strips])
        hi = np.array([fit["strips"][s][c][2] for s in strips])
        ax.errorbar(cx, md, yerr=[md - lo, hi - md], fmt="o-",
                    color=ccol[c], capsize=3)
        ax.axhline(0, color="k", lw=0.6)
        ax.set_ylabel(f"{c}, A at its\ndarkest channel", fontsize=9)
        ax.grid(alpha=0.3, which="both")
    lv = np.array([fit["strips"][s]["leftover"][0] for s in strips])
    axs[3].plot(cx, lv, "ko-")
    axs[3].set_ylabel("leftover, rms\nover channels, A", fontsize=9)
    axs[3].grid(alpha=0.3, which="both")
    axs[3].set_xscale("log")
    axs[3].set_xlabel("treatments.standard_conc, ug/L (log scale)")
    for s, xv in zip(strips, cx):
        axs[0].annotate(s, (xv, fit["strips"][s]["yellow"][2]), fontsize=7,
                        ha="center", va="bottom")
    fig.suptitle("Step 3i: amounts per strip, interior median with 5th-95th "
                 "percentile bars", fontsize=10)
    fig.tight_layout()
    saved.append(("color_3i_amounts", fig))
    # 3. maps
    F = fit["_fit"]
    run = {"_maps": (F["where"], F["sample"], None, None)}
    rows = [("yellow, A", F["amt"][:, 1], (0, 0.8), "magma"),
            ("orange, A", F["amt"][:, 2], (0, 0.8), "magma"),
            ("brown, A", F["amt"][:, 3], (0, 0.8), "magma"),
            ("gamma, A", F["amt"][:, 0], (-0.05, 0.05), "RdBu_r"),
            ("leftover, A", F["left"], (0, 0.03), "magma")]
    fig, axs = plt.subplots(len(rows) + 1, len(strips),
                            figsize=(2.1 * len(strips) + 1.5,
                                     2.0 * (len(rows) + 1)), squeeze=False)
    for j, s in enumerate(strips):
        axs[0, j].imshow(true_color(files[s]))
        _pad_axes(axs[0, j], files[s])
        axs[0, j].set_title(f"{s} post\n{conc[s]:g} ug/L", fontsize=9)
    axs[0, 0].set_ylabel("white LED\n(for the eye)", fontsize=9)
    for i, (lab, vals, (lo_, hi_), cmap) in enumerate(rows, start=1):
        maps = _strip_maps(run, files, vals)
        for j, s in enumerate(strips):
            im = axs[i, j].imshow(maps[s], cmap=cmap, vmin=lo_, vmax=hi_)
            _pad_axes(axs[i, j], files[s])
        axs[i, 0].set_ylabel(lab, fontsize=8)
        fig.colorbar(im, ax=list(axs[i]), fraction=0.02, pad=0.01)
    fig.suptitle("Step 3i: amounts of yellow (ref C1057), orange (ref C1054) "
                 "and brown (ref C1055), A in each color's darkest channel",
                 fontsize=10)
    saved.append(("color_3i_maps", fig))
    # 4. channel removal
    fig, axs = plt.subplots(2, 1, figsize=(11, 9))
    for ax, mode in zip(axs, ("channel", "led")):
        st = rank[mode]
        n = np.arange(len(st))
        E = np.array([s_["err"] for s_ in st])
        for j, c in enumerate(COLORS):
            ax.semilogy(n, E[:, j], "o-", color=ccol[c], label=c)
        ax.set_xticks(n)
        ax.set_xticklabels(["(all)"] + [f"-{s_['removed']}" for s_ in st[1:]],
                           rotation=70, fontsize=8)
        ax.set_ylabel("per-pixel error,\nA (log scale)")
        ax.set_title(f"removing one {'channel' if mode == 'channel' else 'whole LED'}"
                     " at a time, the one that hurts the worst color least; "
                     f"last kept: {', '.join(st[-1]['kept'])}", fontsize=9)
        ax.grid(alpha=0.3, which="both")
        ax.legend(fontsize=8)
    fig.suptitle("Step 3i: which channels matter (the three colors weighted "
                 "equally)", fontsize=10)
    fig.tight_layout()
    saved.append(("color_3i_channels", fig))
    a1.close_all()
    if savefig:
        for name, f in saved:
            out = FIG / f"{name}.png"
            f.savefig(out, dpi=100)
            out.with_suffix(".txt").write_text(NOTE_3I)
            print(f"fig saved to {out}")


NOTE_3I = """\
color_3i_*.png -- step 3i, seven strips from 5 to 600 ug/L (made by
color_study.py, count_3i, fit_3i, rank_3i and show_3i)

Strips (holder H, 9-LED pre-images, 4 photos per LED; arsenic from
treatments.standard_conc): C1057 5, C1052 12.8, C1053 20.1, C1054 40,
C1056 80, C1058 160, C1055 600 ug/L.  Interior pad pixels only (8 or more
layer pixels from every edge).

A (absorbance) = -log10(post-image / the strip's own pre-image lined up),
per channel (LED . camera layer).  Bigger = darker; 0 = no change.

Reference colors: the interior average of yellow = C1057 (palest),
orange = C1054, brown = C1055 (darkest), each scaled so its darkest
channel is 1.  So every amount is in one unit: the A that color gives in
its own darkest channel.  An amount of 0.30 yellow means "as much yellow as
makes A = 0.30 in yellow's darkest channel".  gamma is an even darkening
(the same A in every channel).

Each pixel is split into gamma + the three amounts with one matrix,
weighting each channel by 1 / its noise variance.  Noise per channel comes
from the difference between each pixel and its right-hand neighbor (dye
changes little over one pixel; that difference holds camera noise and paper
texture, twice their variance).

color_3i_lists.png: each strip's average A per channel (top) and the same
scaled to largest = 1 (bottom), colored from lowest arsenic (purple) to
highest (yellow-green).  LEDs run from violet (shortest wavelength) to
photo_red (longest); gray lines separate LEDs.

color_3i_amounts.png: x axis, standard_conc, log scale.  Top three panels:
each color's amount per strip (median over interior pixels, bars from the
5th to the 95th percentile, i.e. the spread over the pad, not an error of
the median).  Bottom: the leftover, root mean square over the channels of
what the fit cannot describe, A (camera noise about 0.004 A, paper
texture 0.006-0.008 A).

color_3i_maps.png: columns = strips; rows = a plain white-LED picture (for
the eye only), yellow, orange, brown (A, 0-0.8), gamma (A, -0.05 to
+0.05), leftover (A, 0-0.03).

color_3i_channels.png: how the per-pixel error of each amount (A, log
scale) grows as channels are removed.  Each step removes the channel (top)
or the whole LED (bottom) whose loss raises the WORST of the three colors'
errors the least.  The error comes from the neighbor noise carried through
the matrix (it includes noise shared between channels, such as texture
seen by all four layers of one LED).  Per pixel: a pad average over about
900 pixels is far less noisy, but texture is not fully independent from
pixel to pixel.
"""

ABOUT_3I = {
    "what": "Step 3i: color_study.count_3i, fit_3i, rank_3i on C1057, "
            "C1052, C1053, C1054, C1056, C1058, C1055.",
    "A": "-log10(post / own pre-image lined up), bigger = darker",
    "amounts": "A in each color's darkest channel (reference lists scaled "
               "to max 1); refs yellow C1057, orange C1054, brown C1055",
    "count": "spread (noise units squared), leftover after k directions "
             "(noise units, 1 = camera noise), loo = strip against the "
             "other six strips' directions",
    "noise_A": "per-pixel noise per channel from right-neighbor "
               "differences, A",
    "err_full": "per-pixel error of gamma, yellow, orange, brown with "
                "all channels, A",
    "rank": "backward removal steps: removed, kept, err (yellow, orange, "
            "brown per-pixel error, A), worst",
}


# --- Step 3j: is the blue-end ceiling a reflected-light floor? -----------
#
# Thought experiment.  Of the light the pad returns, a fraction g (relative
# to the dry pad) comes back without ever passing dye: glare off the
# surface, stray light in the optics, or undyed fibers inside a pixel.
# Then post / pre = r = g + (1 - g) * T, where T is what the dye lets
# through, and the dye's own absorbance is
#     A' = -log10((r - g) / (1 - g)).
# With g = 0 this is the usual A.  As T -> 0, r -> g, so A stops near
# -log10(g): a ceiling.  One g for every channel and strip.

#: Floors tried, as a fraction of the dry pad's light.  The darkest 1% of
#: C1055's violet pixels return 0.145, so g must stay below that.
FLOORS_3J = (0.0, 0.04, 0.08, 0.10, 0.12, 0.13, 0.135, 0.14)
#: Reference choices compared on the pad averages: (yellow, brown); orange
#: is always C1054.
CHOICES_3J = (("C1057", "C1055"), ("C1057", "C1058"),
              ("C1052", "C1055"), ("C1052", "C1058"))
#: Channels shown in the inside-strip table, violet to photo_red.
SHOW_3J = ("violet.B", "blue.B", "cyan.Gr", "green.Gr", "amber.R",
           "red_orange.R", "red.Gr", "photo_red.R")


def floor_A(X, g):
    """
    A' = -log10((r - g) / (1 - g)), r = 10^-X: the dye's absorbance once a
    floor g of undyed light is taken out.  NaN where r <= g.
    """
    r = 10.0 ** -X
    with np.errstate(invalid="ignore", divide="ignore"):
        return -np.log10((r - g) / (1 - g))


def floor_scan_3j(files=None, floors=FLOORS_3J):
    """
    The 3i fit (refs yellow C1057, orange C1054, brown C1055, plus an even
    darkening gamma) redone on A' for each floor g.

    Weighting.  The floor stretches dark values: a pixel's A' noise is its
    A noise times r / (r - g), which differs from pixel to pixel, so each
    pixel gets its own weights 1 / (sigma_k r_k / (r_k - g))^2, sigma_k
    from `neighbor_noise`.  Pixels with r < 1.02 g in any channel are
    dropped (counted).

    Returns:
        list, one dict per floor: g; peak (color -> reference A' in its
        darkest channel); strips (sample -> conc, dropped, amounts (gamma,
        yellow, orange, brown medians, A' in each color's darkest channel),
        leftover (median per-pixel rms of the noise-scaled misfit, noise
        units, 1 = noise only), err (median per-pixel error of gamma,
        yellow, orange, brown)).
    """
    files = files or FILES_3I
    _, _, d = data_3f(files)
    X, smp = d["X"], d["sample"]
    C, _ = neighbor_noise(files)
    sig = np.sqrt(np.diag(C))
    r = 10.0 ** -X
    conc = conc_3i(files)
    out = []
    for g in floors:
        ok = (r > g * 1.02 + 1e-12).all(1)
        Ap, fac = floor_A(X, g), r / (r - g)
        raw = {c: Ap[ok & (smp == REFS_3I[c])].mean(0) for c in COLORS}
        S = np.column_stack([np.ones(X.shape[1])]
                            + [raw[c] / raw[c].max() for c in COLORS])
        strips = {}
        for s in files:
            sel = ok & (smp == s)
            x, f = Ap[sel], fac[sel]
            sp = sig * f
            w = 1 / sp ** 2
            G = np.einsum("pk,ki,kj->pij", w, S, S)
            M = np.linalg.solve(G, np.einsum("ki,pk->pik", S, w))
            a = np.einsum("pik,pk->pi", M, x)
            left = np.sqrt((((x - a @ S.T) / sp) ** 2).mean(1))
            Cp = C[None] * f[:, :, None] * f[:, None, :]
            err = np.sqrt(np.einsum("pik,pkl,pil->pi", M, Cp, M))
            strips[s] = dict(conc=conc[s],
                             dropped=int((smp == s).sum() - sel.sum()),
                             amounts=np.median(a, 0).tolist(),
                             leftover=float(np.median(left)),
                             err=np.median(err, 0).tolist())
        out.append(dict(g=g, peak={c: float(raw[c].max()) for c in COLORS},
                        strips=strips))
    return out


def strip_fits_3j(files=None, choices=CHOICES_3J):
    """
    Each strip's interior average list of A fitted with each choice of
    references, weighted by 1 / neighbor noise squared.  Averaging over a
    pad's ~900 pixels takes the per-pixel noise down far enough that a
    misfit of a few thousandths of A shows; the whole-strip error from the
    flat field and pre-image (3h) is about 0.002-0.004 A.

    Returns:
        list, one dict per choice: yellow, brown (reference strips; orange
        is C1054), strips (sample -> amounts (gamma, yellow, orange,
        brown), leftover rms over channels, A).
    """
    files = files or FILES_3I
    _, _, d = data_3f(files)
    X, smp = d["X"], d["sample"]
    C, _ = neighbor_noise(files)
    L = {s: X[smp == s].mean(0) for s in files}
    out = []
    for y, b in choices:
        S = np.column_stack([np.ones(X.shape[1])] + [
            L[k] / L[k].max() for k in (y, REFS_3I["orange"], b)])
        M, _ = _wfit(S, C)
        strips = {}
        for s in files:
            a = M @ L[s]
            strips[s] = dict(amounts=a.tolist(), leftover=float(
                np.sqrt(((L[s] - S @ a) ** 2).mean())))
        out.append(dict(yellow=y, brown=b, strips=strips))
    return out


def inside_strip_3j(files=None, strips=("C1054", "C1056", "C1058", "C1055"),
                    show=SHOW_3J):
    """
    Inside one strip, which channels darken together?  The interior pixels
    are split into thirds by their photo_red.R A (the channel farthest from
    the ceiling), and the mean A of each third is listed per channel.  If
    the extra dye in the darker pixels were more of the strip's own color,
    every channel would rise in proportion to the strip's own list.

    Caution (found in 3k): sorting by one noisy channel makes that channel
    (and channels whose noise is shared with it) look as if it rose more
    than it did.  `thirds_3k` sorts by the average over all channels.

    Returns:
        dict sample -> channel -> [low, middle, high third mean A].
    """
    files = files or FILES_3I
    keep, _, d = data_3f(files)
    names = [a1.cell_name(c) for c in keep]
    ix = [names.index(c) for c in show]
    pr = names.index("photo_red.R")
    out = {}
    for s in strips:
        x = d["X"][d["sample"] == s]
        third = np.digitize(x[:, pr], np.quantile(x[:, pr], [1 / 3, 2 / 3]))
        out[s] = {c: [float(x[third == k, i].mean()) for k in range(3)]
                  for c, i in zip(show, ix)}
    return out


def summarize_3j(scan, fits, inside):
    """Print the 3j tables."""
    print("Step 3j: reflected-light floor g; A' = -log10((r - g) / (1 - g))")
    print("  per-pixel fit, refs yellow C1057 / orange C1054 / brown C1055: "
          "median gamma, yellow, orange, brown; leftover (noise units)")
    for row in scan:
        print(f"  g = {row['g']:.3f}  (peaks " + ", ".join(
            f"{c} {v:.2f}" for c, v in row["peak"].items()) + ")")
        for s, r in row["strips"].items():
            print(f"    {s} {r['conc']:>5g}  " + " ".join(
                f"{v:+.3f}" for v in r["amounts"])
                + f"  left {r['leftover']:.2f}"
                + (f"  ({r['dropped']} px dropped)" if r["dropped"] else ""))
    print("\n  pad averages, orange = C1054: amounts gamma, yellow, orange, "
          "brown; leftover rms A x 1000")
    for f in fits:
        print(f"  yellow {f['yellow']}, brown {f['brown']}")
        for s, r in f["strips"].items():
            print(f"    {s}  " + " ".join(f"{v:+.3f}" for v in r["amounts"])
                  + f"   {r['leftover'] * 1000:5.1f}")
    print("\n  inside each strip, pixels in thirds by photo_red.R: mean A "
          "low / middle / high")
    for s, rows in inside.items():
        print(f"  {s}")
        for c, v in rows.items():
            print(f"    {c:13s} " + " ".join(f"{x:.3f}" for x in v))


ABOUT_3J = {
    "what": "Step 3j: color_study.floor_scan_3j, strip_fits_3j, "
            "inside_strip_3j on the seven 3i strips.",
    "A'": "-log10((r - g) / (1 - g)), r = post / own pre-image lined up; "
          "g = floor of undyed light, fraction of the dry pad; g = 0 is A",
    "scan": "per floor g: peak (reference A' in its darkest channel); per "
            "strip: amounts = median gamma, yellow, orange, brown (A' in "
            "each color's darkest channel, refs C1057/C1054/C1055); "
            "leftover = median per-pixel rms misfit, noise units; err = "
            "median per-pixel error of the four amounts; dropped = pixels "
            "with r < 1.02 g",
    "fits": "pad-average lists fitted per reference choice (orange always "
            "C1054): amounts gamma, yellow, orange, brown; leftover rms over "
            "channels, A",
    "inside": "per strip and channel: mean A of the interior pixels in the "
              "low, middle, high third of photo_red.R A",
}


# --- Step 3k: Bill's three hypotheses, and two new ways to draw colors ----
#
# Questions (Bill, 2026-11-19):
#   H1  Is C1052 the yellow of C1057 plus a faint orange-tinged disc?
#   H2  Is C1058 the brown of C1055 plus orange?
#   H3  Is C1055 a brown that is more opaque at the fiber surface, so less
#       light is lost deeper in the paper and it looks lighter?
# Tools:
#   - The darkest and lightest third of each strip's interior pixels, sorted
#     by each pixel's average A over all channels.  (3j sorted by
#     photo_red.R alone; a noisy channel used for sorting also shows its own
#     noise as a difference, so that sort was biased toward photo_red.)
#   - The paper ring just outside each pad: no dye there, so its A shows
#     any exposure mismatch between the post- and pre-image.
#   - Pad-average fits as in 3j.

#: One display color per LED, for the sorted-pixel figure.
LED_HUE = {"violet": "#7f00ff", "royal_blue": "#2030d0", "blue": "#0080ff",
           "cyan": "#00b0c0", "green": "#20a020", "amber": "#e0a000",
           "red_orange": "#ff5000", "red": "#c00000",
           "photo_red": "#600000"}
#: Channels that stand in for the eye's red, green and blue when a strip's
#: line color is estimated (`line_color`).
EYE_3K = {"R": ("amber.R", "red_orange.R"), "G": ("green.Gb", "green.Gr"),
          "B": ("royal_blue.B", "blue.B")}
#: Ring outside the pad used for the exposure-mismatch check: from RING_3K[0]
#: to RING_3K[1] layer px outside the nearest pad edge.
RING_3K = (3, 8)
#: A channel is drawn in the sorted-pixel figure if the strip's median A in
#: it is at least SIG_3K times its per-pixel noise.
SIG_3K = 3.0


def line_color(lst, names, eye=EYE_3K):
    """
    A display color for a list of A, roughly what the eye would call the
    dye's color.  The eye's red, green and blue are stood in for by `eye`'s
    channels (mean A of each group; default EYE_3K).  The three are scaled so the largest
    is 0.9, then turned back into light, 10^-A, so pale and dark strips get
    equally strong colors: the color shows the hue only, not the darkness.

    Example: C1054 (orange) has A about 0.04, 0.34, 0.59 for red, green,
    blue; scaled 0.06, 0.52, 0.90; light 0.87, 0.30, 0.13: red-orange.
    """
    rgb = np.array([np.mean([lst[names.index(c)] for c in eye[k]])
                    for k in "RGB"])
    rgb = np.clip(rgb, 0, None)
    if rgb.max() <= 0:
        return (0.5, 0.5, 0.5)
    return tuple(10.0 ** -(0.9 * rgb / rgb.max()))


def thirds_3k(X):
    """
    The darkest and the lightest third of a strip's pixels, sorted by each
    pixel's average A over all channels (averaging 22 channels keeps any one
    channel's noise from steering the sort).

    Args:
        X: array (pixels, channels), A.

    Returns:
        (dark, light): bool arrays (pixels,).
    """
    t = X.mean(1)
    lo, hi = np.quantile(t, [1 / 3, 2 / 3])
    return t > hi, t < lo


def _fit_list(x, cols, C):
    """
    Fit one list x (channels,) as a sum of the columns `cols`, weighted by
    1 / noise variance (`_wfit`).

    Returns:
        (amounts list, leftover list per channel, leftover rms A).
    """
    M, _ = _wfit(np.column_stack(cols), C)
    a = M @ x
    res = x - np.column_stack(cols) @ a
    return a.tolist(), res.tolist(), float(np.sqrt((res ** 2).mean()))


def regions_3k(files=None):
    """
    Each strip's darkest and lightest third (`thirds_3k`).

    Returns:
        dict sample -> dark, light (mean A per channel of each third),
        mean (whole interior), ratio ((dark - light) / mean, per channel; the
        same value in every channel means the darker pixels hold more of
        the strip's own color, nothing else; NaN where |mean| < 0.02 A).
    """
    files = files or FILES_3I
    _, _, d = data_3f(files)
    out = {}
    for s in files:
        x = d["X"][d["sample"] == s]
        dk, lt = thirds_3k(x)
        m = x.mean(0)
        diff = x[dk].mean(0) - x[lt].mean(0)
        ratio = np.where(np.abs(m) >= 0.02, diff / np.where(m == 0, 1, m),
                         np.nan)
        out[s] = dict(dark=x[dk].mean(0).tolist(),
                      light=x[lt].mean(0).tolist(), mean=m.tolist(),
                      ratio=ratio.tolist())
    return out


def ring_3k(files=None, ring=RING_3K):
    """
    Median A per channel on the paper ring just outside each pad
    (ring[0] to ring[1] layer px outside the nearest edge), beside the
    interior median.  No dye reaches the ring, so its A should be near 0;
    an even A there in every channel would mean the post-image is darker
    or lighter overall than its pre-image.

    Returns:
        dict sample -> interior, ring (median A per channel), n_ring.
    """
    files = files or FILES_3I
    keep, _, _ = data_3f(files)
    out = {}
    for s, f in files.items():
        pre = cs.pre_source(f)
        zone, _, dist = ws.zones_of(f, "")
        near = np.stack([dist[e] for e in ws.EDGES]).min(0)
        band = (near < -ring[0]) & (near >= -ring[1])
        inner, outer = [], []
        for cell in keep:
            fpost = sr.frame(f, cell, "")
            fpre = sr.frame(pre, cell, a1.PRE)
            Rpost = np.array(fpost["R"], float)
            on = ws._carry(pre, a1.PRE, f, "", np.array(fpre["R"], float),
                           Rpost.shape)
            with np.errstate(invalid="ignore", divide="ignore"):
                A = -np.log10(Rpost / on)
            ok = np.isfinite(A)
            inner.append(float(np.median(A[zone["interior"] & ok])))
            outer.append(float(np.median(A[band & ok])))
        a1.close_all()
        out[s] = dict(interior=inner, ring=outer, n_ring=int(band.sum()))
    return out


def hypotheses_3k(regions, files=None):
    """
    Tests of H1-H3 on pad averages, weighted by neighbor noise.

    Ratios are NaN where the denominator is under 0.02 A.
    H1: C1052's dark third / light third per channel (same in every
        channel = the disc is just more of the same color); C1052's light
        third / C1057 per channel; the light third fitted with C1057's
        yellow alone and with C1057's yellow + C1054's orange (+ an even
        darkening).
    C1057 split: C1057 = a x C1052, a fitted on all channels except violet
        and royal_blue; the remainder per channel.
    H2: C1058 fitted with C1055's brown + C1054's orange, without and with
        an even darkening.
    H3: C1055 / C1058 per channel; C1055 fitted as a x C1058 + an even
        darkening; and C1055's dark-minus-light ratio per channel (from
        `regions_3k`).

    Returns:
        dict of the above; amounts in A in each reference's darkest channel
        (each reference list is scaled to largest = 1), leftover rms in A.
    """
    files = files or FILES_3I
    keep, _, d = data_3f(files)
    names = [a1.cell_name(c) for c in keep]
    C, _ = neighbor_noise(files)
    L = {s: d["X"][d["sample"] == s].mean(0) for s in files}
    N = {s: L[s] / L[s].max() for s in files}
    one = np.ones(len(keep))
    r52 = regions["C1052"]
    dark52, light52 = np.array(r52["dark"]), np.array(r52["light"])

    def fits(x, sets):
        return {lab: dict(zip(("amounts", "leftover", "rms"),
                              _fit_list(x, cols, C)))
                for lab, cols in sets.items()}

    def ratio(a, b):                      # NaN where |b| < 0.02 A
        return np.where(np.abs(b) >= 0.02, a / np.where(b == 0, 1, b),
                        np.nan).tolist()

    h1 = dict(dark_over_light=ratio(dark52, light52),
              light_over_c1057=ratio(light52, L["C1057"]),
              fits=fits(light52, {"yellow C1057": [one, N["C1057"]],
                                  "yellow C1057 + orange C1054":
                                      [one, N["C1057"], N["C1054"]]}))
    m = np.array([not n.startswith(("violet", "royal_blue")) for n in names])
    w = 1 / np.diag(C)
    a = float((w[m] * L["C1052"][m] * L["C1057"][m]).sum()
              / (w[m] * L["C1052"][m] ** 2).sum())
    split = dict(a=a, remainder=(L["C1057"] - a * L["C1052"]).tolist())
    h2 = fits(L["C1058"], {"brown C1055 + orange C1054":
                               [N["C1055"], N["C1054"]],
                           "even + brown C1055 + orange C1054":
                               [one, N["C1055"], N["C1054"]]})
    h3 = dict(c1055_over_c1058=ratio(L["C1055"], L["C1058"]),
              fits=fits(L["C1055"], {"even + C1058": [one, L["C1058"]]}),
              inside_c1055_ratio=regions["C1055"]["ratio"])
    return dict(channels=names, h1=h1, c1057_split=split, h2=h2, h3=h3)


def summarize_3k(hyp, regions, ring):
    """Print the 3k tables."""
    names = hyp["channels"]
    show = [names.index(c) for c in SHOW_3J]
    head = " ".join(f"{c.split('.')[0][:7]:>7s}" for c in SHOW_3J)
    f3 = lambda v: " ".join(f"{v[i]:7.3f}" for i in show)
    f2 = lambda v: " ".join(f"{v[i]:7.2f}" for i in show)
    print("Step 3k: Bill's hypotheses.  A = -log10(post / own pre-image), "
          "bigger = darker")
    print(f"  channels shown:  {head}  ({', '.join(SHOW_3J)})")
    print("\n  inside each strip: (darkest third - lightest third) / strip "
          "mean, by channel\n  (the same in every channel = one color "
          "varying in amount; nan = strip mean under 0.02 A)")
    for s, r in regions.items():
        print(f"    {s}  {f2(r['ratio'])}")
    h1 = hyp["h1"]
    print("\n  H1, C1052 disc (darkest third) / rest (lightest third):     "
          + f2(h1["dark_over_light"]))
    print("      C1052 lightest third / C1057:                        "
          + f2(h1["light_over_c1057"]))
    for lab, r in h1["fits"].items():
        print(f"      C1052 lightest third as {lab}: amounts "
              + " ".join(f"{v:+.3f}" for v in r["amounts"])
              + f"; leftover rms {r['rms'] * 1000:.1f} mA")
    sp = hyp["c1057_split"]
    print(f"\n  C1057 = {sp['a']:.3f} x C1052 + remainder:  "
          + f3(sp["remainder"]))
    print("\n  H2, C1058 as")
    for lab, r in hyp["h2"].items():
        print(f"      {lab}: amounts "
              + " ".join(f"{v:+.3f}" for v in r["amounts"])
              + f"; leftover rms {r['rms'] * 1000:.1f} mA; by channel "
              + " ".join(f"{r['leftover'][i] * 1000:+.0f}" for i in show))
    h3 = hyp["h3"]
    print("\n  H3, C1055 / C1058:            " + f2(h3["c1055_over_c1058"]))
    print("      inside C1055 ratio:       " + f2(h3["inside_c1055_ratio"]))
    for lab, r in h3["fits"].items():
        print(f"      C1055 as {lab}: amounts "
              + " ".join(f"{v:+.3f}" for v in r["amounts"])
              + f"; leftover rms {r['rms'] * 1000:.1f} mA")
    print(f"\n  paper ring {RING_3K[0]}-{RING_3K[1]} px outside the pad, "
          "median A (interior median in brackets)")
    for s, r in ring.items():
        print(f"    {s}  " + " ".join(
            f"{r['ring'][i]:+.3f}({r['interior'][i]:.2f})" for i in show))


def signature_order(rank, names):
    """
    Channel order for the 'significance' version of the signature figure:
    the reverse of 3i's backward removal (`rank_3i`, channel by channel), so
    the channel kept longest comes first and the first one removed comes
    last.

    Returns:
        list of indices into `names`.
    """
    st = rank["channel"]
    order = list(st[-1]["kept"]) + [s["removed"] for s in st[1:]][::-1]
    return [names.index(c) for c in order]


def show_3k(regions, fit, rank, files=None, savefig=True):
    """
    Step 3k figures (each with NOTE_3K beside it as .txt):
      fig/color_3k_signature_wavelength.png: each strip's mean A per
          channel, a line per strip, channels in LED order (short to long
          wavelength); A and A scaled to largest = 1.
      fig/color_3k_signature_rank.png: the same, channels in order of
          importance (`signature_order`).
      fig/color_3k_regions.png: per strip, a map of its darkest and
          lightest thirds, and the two thirds' lines.
      fig/color_3k_sorted.png: per strip, each LED's pixels sorted darkest
          first (one layer per LED, those above SIG_3K x noise).
    """
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    files = files or FILES_3I
    FIG.mkdir(exist_ok=True)
    keep, _, d = data_3f(files)
    names = [a1.cell_name(c) for c in keep]
    conc = conc_3i(files)
    strips = list(files)
    noise = np.array(fit["noise_A"])
    col = {s: line_color(regions[s]["mean"], names) for s in strips}
    saved = []
    # 1-2. signatures, two channel orders
    for tag, order in (("wavelength", list(range(len(names)))),
                       ("rank", signature_order(rank, names))):
        fig, axs = plt.subplots(2, 1, figsize=(11, 7.5), sharex=True)
        x = np.arange(len(order))
        for s in strips:
            v = np.array(regions[s]["mean"])[order]
            axs[0].plot(x, v, "o-", ms=4, lw=2, color=col[s],
                        label=f"{s} {conc[s]:g} ug/L")
            axs[1].plot(x, v / v.max(), "o-", ms=4, lw=2, color=col[s])
        axs[0].plot(x, noise[order], ":", color="gray",
                    label="per-pixel noise")
        for ax in axs:
            if tag == "wavelength":
                for j in range(1, len(order)):
                    if names[order[j]].split(".")[0] != \
                            names[order[j - 1]].split(".")[0]:
                        ax.axvline(j - 0.5, color="gray", lw=0.5)
            ax.grid(alpha=0.3)
        axs[0].legend(fontsize=8)
        axs[0].set_ylabel("A, interior mean\n(bigger = darker)")
        axs[1].set_ylabel("A scaled to\nlargest = 1")
        axs[1].set_xticks(x)
        axs[1].set_xticklabels([names[i] for i in order], rotation=70,
                               fontsize=8)
        how = ("LED order, short to long wavelength" if tag == "wavelength"
               else "most important first (3i backward removal, reversed)")
        fig.suptitle(f"Step 3k: color signature of each strip, post vs own "
                     f"pre-image, A per channel; channels in {how}",
                     fontsize=10)
        fig.tight_layout()
        saved.append((f"color_3k_signature_{tag}", fig))
    # 3. darkest and lightest thirds
    fig, axs = plt.subplots(len(strips), 3, figsize=(13, 2.3 * len(strips)),
                            gridspec_kw=dict(width_ratios=[1, 4, 4]),
                            squeeze=False)
    x = np.arange(len(names))
    cmap = ListedColormap(["#d0d0d0", "#606060"])
    for i, s in enumerate(strips):
        sel = d["sample"] == s
        dk, lt = thirds_3k(d["X"][sel])
        lab = np.full(sel.sum(), np.nan)
        lab[lt], lab[dk] = 0, 1
        where = [w for w in d["where"] if w[0] == s][0]
        img = np.full(a1.pad_of(files[s], "").mask(0).shape, np.nan)
        img[where[1], where[2]] = lab
        axs[i, 0].imshow(img, cmap=cmap, vmin=0, vmax=1)
        _pad_axes(axs[i, 0], files[s])
        axs[i, 0].set_ylabel(f"{s}\n{conc[s]:g} ug/L", fontsize=9)
        r = regions[s]
        for key, ls in (("dark", "-"), ("light", "--")):
            v = np.array(r[key])
            axs[i, 1].plot(x, v, ls, marker="o", ms=3, color=col[s],
                           label=f"{key}est third")
            axs[i, 2].plot(x, v / v.max(), ls, marker="o", ms=3,
                           color=col[s])
        for ax in axs[i, 1:]:
            ax.grid(alpha=0.3)
            ax.set_xticks(x)
            ax.set_xticklabels(names if i == len(strips) - 1 else [],
                               rotation=70, fontsize=7)
        axs[i, 1].legend(fontsize=7)
    axs[0, 0].set_title("dark gray = darkest\nthird, light = lightest",
                        fontsize=8)
    axs[0, 1].set_title("A per channel (bigger = darker)", fontsize=9)
    axs[0, 2].set_title("A scaled to largest = 1 (the lines lie on each "
                        "other if the two thirds have one color)", fontsize=9)
    fig.suptitle("Step 3k: darkest and lightest third of each strip, sorted "
                 "by each pixel's average A over all channels", fontsize=10)
    fig.tight_layout()
    saved.append(("color_3k_regions", fig))
    # 4. sorted pixels, one strip per panel
    one = one_layer_per_led(keep, noise)
    fig, axs = plt.subplots(2, len(strips), figsize=(2.6 * len(strips), 7),
                            sharex=True, squeeze=False)
    for j, s in enumerate(strips):
        x_s = d["X"][d["sample"] == s]
        frac = (np.arange(len(x_s)) + 0.5) / len(x_s)
        for c in one:
            k = keep.index(c)
            v = np.sort(x_s[:, k])[::-1]
            med = np.median(v)
            if med < SIG_3K * noise[k]:
                continue
            nm = a1.cell_name(c)
            axs[0, j].plot(frac, v, color=LED_HUE[c[0]], lw=1.5, label=nm)
            axs[1, j].plot(frac, v / med, color=LED_HUE[c[0]], lw=1.5)
        axs[0, j].set_title(f"{s} post\n{conc[s]:g} ug/L", fontsize=9)
        axs[0, j].legend(fontsize=6)
        axs[1, j].set_xlabel("pixel rank, darkest\nfirst (fraction)",
                             fontsize=8)
        for ax in axs[:, j]:
            ax.grid(alpha=0.3)
    axs[0, 0].set_ylabel("A (bigger = darker)")
    axs[1, 0].set_ylabel("A / that channel's\nmedian over the strip")
    fig.suptitle("Step 3k: each strip's pixels sorted darkest first, one "
                 f"layer per LED (the least noisy), channels with median A "
                 f"at least {SIG_3K:g} x per-pixel noise", fontsize=10)
    fig.tight_layout()
    saved.append(("color_3k_sorted", fig))
    a1.close_all()
    if savefig:
        for name, f in saved:
            out = FIG / f"{name}.png"
            f.savefig(out, dpi=100)
            out.with_suffix(".txt").write_text(NOTE_3K)
            print(f"fig saved to {out}")


NOTE_3K = """\
color_3k_*.png -- step 3k, new ways to compare colors (made by
color_study.py, regions_3k, show_3k; strips as in step 3i: C1057 5,
C1052 12.8, C1053 20.1, C1054 40, C1056 80, C1058 160, C1055 600 ug/L,
treatments.standard_conc)

A (absorbance) = -log10(post-image / the strip's own pre-image lined up),
per pixel and channel.  Bigger = darker, more dye.  0 = unchanged.
A channel is one LED with one camera layer, e.g. cyan.Gr (cyan LED, the
green pixels that share a row with red ones).  Only interior pixels (8 or
more layer px from every pad edge) are used.

Line colors (signature and regions figures): each strip's color as the
eye might name it, estimated from its own A: red from amber.R and
red_orange.R, green from green.Gb and green.Gr, blue from royal_blue.B and
blue.B.  The three are scaled to the same strength for every strip, so the
color shows the hue only; how dark the strip is shows in the y values.

color_3k_signature_wavelength.png
  x: channels, LED by LED from violet (short wavelength) to photo_red
     (long), and within an LED the camera layers B, Gb, Gr, R that it
     reaches.  Thin gray lines separate LEDs.
  top y: the strip's mean A over its interior.  Dotted gray: the noise of
     one pixel in that channel (camera + paper texture, from neighboring
     pixels); a pad mean is far less noisy.
  bottom y: the same line divided by its own largest value, so lines of
     the same color lie on each other whatever the amount.

color_3k_signature_rank.png
  As above, with the channels in order of importance: step 3i removed
  channels one at a time, each time the one whose loss hurt the worst of
  yellow, orange and brown least.  Here the order is reversed: the channel
  kept longest is first.  The order depends on step 3i's references
  (yellow C1057, orange C1054, brown C1055).

color_3k_regions.png
  One row per strip.  Each strip's interior pixels are sorted by their
  average A over all 22 channels and split into thirds.
  left: map of the pad, dark gray = darkest third, light gray = lightest
     third, white = middle third.
  middle: mean A per channel of the darkest third (solid) and the lightest
     third (dashed).
  right: each of the two lines divided by its own largest value.  If the
     darker pixels just hold more of the same color, the two lines lie on
     each other.  Where they part, the darker pixels hold a different
     color mix.

color_3k_sorted.png
  One column per strip.  For each LED, the one camera layer with the
  least noise; a channel is drawn only if the strip's median A in it is at
  least 3 x its per-pixel noise.  Line colors: the LED's own color.
  x: pixel rank, darkest first, as a fraction of the strip's interior
     pixels (0 = darkest pixel, 1 = lightest).  Each channel is sorted on
     its own, so a given x is not the same pixel in every line.
  top y: A.
  bottom y: A divided by that channel's median over the strip.  If one
     color varies in amount from pixel to pixel, the lines lie on each
     other.  A channel near its ceiling (about 0.77 A) gives a flatter
     line.  Weak channels spread wider because their noise is a larger
     share of their A.
"""

ABOUT_3K = {
    "what": "Step 3k: color_study.regions_3k, ring_3k, hypotheses_3k on the "
            "seven 3i strips (Bill's hypotheses H1-H3, 2026-11-19).",
    "A": "-log10(post / own pre-image lined up), bigger = darker",
    "regions": "per strip: dark, light = mean A per channel of the darkest "
               "and lightest third of interior pixels (sorted by each "
               "pixel's mean A over all channels); mean = whole interior; "
               "ratio = (dark - light) / mean, NaN where |mean| < 0.02 A",
    "ring": f"median A per channel on the paper {RING_3K[0]}-{RING_3K[1]} "
            "layer px outside the pad, and the interior median",
    "hypotheses": "fits of pad-average lists, weighted by 1 / neighbor "
                  "noise variance; amounts in A in each reference's "
                  "darkest channel (reference lists scaled to largest = 1; "
                  "'even' = an even darkening, A); leftover per channel and "
                  "rms, A",
}


# ---------------------------------------------------------------------------
# Step 3l: C1052-C1071, ideal colors and the channels they need
# ---------------------------------------------------------------------------
#
# THE QUESTION (Bill, 2026-11-22): from C1052-C1071, can three ideal colors
# -- nominally yellow, orange and brown, for low, medium and high
# standard_conc -- be determined, and which LEDs and camera layers are
# needed to tell them apart and measure them?  A model of color against
# standard_conc is deferred.  Bill's notes: C1055 (600 ug/L) may hold an
# unknown effect of too much arsine; C1061 is a blank (distilled water, no
# arsenic) and should show no color.
# DECISIONS (Bill, 2026-11-22): work with four colors V, Y, O, B plus an
# even darkening; brown reference C1071, not C1055; C1068 (strip C1066
# exposed again, 100 ug/L in all) is read from C1068.h5, whose pre-image
# is C1066's (all 187 pre-image datasets identical); C1070 is left out
# (EXCLUDE_3L).  captures/C1054.h5 was again the abandoned partial try
# and was replaced by the full capture (C1054-a.h5) on 2026-11-22.
# STOP RULE: the colors are determined if every strip is a mix of them
# with no negative amount and a leftover near the replicate agreement
# (C1062 vs C1063, 1.5 mA with 21 channels, 1.7 mA with 28), and no color
# needs a negative A anywhere.
#
# PARTS
#   lists      each strip's mean A per channel over its interior.
#   count      how many color directions the strip lists need once an even
#              darkening is allowed: all strips; strips below the violet
#              ceiling; ceiling strips on amber..photo_red only.
#   fits       each strip fitted with sets of reference strips.
#   replicates strips with the same standard_conc compared.
#   pure       how much of each other color the reference strips would
#              have to hold for every strip to be a mix with no negative
#              amount, and whether the pure colors then stay >= 0.
#   rank       which LEDs and channels the colors need (as 3i).

#: First sample of the 3l set.
FIRST_3L = "C1052"
#: Samples never used, with the reason.  C1070 (Bill, 2026-11-22: "don't
#: use C1070"; its file is now C1070_original.h5): its pre-image shows the
#: empty holder, and its post-image is identical, all 164 layers, to
#: C1068.h5's, so it is the same measurement as C1068 (strip C1066 exposed
#: a second time).
EXCLUDE_3L = {"C1070": "same post-image as C1068; pre-image of an empty "
                       "holder; no use (Bill)"}


def treated_since_3l(first=FIRST_3L, exclude=EXCLUDE_3L):
    """
    Bill's rule (2026-11-22): every C sample from `first` on that has a row
    in the treatments table, in sample order, except `exclude`.

    Returns:
        dict sample -> file (the same name).
    """
    import sqlite3
    conn = sqlite3.connect(f"file:{cs.DB}?mode=ro", uri=True)
    try:
        rows = conn.execute("select samp_no from treatments where samp_no "
                            "like 'C%'").fetchall()
    finally:
        conn.close()
    n0 = int(first[1:])
    got = sorted(r[0] for r in rows if r[0][1:].isdigit()
                 and int(r[0][1:]) >= n0 and r[0] not in exclude)
    return {s: s for s in got}


#: The strips, sample -> file: C1052-C1069 and C1071 as of 2026-11-22
#: (C1070 has a treatments row since 2026-11-22 but is excluded).
FILES_3L = treated_since_3l()
#: The blank (distilled water, 0 ug/L): not used in any fit.
BLANK_3L = "C1061"
#: Reference strips per color; a color's list is the mean of its strips'
#: lists, scaled so its largest channel is 1 (1 unit = A of 1 in that
#: color's darkest channel, the same for every color).
REFS_3L = {"V": ("C1062", "C1063"), "Y": ("C1052",), "O": ("C1054",),
           "B": ("C1071",)}
#: Reference sets compared in `fits_3l`.
REF_SETS_3L = {
    "V Y O B, O = C1054": REFS_3L,
    "V Y O B, O = C1067": {**REFS_3L, "O": ("C1067",)},
    "Y O B (no V)": {k: v for k, v in REFS_3L.items() if k != "V"},
    "V Y O40 O80 B": {"V": REFS_3L["V"], "Y": REFS_3L["Y"],
                      "O40": ("C1054",), "O80": ("C1067",),
                      "B": REFS_3L["B"]},
}
#: A strip is 'at the ceiling' if its violet.B mean A is at least this
#: (violet stops near 0.75-0.85 A above ~150 ug/L, step 3i).
CEIL_3L = 0.70
#: How 3l reads its channels (Bill, 2026-11-22): the two green layers
#: averaged in R (layer "G", `frame_g`); a channel whose every exposure
#: clips may use one clipped on up to 3 % of the pad, those pixels left out
#: (`analysis_1.CLIP_OK_PAD`); a channel read from one photo is accepted.
OPT_3L = dict(layers=("B", "G", "R"), clip_ok=a1.CLIP_OK_PAD, one_photo=True)
#: Channels printed in the tables, one per LED.
SHOW_3L = ("violet.B", "royal_blue.B", "blue.B", "cyan.B", "green.G",
           "amber.R", "red_orange.G", "red.G", "photo_red.R")
#: Line-color channels (`line_color`).
EYE_3L = {"R": ("amber.R", "red_orange.G"), "G": ("green.G",),
          "B": ("royal_blue.B", "blue.B")}
#: A pure color may dip this far below 0 A in a channel and still count as
#: >= 0: the whole-strip error of a strip mean, 0.002-0.004 A (step 3h).
TOL_A_3L = 0.004
#: An amount counts as negative only if it is below -TOL_K_3L x the error
#: its own strip's leftover implies (`fits_3l`, 'err').
TOL_K_3L = 2.0
#: Smallest error a strip list is given, A rms: the two 4 ug/L strips
#: C1062 and C1063 differ in shape by 1.5-1.7 mA, so one strip is off by about
#: 1.6 / sqrt(2) = 1 mA.  Used where a strip's own leftover is smaller (a
#: reference strip fits itself exactly).
FLOOR_3L = 0.001
#: Groups of standard_conc (ug/L, inclusive) for the list figure.
GROUPS_3L = ((0, 5), (12.8, 20.1), (40, 40), (80, 100), (160, 600))
#: Highest number of color directions reported by `count_3l`.
KMAX_3L = 5


def strip_info_3l(files):
    """
    Sample -> dict(conc = treatments.standard_conc, ug/L; cassette = first
    word of treatments.test_equip, e.g. 'H2'; day = date of
    samples.collect_dt).
    """
    import sqlite3
    conn = sqlite3.connect(f"file:{cs.DB}?mode=ro", uri=True)
    try:
        out = {}
        for s in files:
            r = conn.execute(
                "select t.test_equip, s.collect_dt from samples s left join "
                "treatments t on t.samp_no = s.samp_no where s.samp_no = ?",
                (cs.base_sample(s),)).fetchone()
            out[s] = dict(conc=cs.concentration(s),
                          cassette=(r[0] or "?").split()[0] if r else "?",
                          day=(r[1] or "?")[:10] if r else "?")
    finally:
        conn.close()
    return out


def _order_3l(strips):
    """Strip names in order of standard_conc, then name."""
    return sorted(strips, key=lambda s: (strips[s]["conc"], s))


def lists_3l(files=None):
    """
    Each strip's mean and spread of A per channel over its interior
    pixels, and the per-pixel noise (`neighbor_noise`).

    Returns:
        dict: channels (names); dropped (channel names left out);
        dropped_why (name -> first 3 reasons, `white_channels_3f`); noise_A (per-pixel noise per channel, A);
        n_pairs; strips (sample -> conc, cassette, day, n pixels, mean and
        std of A per channel); '_C' noise covariance (A^2) and '_keep'
        channels as (led, layer), for the other 3l functions.
    """
    files = files or FILES_3L
    keep, dropped, d = data_3f(files, **OPT_3L)
    C, npairs = neighbor_noise(files, **OPT_3L)
    info = strip_info_3l(files)
    strips = {}
    for s in files:
        x = d["X"][d["sample"] == s]
        strips[s] = dict(info[s], n=int(len(x)), mean=x.mean(0).tolist(),
                         std=x.std(0).tolist())
    return dict(channels=[a1.cell_name(c) for c in keep],
                dropped=sorted(dropped),
                dropped_why={k: v[:3] for k, v in sorted(dropped.items())},
                noise_A=np.sqrt(np.diag(C)).tolist(),
                n_pairs=npairs, strips=strips, _C=C, _keep=keep)


def _dyed_3l(lists):
    """The strips in order of standard_conc, the blank left out."""
    return [s for s in _order_3l(lists["strips"]) if s != BLANK_3L]


def ref_columns_3l(lists, refs):
    """
    Reference lists as columns (channels, colors): each color's list is the
    mean of its strips' mean lists, divided by its own largest value.
    """
    cols = []
    for ss in refs.values():
        v = np.mean([lists["strips"][s]["mean"] for s in ss], 0)
        cols.append(v / v.max())
    return np.column_stack(cols)


def fits_3l(lists, refs):
    """
    Every dyed strip as an even darkening plus a mix of the reference
    colors, weighted by 1 / per-pixel noise variance (`_wfit`):
        A list = e x [1 1 ... 1] + sum over colors (amount x color list).

    Returns:
        dict: colors; refs (color -> scaled list); strips (sample -> even
        (A), amounts (A in each color's darkest channel), leftover (rms over
        channels of measured - fitted, A), err (per amount: the error the
        strip's own leftover implies, max(leftover, FLOOR_3L) x length of
        that amount's row of the matrix M, i.e. as if every channel were
        off by that much independently)); median and max leftover (A).
    """
    R = ref_columns_3l(lists, refs)
    S = np.column_stack([np.ones(len(R)), R])
    M, _ = _wfit(S, lists["_C"])
    row = np.sqrt((M ** 2).sum(1))
    out = {}
    for s in _dyed_3l(lists):
        x = np.array(lists["strips"][s]["mean"])
        a = M @ x
        rms = float(np.sqrt(((x - S @ a) ** 2).mean()))
        out[s] = dict(even=float(a[0]), amounts=a[1:].tolist(), leftover=rms,
                      err=(max(rms, FLOOR_3L) * row[1:]).tolist())
    left = [v["leftover"] for v in out.values()]
    return dict(colors=list(refs), refs={c: R[:, i].tolist()
                                         for i, c in enumerate(refs)},
                strips=out, median=float(np.median(left)),
                max=float(np.max(left)))


def count_3l(lists, kmax=KMAX_3L):
    """
    How many color directions the strip lists need, with an even darkening
    always allowed.

    Method: the lists (strips x channels) are weighted by 1 / per-pixel
    noise per channel; the even direction is projected out; the rest is
    split into directions by a singular value decomposition, through zero
    (A = 0 means no dye), largest spread first.  For k = 0..kmax, each
    strip's leftover after the even darkening and the first k directions is
    reported, A.  Three runs: all dyed strips, all channels; strips below
    the ceiling (violet.B < CEIL_3L); strips at the ceiling on amber..
    photo_red only.

    Returns:
        dict run name -> dict(strips, n_channels, spread (singular values,
        weighted), leftover (sample -> list over k of rms A)).
    """
    names = lists["channels"]
    w0 = 1 / np.sqrt(np.diag(lists["_C"]))
    dyed = _dyed_3l(lists)
    iv = names.index("violet.B")
    low = [s for s in dyed if lists["strips"][s]["mean"][iv] < CEIL_3L]
    high = [s for s in dyed if s not in low]
    red = [i for i, n in enumerate(names) if n.split(".")[0] in
           ("amber", "red_orange", "red", "photo_red")]
    every = list(range(len(names)))
    runs = {"all strips, all channels": (dyed, every),
            f"below the ceiling (violet.B < {CEIL_3L:g} A)": (low, every),
            "at the ceiling, amber..photo_red only": (high, red)}
    out = {}
    for lab, (ss, ch) in runs.items():
        L = np.array([np.array(lists["strips"][s]["mean"])[ch] for s in ss])
        w = w0[ch]
        q = w / np.linalg.norm(w)                  # even direction, weighted
        Lw = L * w
        Lr = Lw - np.outer(Lw @ q, q)
        _, sv, Vt = np.linalg.svd(Lr, full_matrices=False)
        left = {}
        for i, s in enumerate(ss):
            row = []
            for k in range(min(kmax, len(sv)) + 1):
                B = np.column_stack([np.ones(len(ch))] +
                                    [Vt[j] / w for j in range(k)])
                c = np.linalg.lstsq(B * w[:, None], Lw[i], rcond=None)[0]
                row.append(float(np.sqrt(((L[i] - B @ c) ** 2).mean())))
            left[s] = row
        out[lab] = dict(strips=ss, n_channels=len(ch),
                        spread=sv[:kmax + 1].tolist(), leftover=left)
    return out


def replicates_3l(lists):
    """
    Strips with the same standard_conc compared pair by pair: the second
    strip's list fitted as k x the first's + an even darkening e (weighted
    as `fits_3l`).  A leftover near 0 means the same color shape (k and e
    may still differ).

    Returns:
        list of dict(a, b, conc, cassettes, k, e (A), leftover (rms, A)).
    """
    w = 1 / np.sqrt(np.diag(lists["_C"]))
    st = lists["strips"]
    by = {}
    for s in _dyed_3l(lists):
        by.setdefault(st[s]["conc"], []).append(s)
    rows = []
    for conc, ss in by.items():
        for i, a in enumerate(ss):
            for b in ss[i + 1:]:
                xa, xb = np.array(st[a]["mean"]), np.array(st[b]["mean"])
                B = np.column_stack([xa, np.ones_like(xa)])
                c = np.linalg.lstsq(B * w[:, None], xb * w, rcond=None)[0]
                rows.append(dict(a=a, b=b, conc=conc,
                                 cassettes=f"{st[a]['cassette']}/"
                                           f"{st[b]['cassette']}",
                                 k=float(c[0]), e=float(c[1]),
                                 leftover=float(np.sqrt(
                                     ((xb - B @ c) ** 2).mean()))))
    return rows


def pure_3l(lists, fit):
    """
    Could the reference strips be impure, and if so, are there pure colors
    that make every strip a mix with no negative amount?

    Model: each reference list R_c is its pure color P_c plus some of the
    other pure colors: R_c = P_c + sum over d of t[d, c] x P_d, t >= 0.  In
    matrix form R = P (I + T).  A strip's amounts of the pure colors are
    then a' = (I + T) a, where a are its amounts of the references
    (`fits_3l`); the fit itself does not change.  The least impurity that
    makes every a' >= -TOL_K_3L x err is found by linear programming
    (minimize the sum of t; scipy.optimize.linprog).  The pure colors are
    then P = R (I + T)^-1; a channel below -TOL_A_3L A means the pure color
    would have to make the paper lighter there, which no dye can.

    Returns:
        dict: ok (the program found T); t (pure color d -> reference c ->
        t[d, c]); pure (color -> its pure list scaled to largest = 1);
        pure_min (color -> its most negative entry before scaling, A per
        unit of reference); physical (all pure_min >= -TOL_A_3L); amounts
        (sample -> a', unscaled); worst (most negative a' + its tolerance).
    """
    from scipy.optimize import linprog
    cols = fit["colors"]
    n = len(cols)
    R = np.column_stack([fit["refs"][c] for c in cols])
    ss = list(fit["strips"])
    A = np.array([fit["strips"][s]["amounts"] for s in ss])
    tol = TOL_K_3L * np.array([fit["strips"][s]["err"] for s in ss])
    pairs = [(dd, c) for c in range(n) for dd in range(n) if dd != c]
    # a'_d = a_d + sum_c t[d, c] a_c >= -tol_d  ->  -sum_c t[d,c] a_c <= a_d + tol_d
    rows, rhs = [], []
    for i in range(len(ss)):
        for dd in range(n):
            r = np.zeros(len(pairs))
            for j, (d2, c) in enumerate(pairs):
                if d2 == dd:
                    r[j] = -A[i, c]
            rows.append(r)
            rhs.append(A[i, dd] + tol[i, dd])
    lp = linprog(np.ones(len(pairs)), A_ub=np.array(rows), b_ub=np.array(rhs),
                 bounds=[(0, None)] * len(pairs))
    T = np.zeros((n, n))
    if lp.status == 0:
        for j, (dd, c) in enumerate(pairs):
            T[dd, c] = lp.x[j]
    G = np.eye(n) + T
    P = R @ np.linalg.inv(G)
    Ap = A @ G.T
    pmin = {c: float(P[:, i].min()) for i, c in enumerate(cols)}
    return dict(ok=bool(lp.status == 0),
                t={cols[dd]: {cols[c]: float(T[dd, c]) for c in range(n)}
                   for dd in range(n)},
                pure={c: (P[:, i] / P[:, i].max()).tolist()
                      for i, c in enumerate(cols)},
                pure_min=pmin,
                physical=bool(min(pmin.values()) >= -TOL_A_3L),
                amounts={s: Ap[i].tolist() for i, s in enumerate(ss)},
                worst=float((Ap + tol).min()))


def rank_3l(lists, refs):
    """`rank_3i` (backward removal, colors weighted equally) for `refs`."""
    S = np.column_stack([np.ones(len(lists["channels"])),
                         ref_columns_3l(lists, refs)])
    return rank_3i(dict(_fit=dict(S=S, C=lists["_C"], keep=lists["_keep"])))


def study_3l(files=None):
    """
    All of step 3l.

    Returns:
        dict: lists, count, fits (reference-set name -> `fits_3l`),
        replicates, pure (`pure_3l` on the V Y O B set with O = C1054 and
        with O = C1067), rank (same two sets plus 'Y O B (no V)').
    """
    lists = lists_3l(files)
    fits = {lab: fits_3l(lists, refs) for lab, refs in REF_SETS_3L.items()}
    four = [lab for lab in REF_SETS_3L if lab.startswith("V Y O B")]
    return dict(lists=lists, count=count_3l(lists), fits=fits,
                replicates=replicates_3l(lists),
                pure={lab: pure_3l(lists, fits[lab]) for lab in four},
                rank={lab: rank_3l(lists, REF_SETS_3L[lab])
                      for lab in four + ["Y O B (no V)"]})


def json_3l(res):
    """`study_3l`'s result without the arrays meant only for this run."""
    lists = {k: v for k, v in res["lists"].items() if not k.startswith("_")}
    return dict(res, lists=lists)


def summarize_3l(res):
    """Print the 3l tables."""
    L = res["lists"]
    names, st = L["channels"], L["strips"]
    ix = [names.index(c) for c in SHOW_3L]
    head = " ".join(f"{c.split('.')[0][:7]:>7s}" for c in SHOW_3L)
    mA = lambda v: f"{1000 * v:5.1f}"
    print("Step 3l: C1052-C1071.  A = -log10(post / pre-image lined up), "
          "interior mean, bigger = darker; mA = 0.001 A")
    print(f"  {len(names)} channels; dropped: {', '.join(L['dropped'])}")
    print(f"\n  strip  ug/L cass day         n   {head}")
    for s in _order_3l(st):
        r = st[s]
        print(f"  {s} {r['conc']:5g} {r['cassette']:4} {r['day']} {r['n']:4d}  "
              + " ".join(f"{r['mean'][i]:7.3f}" for i in ix))
    print("\n  pixel-to-pixel spread (std over the interior, A):")
    for s in _order_3l(st):
        print(f"  {s} {st[s]['conc']:5g}                     "
              + " ".join(f"{st[s]['std'][i]:7.3f}" for i in ix))
    print("\n  COUNT: leftover (rms over channels, mA) after an even "
          "darkening + k directions")
    for lab, r in res["count"].items():
        ks = len(next(iter(r["leftover"].values())))
        print(f"   {lab}: {len(r['strips'])} strips, {r['n_channels']} "
              "channels; spread " + ", ".join(f"{v:.1f}" for v in r["spread"]))
        print("     strip   " + " ".join(f"  k={k}" for k in range(ks)))
        for s, v in r["leftover"].items():
            print(f"     {s}  " + " ".join(mA(x) for x in v))
    for lab, f in res["fits"].items():
        print(f"\n  FIT {lab}: even + " + ", ".join(
            f"{c} {'+'.join(REF_SETS_3L[lab][c])}" for c in f["colors"])
              + f"; leftover median {1000 * f['median']:.1f}, max "
              f"{1000 * f['max']:.1f} mA")
        print("     strip  ug/L   even " + " ".join(f"{c:>6}" for c in
                                                   f["colors"]) + "  left mA")
        for s, r in f["strips"].items():
            neg = any(a < -TOL_K_3L * e for a, e in zip(r["amounts"],
                                                        r["err"]))
            print(f"     {s} {st[s]['conc']:5g} {r['even']:+.3f} "
                  + " ".join(f"{a:+.3f}" for a in r["amounts"])
                  + f"  {mA(r['leftover'])}" + ("  <0" if neg else ""))
    print("\n  REPLICATES: b = k x a + e; leftover = shape difference")
    for r in res["replicates"]:
        print(f"     {r['a']} -> {r['b']} {r['conc']:5g} ug/L {r['cassettes']}"
              f"  k {r['k']:.3f}  e {r['e']:+.3f}  {mA(r['leftover'])} mA")
    for lab, p in res["pure"].items():
        print(f"\n  PURE COLORS from {lab}: program "
              f"{'solved' if p['ok'] else 'FAILED'}; impurity t[d, c] (rows "
              "d = pure color inside, columns c = reference)")
        cols = list(p["t"])
        for dd in cols:
            print(f"     {dd:>4} " + " ".join(f"{p['t'][dd][c]:6.3f}"
                                             for c in cols))
        print("     most negative A of each pure color (per unit of "
              "reference): " + ", ".join(f"{c} {v:+.3f}" for c, v in
                                         p["pure_min"].items())
              + f"  -> {'all >= 0' if p['physical'] else 'NOT possible'} "
              f"(tolerance {TOL_A_3L} A)")
        for c in cols:
            print(f"     {c:>4} pure " + " ".join(
                f"{p['pure'][c][i]:6.3f}" for i in ix))
    for lab, rk in res["rank"].items():
        print(f"\n  CHANNELS for {lab}: per-pixel error of each color, mA "
              "(noise only), removing whole LEDs")
        for step in rk["led"]:
            print(f"     -{str(step['removed']):11} {len(step['kept'])} LEDs: "
                  + " ".join(f"{1000 * e:7.1f}" for e in step["err"])
                  + (f"   [{', '.join(step['kept'])}]"
                     if len(step["kept"]) <= 6 else ""))


def _rep_4ug(res):
    """Shape difference of the two 4 ug/L strips, C1062 vs C1063.

    Args:
        res: `study_3l` result.
    Returns:
        float: the replicate leftover (rms over channels, A).
    """
    return next(r["leftover"] for r in res["replicates"]
                if (r["a"], r["b"]) == ("C1062", "C1063"))


def show_3l(res, savefig=True):
    """
    Step 3l figures (each with NOTE_3L beside it as .txt):
      fig/color_3l_lists.png: each strip's mean A per channel, one panel
          per group of standard_conc (GROUPS_3L), solid = cassette H1,
          dashed = H2; bottom panel: the reference colors scaled to
          largest = 1.
      fig/color_3l_amounts.png: each strip's amounts of V, Y, O, B, the
          even darkening and the leftover, for O = C1054 and O = C1067.
      fig/color_3l_channels.png: worst per-pixel color error against the
          number of LEDs kept (backward removal).
    """
    import matplotlib.pyplot as plt
    FIG.mkdir(exist_ok=True)
    L = res["lists"]
    names, st = L["channels"], L["strips"]
    x = np.arange(len(names))
    col = {s: line_color(st[s]["mean"], names, EYE_3L) for s in st}
    saved = []
    # 1. lists by group, plus references
    fig, axs = plt.subplots(len(GROUPS_3L) + 1, 1, figsize=(11, 15),
                            sharex=True)
    for ax, (lo, hi) in zip(axs, GROUPS_3L):
        for s in _order_3l(st):
            if lo <= st[s]["conc"] <= hi:
                ax.plot(x, st[s]["mean"], "o-" if st[s]["cassette"] == "H1"
                        else "o--", ms=3, lw=1.8, color=col[s],
                        label=f"{s} {st[s]['conc']:g} ug/L "
                              f"{st[s]['cassette']}")
        ax.set_ylim(-0.02, 0.85)
        ax.legend(fontsize=7, ncol=2)
        ax.set_ylabel("A (bigger =\ndarker)")
    refs = res["fits"]["V Y O40 O80 B"]["refs"]
    lab = {"V": "V = C1062+C1063", "Y": "Y = C1052", "O40": "O = C1054",
           "O80": "O = C1067", "B": "B = C1071"}
    for c, v in refs.items():
        axs[-1].plot(x, v, "o-", ms=3, lw=2, label=lab[c],
                     color=line_color(v, names, EYE_3L))
    axs[-1].set_ylabel("reference,\nlargest = 1")
    axs[-1].legend(fontsize=7, ncol=3)
    for ax in axs:
        ax.grid(alpha=0.3)
        for j in range(1, len(names)):
            if names[j].split(".")[0] != names[j - 1].split(".")[0]:
                ax.axvline(j - 0.5, color="gray", lw=0.5)
    axs[-1].set_xticks(x)
    axs[-1].set_xticklabels(names, rotation=70, fontsize=8)
    fig.suptitle("Step 3l: each strip's mean A per channel, post vs pre-image "
                 "(interior), grouped by standard_conc; solid = cassette H1, "
                 "dashed = H2", fontsize=10)
    fig.tight_layout()
    saved.append(("color_3l_lists", fig))
    # 2. amounts
    sets = ("V Y O B, O = C1054", "V Y O B, O = C1067")
    dyed = _dyed_3l(L)
    xs = np.arange(len(dyed))
    fig, axs = plt.subplots(6, 1, figsize=(11, 13), sharex=True)
    for k, (lab_, mk) in enumerate(zip(sets, ("o", "s"))):
        f = res["fits"][lab_]
        for i, c in enumerate(f["colors"]):
            v = [f["strips"][s]["amounts"][i] for s in dyed]
            e = [TOL_K_3L * f["strips"][s]["err"][i] for s in dyed]
            axs[i].errorbar(xs + 0.15 * (k - 0.5), v, yerr=e, fmt=mk,
                            ms=5, mfc="none" if k else None, capsize=2,
                            label=lab_)
            axs[i].set_ylabel(f"{c} amount\n(A in its\ndarkest channel)")
        axs[4].plot(xs + 0.15 * (k - 0.5),
                    [f["strips"][s]["even"] for s in dyed], mk,
                    mfc="none" if k else None)
        axs[5].plot(xs + 0.15 * (k - 0.5),
                    [1000 * f["strips"][s]["leftover"] for s in dyed], mk,
                    mfc="none" if k else None, label=lab_)
    axs[4].set_ylabel("even\ndarkening, A")
    axs[5].set_ylabel("leftover, mA\n(rms over\nchannels)")
    rep = 1000 * _rep_4ug(res)
    axs[5].axhline(rep, color="gray", ls=":",
                   label=f"C1062 vs C1063, {rep:.1f} mA")
    axs[0].legend(fontsize=7)
    axs[5].legend(fontsize=7)
    for ax in axs:
        ax.axhline(0, color="k", lw=0.6)
        ax.grid(alpha=0.3)
    axs[5].set_xticks(xs)
    axs[5].set_xticklabels([f"{s}\n{st[s]['conc']:g}\n{st[s]['cassette']}"
                            for s in dyed], fontsize=7)
    fig.suptitle(f"Step 3l: each strip (interior mean, all "
                 f"{len(res['lists']['channels'])} channels) as an "
                 "even darkening + V + Y + O + B\ncircles O = C1054, open "
                 "squares O = C1067; bars = 2 x error from the strip's own "
                 "leftover", fontsize=9)
    fig.tight_layout()
    saved.append(("color_3l_amounts", fig))
    # 3. channels
    fig, ax = plt.subplots(figsize=(9, 5))
    for lab_, rk in res["rank"].items():
        st_ = rk["led"]
        n = [len(s["kept"]) for s in st_]
        ax.semilogy(n, [1000 * s["worst"] for s in st_], "o-", label=lab_)
        for s in st_[1:]:
            ax.annotate(f"-{s['removed']}", (len(s["kept"]),
                                             1000 * s["worst"]),
                        fontsize=6, rotation=30)
    ax.invert_xaxis()
    ax.set_xlabel("number of LEDs kept (all their usable layers)")
    ax.set_ylabel("worst per-pixel error of the colors,\nmA in each color's "
                  "darkest channel (log)")
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=8)
    ax.set_title("Step 3l: LEDs removed one at a time, each time the one "
                 "whose loss hurts the worst color least (noise only)",
                 fontsize=9)
    fig.tight_layout()
    saved.append(("color_3l_channels", fig))
    if savefig:
        for name, f in saved:
            out = FIG / f"{name}.png"
            f.savefig(out, dpi=100)
            out.with_suffix(".txt").write_text(NOTE_3L.format(
                n=len(res["lists"]["channels"]), rep=1000 * _rep_4ug(res),
                dropped=", ".join(res["lists"]["dropped"]) or "none"))
            print(f"fig saved to {out}")


NOTE_3L = """\
color_3l_*.png -- step 3l, C1052-C1071 (made by color_study.py, study_3l,
show_3l).  19 strips: C1052-C1069 and C1071; C1070 left out (a second
copy of C1068's post-image; Bill: no use); C1068 is strip C1066 exposed a second time (100 ug/L in all) and is
divided by C1066's pre-image.  standard_conc from the treatments table.
Cassette H1 = C1052-C1058, H2 = C1059 on (treatments.test_equip).

A (absorbance) = -log10(post-image / the strip's pre-image lined up), per
pixel and channel, averaged over the pad interior (8 or more layer px from
every edge).  Bigger = darker, more dye; 0 = unchanged.  mA = 0.001 A.
A channel is one LED with one camera layer, e.g. cyan.B; G = the mean of
the two green layers Gb and Gr, taken on R before the log (Bill,
2026-11-22).  {n} channels.  A channel whose every exposure clips may use
one clipped on up to 3 % of the pad (those pixels left out), and a channel
read from a single photo is accepted (Bill, 2026-11-22).
Left out: {dropped} (too weak, below 25 DN, in some strip; reasons in
color_out/ideal_colors_3l.json).  Flat fields: the gray011 models (in
force 2026-11-22; analysis_1.CHAIN "+ff_gray011").

Colors: V = mean of C1062 and C1063 (4 ug/L; violet and royal_blue only),
Y = C1052 (12.8), O = C1054 (40) or C1067 (80), B = C1071 (320).  Each is
scaled so its largest channel is 1, so 1 unit of any color = A of 1 in that
color's darkest channel.  Even darkening = the same A in every channel.

color_3l_lists.png
  x: channels, LED by LED from violet (short wavelength) to photo_red
     (long); thin gray lines separate LEDs.
  y (top five panels): a strip's mean A, one panel per group of
     standard_conc.  Line color: the strip's hue as the eye might name it
     (from its own A), not its darkness.  Solid = cassette H1, dashed = H2.
  y (bottom): the reference colors, each scaled to largest = 1.

color_3l_amounts.png
  x: strips in order of standard_conc (ug/L and cassette under the name).
  Top four panels: the amount of V, Y, O, B in each strip, from a fit of
     its {n} channels as even darkening + V + Y + O + B, weighted by
     1 / per-pixel noise variance.  Circles: O = C1054; open squares: O =
     C1067.  Error bars: 2 x the error the strip's own leftover implies
     (a leftover of at least 1 mA is assumed: the C1062 vs C1063 shape
     difference, {rep:.1f} mA, shared between the two strips).
     An amount below 0 beyond its bar means the strip is not a mix of these
     colors.
  Fifth: the even darkening, A.
  Bottom: leftover = rms over the {n} channels of (measured - fitted A), mA.
     Dotted line: how far the two 4 ug/L strips C1062 and C1063 differ in
     shape ({rep:.1f} mA), the best agreement two strips have shown.

color_3l_channels.png
  x: number of LEDs kept, all 9 at the left.  At each step the LED whose
     removal raises the worst color's error least is removed (named beside
     the point).
  y: the worst per-pixel error among the colors, mA in each color's darkest
     channel, log scale.  Noise only (camera + paper texture, from
     neighboring pixels); a pad mean over ~900 pixels is up to ~30x
     smaller.  It does not include the model's misfit (the leftover).
"""

ABOUT_3L = {
    "what": "Step 3l: color_study.study_3l on C1052-C1069 and C1071 "
            "(Bill, 2026-11-22): ideal colors and the channels they need.",
    "A": "-log10(post / pre-image lined up), interior mean, bigger = "
         "darker; C1068 uses C1066's pre-image",
    "lists": "per strip: conc (treatments.standard_conc, ug/L), cassette "
             "(treatments.test_equip), day, n pixels, mean and std of A per "
             "channel; noise_A = per-pixel noise per channel, A",
    "count": "leftover (rms over channels, A) after an even darkening + k "
             "directions (noise-weighted SVD through zero), k = 0..5",
    "fits": "per strip: even (A), amounts (A in each reference's darkest "
            "channel; references scaled to largest = 1), leftover (rms, "
            "A), err (amount error implied by the leftover)",
    "replicates": "same-conc pairs: b = k x a + e (A); leftover rms, A",
    "pure": "least impurity t[d][c] (pure color d inside reference c) "
            "making every strip's amounts >= -2 x err; pure lists scaled to "
            "largest = 1; pure_min = most negative entry, A per unit of "
            "reference; physical = all >= -0.004 A",
    "rank": "rank_3i steps per reference set: removed LED, kept, per-pixel "
            "error of each color (A in its darkest channel), worst",
}


def _save(name, obj, about):
    """Write {"about": about, "rows": obj} to color_out/<name>.json."""
    OUT.mkdir(exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(
        {"about": about, "rows": obj}, indent=1))


def _load(name):
    """The rows of color_out/<name>.json."""
    return json.loads((OUT / f"{name}.json").read_text())["rows"]


ABOUT_PAIRING = {
    "what": "Step 3b: C1048's post-image divided by C1047's pre-image, "
            "against C1047's own pairing.  color_study.pairing_check().",
    "A": "absorbance, -log10(R_post / R_pre lined up onto the "
         "post-image); bigger means darker.",
    "A_interior": "median A over the interior (8 or more layer px from "
                  "every edge), A",
    "edge_minus_interior": "per edge (L left, R right, T top, B bottom): "
                           "median A over bands 0-1 of that edge (within 2 "
                           "layer px) minus A_interior, A",
    "width_post, width_pre": "fitted pad widths, layer pixels",
    "fit_cells_post, fit_cells_pre": "number of channels the pad was "
                                     "located on",
}


def run():
    """
    The study, step by step.  Turn each step on (1) or off (0).

        3b  pairing_check -> color_out/pairing.json, terminal
            show_pairing  -> fig/color_3b_pairing_<channel>.png (+ .txt)
        3b-ii fit_basis_offsets -> color_out/fit_offsets.json, terminal
        3c  yellow_brown  -> color_out/yellow_brown.json, terminal
            show_yellow_brown -> fig/color_3c_yellow_brown.png (+ .txt)
        3c-2 show_scatter -> fig/color_3c2_scatter.png (+ .txt)
        3d  color_count   -> color_out/color_count.json, terminal
            show_color_count -> fig/color_3d_spread.png,
                color_3d_directions_B.png, color_3d_leftover.png (+ .txt)
        3e  three_colors  -> color_out/three_colors.json, terminal
            show_three_colors -> fig/color_3e_maps.png,
                color_3e_dot_profile.png (+ .txt)
        3f  color_count_3f -> color_out/color_count_3f.json, terminal
            show_3f -> fig/color_3f_spread.png, color_3f_directions.png,
                color_3f_scores.png, color_3f_leftover.png (+ .txt)
        3f-2 leave_one_out_3f -> color_out/leave_one_out_3f.json, terminal
        3g  three_refs_3g -> color_out/three_refs_3g.json, terminal
            show_3g -> fig/color_3g_refs.png, color_3g_maps.png (+ .txt)
        3h  generic_white_3h -> color_out/generic_white_3h.json, terminal
        3i  count_3i, fit_3i, rank_3i -> color_out/seven_strips_3i.json,
            terminal; show_3i -> fig/color_3i_lists.png,
            color_3i_amounts.png, color_3i_maps.png, color_3i_channels.png
            (+ .txt)
        3j  floor_scan_3j, strip_fits_3j, inside_strip_3j ->
            color_out/floor_3j.json, terminal
        3k  regions_3k, ring_3k, hypotheses_3k -> color_out/hypotheses_3k.json,
            terminal; show_3k -> fig/color_3k_signature_wavelength.png,
            color_3k_signature_rank.png, color_3k_regions.png,
            color_3k_sorted.png (+ .txt)
        3l  study_3l -> color_out/ideal_colors_3l.json, terminal;
            show_3l -> fig/color_3l_lists.png, color_3l_amounts.png,
            color_3l_channels.png (+ .txt)
    """
    if 0:
        _save("pairing", pairing_check(), ABOUT_PAIRING)
        summarize_pairing(_load("pairing"))
    if 0:
        show_pairing(("photo_red", "R"))
        show_pairing(("green", "B"))
    if 0:   # 3b-ii: photo_red-only fits against all-channel fits
        _save("fit_offsets", fit_basis_offsets(), ABOUT_OFFSETS)
    if 0:
        summarize_offsets(_load("fit_offsets"))
    if 0:   # 3c: reference lists, matrix, amounts per pad
        _save("yellow_brown", yellow_brown(), ABOUT_YB)
    if 0:
        res = _load("yellow_brown")
        summarize_yellow_brown(res)
        show_yellow_brown(res)
    if 0:   # 3c-2: every pixel on two-channel graphs
        show_scatter(_load("yellow_brown"))
    if 0:   # 3d: how many colors (principal components, noise units)
        res = color_count()
        _save("color_count", _json_ready(res), ABOUT_3D)
        summarize_color_count(res)
        show_color_count(res)
    if 0:   # 3e: three reference colors
        res = three_colors()
        _save("three_colors", res, ABOUT_3E)
        summarize_three_colors(res)
        show_three_colors(res)
    if 0:   # 3f: how many colors on C1052-C1055 (all LEDs and layers)
        res = color_count_3f()
        _save("color_count_3f", _json_ready_3f(res), ABOUT_3F)
        summarize_3f(res)
        show_3f(res)
    if 0:   # 3f-2: the directions with one strip left out
        res = leave_one_out_3f()
        _save("leave_one_out_3f", res, ABOUT_3F2)
        summarize_leave_one_out(res)
    if 0:   # 3g: three reference colors (yellow C1052, orange C1054,
            # brown C1055)
        res = three_refs_3g()
        _save("three_refs_3g", {k: v for k, v in res.items()
                                if k != "_maps"}, ABOUT_3G)
        summarize_3g(res)
        show_3g(res)
    if 0:   # 3h: would a generic (average) pre-image do?
        refs = _load("three_refs_3g")
        res = generic_white_3h(refs=refs)
        _save("generic_white_3h", res, ABOUT_3H)
        summarize_3h(res)
    if 0:   # 3i: seven strips 5-600 ug/L: count, fit, which channels
        cnt, fit = count_3i(), fit_3i()
        rank = rank_3i(fit)
        _save("seven_strips_3i", dict(count=cnt, fit={k: v for k, v in
              fit.items() if k != "_fit"}, rank=rank), ABOUT_3I)
        summarize_3i(cnt, fit, rank)
        show_3i(cnt, fit, rank)
    if 0:   # 3j: is the blue-end ceiling a floor of undyed light?
        res = dict(scan=floor_scan_3j(), fits=strip_fits_3j(),
                   inside=inside_strip_3j())
        _save("floor_3j", res, ABOUT_3J)
        summarize_3j(**res)
    if 0:   # 3k: Bill's hypotheses H1-H3; signature and sorted figures
        regions, ring = regions_3k(), ring_3k()
        hyp = hypotheses_3k(regions)
        _save("hypotheses_3k", dict(regions=regions, ring=ring,
                                    hypotheses=hyp), ABOUT_3K)
        summarize_3k(hyp, regions, ring)
        fit = fit_3i()
        show_3k(regions, fit, rank_3i(fit))
    if 1:   # 3l: C1052-C1071, ideal colors and the channels they need
        res = study_3l()
        _save("ideal_colors_3l", json_3l(res), ABOUT_3L)
        summarize_3l(res)
        show_3l(res)


if __name__ == "__main__":
    sys.exit(run())
