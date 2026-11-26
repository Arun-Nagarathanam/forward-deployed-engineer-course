"""Pre-upload scan quality check (Section 8, Take 8.2).

Runs on the uploader's machine before a scan goes anywhere near the AI chain.
Local only: Pillow + numpy, no network, no paid calls, no model.

It WARNS, it never rejects. Every scan still goes through; the uploader gets
one plain-English tip when a scan looks:
  - blurry (or too low resolution to read small print)
  - low contrast (faded, washed out)
  - dark or stamped over the totals zone (lower right of the page)
  - tight or clipped at the right margin (page or print runs off the edge)

It reads pixels only. It never reads, prints or stores what is written on the
page (no OCR), so no bank digits can leak through it.

Usage:
    python3 deploy/upload_quality_check.py scans/AP-174.jpg [more.jpg ...] [--json]
Exit code is always 0 for scans it could open: a warning is not a refusal.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

# ---- thresholds (pixel heuristics, set from first principles; see go-live-checklist.md) ----
WORK_WIDTH = 1000          # page is analysed at this width (downscaled only, never upscaled)
MIN_PAGE_WIDTH_PX = 600    # page narrower than this (about 72 dpi across A4) = too few pixels for pence and small print
BLUR_SHARPNESS_MIN = 0.15  # edge sharpness: steepest step at ink edges / ink-paper contrast
CONTRAST_MIN = 110         # paper brightness minus darkest ink (0-255 grey levels)
TOTALS_COLOUR_MAX = 0.06   # share of the totals zone covered by coloured marks (stamps, highlighter)
TOTALS_INK_MAX = 0.10      # share of the totals zone that is solid dark print (a big black stamp, scribble)
TOTALS_DARK_RATIO_MIN = 0.85  # totals zone brightness / page paper brightness (shadow, fold, dark stamp)
RIGHT_EDGE_STRIP = 0.015   # rightmost 1.5% of the image
RIGHT_INK_ROWS_MAX = 0.02  # share of page rows with print inside that strip before we call it clipped

TIPS = {
    "blurry": "This scan looks blurry. Hold the phone or scanner steady, make sure it is in focus, and scan again at 300 dpi.",
    "low_contrast": "This scan looks faded or washed out. Rescan in greyscale or colour (not 'draft' mode) with the brightness turned down a little.",
    "totals_obscured": "The totals box looks darkened or stamped over. If you can, scan the page before it is stamped, or rescan in better light so the total is readable.",
    "right_clipped": "The right edge of the page looks cut off. Lay the page fully inside the scanner glass (or photo frame) with a margin on every side and rescan.",
    "unreadable_file": "This file could not be opened as an image. Save it as JPG or PNG and try again.",
}
# One tip per scan: the first warning in this order wins (what loses the most fields comes first).
PRIORITY = ["unreadable_file", "right_clipped", "totals_obscured", "blurry", "low_contrast"]


@dataclass
class Report:
    scan: str
    warnings: list[str] = field(default_factory=list)
    tip: str = ""
    metrics: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.warnings

    def line(self) -> str:
        if self.ok:
            return f"{self.scan:<12} OK       no warnings"
        return f"{self.scan:<12} WARNING  {', '.join(self.warnings)}\n{'':<12} Tip: {self.tip}"


# ---------------------------------------------------------------- measurements
def _grey(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("L"), dtype=np.float64)


def _otsu(g: np.ndarray) -> float:
    hist, _ = np.histogram(g, bins=256, range=(0, 256))
    p = hist / max(hist.sum(), 1)
    omega = np.cumsum(p)
    mu = np.cumsum(p * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        sb = (mu[-1] * omega - mu) ** 2 / (omega * (1 - omega))
    return float(np.nanargmax(sb))


def page_box(g: np.ndarray) -> tuple[int, int, int, int]:
    """Bounding box (x0, y0, x1, y1) of the paper: the bright region.

    A scan with no background (flatbed, fax) gives the whole image."""
    t = _otsu(g)
    bright = g > t
    if bright.mean() > 0.9:                       # nearly all paper: flatbed/fax scan
        return 0, 0, g.shape[1], g.shape[0]
    cols = np.where(bright.mean(axis=0) > 0.5)[0]
    rows = np.where(bright.mean(axis=1) > 0.5)[0]
    if len(cols) < 10 or len(rows) < 10:
        return 0, 0, g.shape[1], g.shape[0]
    return int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1


def page_mask(g: np.ndarray) -> np.ndarray:
    """Paper pixels, allowing for a tilted page: on each row and each column,
    everything between the first and last bright pixel counts as page."""
    bright = g > _otsu(g)
    if bright.mean() > 0.9:
        return np.ones_like(bright)
    def span(b):
        out = np.zeros_like(b)
        for i, row in enumerate(b):
            idx = np.flatnonzero(row)
            if len(idx) > 0.2 * b.shape[1]:
                out[i, idx[0]:idx[-1] + 1] = True
        return out
    return span(bright) & span(bright.T).T


def _paper_and_ink(g: np.ndarray) -> tuple[float, float]:
    return float(np.percentile(g, 75)), float(np.percentile(g, 0.5))


def sharpness(g: np.ndarray, paper: float, ink: float) -> float:
    """Steepest local brightness step at ink edges, relative to ink-paper contrast.

    A sharp scan goes from paper to ink in about one pixel (close to 1.0 of
    the contrast per pixel at this scale); a blurred one spreads it over many."""
    contrast = max(paper - ink, 1.0)
    gx = np.abs(np.diff(g, axis=1))
    gy = np.abs(np.diff(g, axis=0))
    steps = np.concatenate([gx.ravel(), gy.ravel()])
    top = np.percentile(steps, 99.7)              # the steepest edges on the page (text strokes)
    return float(top / contrast)


def colour_share(rgb: np.ndarray, paper_rgb: np.ndarray) -> float:
    """Share of pixels whose colour cast differs clearly from the paper's (red/blue stamps etc.)."""
    rgb = rgb.reshape(-1, 3)
    if len(rgb) == 0:
        return 0.0
    r, gr, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    c1 = r - gr
    c2 = (r + gr) / 2 - b
    p1 = paper_rgb[0] - paper_rgb[1]
    p2 = (paper_rgb[0] + paper_rgb[1]) / 2 - paper_rgb[2]
    dist = np.hypot(c1 - p1, c2 - p2)
    return float((dist > 45).mean())


def right_ink_rows(g: np.ndarray, box, full_width: int, paper: float, ink_level: float) -> tuple[bool, float]:
    """Does the paper itself run off the image's right edge, and how many page rows have print right at that edge?

    A flatbed scan with a grey scanner border, or a photo with desk showing on
    the right, does not count as touching: there is a margin."""
    x0, y0, x1, y1 = box
    strip_w = max(3, int(round(full_width * RIGHT_EDGE_STRIP)))
    if x1 < full_width - strip_w:
        return False, 0.0
    edge = g[y0:y1, full_width - strip_w:]
    if np.median(edge) < 0.85 * paper:            # border/background at the edge, not paper
        return False, 0.0
    strip = edge < ink_level
    # a scanner's black border or lid shadow is a solid dark column, not print: drop those columns
    strip = strip[:, strip.mean(axis=0) < 0.6]
    if strip.shape[1] == 0:
        return True, 0.0
    rows_with_ink = strip.any(axis=1)
    return True, float(rows_with_ink.mean())


# ---------------------------------------------------------------- the check
def check_image(img: Image.Image, name: str = "scan") -> Report:
    img = ImageOps.exif_transpose(img).convert("RGB")
    rep = Report(scan=name)
    g_full = _grey(img)
    box_full = page_box(g_full)
    page_w_px = box_full[2] - box_full[0]

    scale = min(1.0, WORK_WIDTH / img.width)
    small = img if scale == 1.0 else img.resize((round(img.width * scale), round(img.height * scale)), Image.BILINEAR)
    rgb = np.asarray(small, dtype=np.float64)
    g = _grey(small)
    box = page_box(g)
    x0, y0, x1, y1 = box
    # inset the page box a little so the page's own border/shadow is not measured as ink
    ix, iy = int((x1 - x0) * 0.03), int((y1 - y0) * 0.03)
    page = g[y0 + iy:y1 - iy, x0 + ix:x1 - ix]
    page_rgb = rgb[y0 + iy:y1 - iy, x0 + ix:x1 - ix]
    paper, ink = _paper_and_ink(page)
    contrast = paper - ink
    sharp = sharpness(page, paper, ink)

    # totals zone: lower right of the page (where totals sit on nearly every layout),
    # measured on paper pixels only so a tilted page's desk background is not counted
    mask = page_mask(g)[y0 + iy:y1 - iy, x0 + ix:x1 - ix]
    ph, pw = page.shape
    zy, zx = slice(int(ph * 0.55), int(ph * 0.92)), slice(int(pw * 0.50), None)
    zm = mask[zy, zx]
    tz = page[zy, zx][zm] if zm.mean() > 0.3 else page[zy, zx].ravel()
    tz_rgb = page_rgb[zy, zx][zm] if zm.mean() > 0.3 else page_rgb[zy, zx].reshape(-1, 3)
    paper_rgb = np.median(page_rgb[page >= np.percentile(page, 60)], axis=0)
    tz_colour = colour_share(tz_rgb, paper_rgb)
    tz_dark = float(np.median(tz) / max(paper, 1.0))
    tz_ink = float((tz < ink + 0.5 * contrast).mean())   # share of the zone that is solid print/stamp

    touches, edge_rows = right_ink_rows(g, box, g.shape[1], paper, ink_level=ink + 0.5 * contrast)

    rep.metrics = {
        "image_px": [img.width, img.height],
        "page_width_px": int(page_w_px),
        "sharpness": round(sharp, 3),
        "contrast": round(contrast, 1),
        "totals_colour_share": round(tz_colour, 3),
        "totals_brightness_ratio": round(tz_dark, 3),
        "totals_ink_share": round(tz_ink, 3),
        "page_reaches_right_edge": touches,
        "right_edge_ink_rows": round(edge_rows, 3),
    }
    if sharp < BLUR_SHARPNESS_MIN or page_w_px < MIN_PAGE_WIDTH_PX:
        rep.warnings.append("blurry")
    if contrast < CONTRAST_MIN:
        rep.warnings.append("low_contrast")
    if tz_colour > TOTALS_COLOUR_MAX or tz_ink > TOTALS_INK_MAX or tz_dark < TOTALS_DARK_RATIO_MIN:
        rep.warnings.append("totals_obscured")
    if touches and edge_rows > RIGHT_INK_ROWS_MAX:
        rep.warnings.append("right_clipped")
    rep.warnings.sort(key=PRIORITY.index)
    rep.tip = TIPS[rep.warnings[0]] if rep.warnings else ""
    return rep


def check_file(path: str | Path) -> Report:
    path = Path(path)
    try:
        with Image.open(path) as im:
            im.load()
            return check_image(im, path.stem)
    except Exception:
        return Report(scan=path.stem, warnings=["unreadable_file"], tip=TIPS["unreadable_file"])


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    paths = [a for a in argv if a != "--json"]
    if not paths:
        print(__doc__)
        return 0
    reports = [check_file(p) for p in paths]
    if as_json:
        print(json.dumps([{**asdict(r), "ok": r.ok} for r in reports], indent=2))
    else:
        for r in reports:
            print(r.line())
        n = sum(not r.ok for r in reports)
        print(f"\n{n} of {len(reports)} scan(s) have a warning. Warnings never block an upload.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
