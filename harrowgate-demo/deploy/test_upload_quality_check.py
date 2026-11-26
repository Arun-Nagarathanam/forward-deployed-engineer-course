"""Unit tests for the pre-upload scan quality check.

Synthetic pages only (drawn here), so they run anywhere with no scans and no
network. Two optional checks on practice scans run only when scans/ is present.
Run:  cd deploy && python3 -m unittest -q
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import upload_quality_check as q  # noqa: E402

SCANS = HERE.parent / "scans"


def page(w=1240, h=1754, paper=245, ink=20, right_margin=90, stamp=None, text_to_edge=False):
    """A plain A4-shaped 'invoice': lines of block text, a totals box lower right."""
    im = Image.new("RGB", (w, h), (paper,) * 3)
    d = ImageDraw.Draw(im)
    right = w + 60 if text_to_edge else w - right_margin
    for y in range(120, h - 200, 60):                     # text lines of short 'words' (~5% ink, like a real page)
        x = 90
        while x < min(right - 40, w - 1):
            d.rectangle((x, y, min(x + 30, w - 1), y + 6), fill=(ink,) * 3)
            x += 55
        if text_to_edge:                                  # the last word on each line is cut by the page edge
            d.rectangle((w - 22, y, w - 1, y + 6), fill=(ink,) * 3)
    d.rectangle((int(w * .62), int(h * .70), w - right_margin, int(h * .80)), outline=(ink,) * 3, width=3)
    if stamp == "red":
        d.ellipse((int(w * .6), int(h * .62), int(w * .95), int(h * .86)), fill=(200, 30, 40))
    if stamp == "black":
        d.rectangle((int(w * .58), int(h * .60), int(w * .97), int(h * .82)), fill=(30, 30, 30))
    if stamp == "shadow":                                 # a soft shadow: darkens paper and print alike
        a = np.asarray(im, dtype=np.float64)
        a[int(h * .5):, int(w * .5):] *= 0.75
        im = Image.fromarray(a.astype(np.uint8))
    return im


class CleanPage(unittest.TestCase):
    def test_clean_page_has_no_warning(self):
        r = q.check_image(page(), "clean")
        self.assertTrue(r.ok, r.metrics)
        self.assertEqual(r.tip, "")


class Warnings(unittest.TestCase):
    def test_blurry(self):
        r = q.check_image(page().filter(ImageFilter.GaussianBlur(6)), "blur")
        self.assertIn("blurry", r.warnings, r.metrics)

    def test_low_resolution_counts_as_blurry(self):
        r = q.check_image(page().resize((420, 594)), "tiny")
        self.assertIn("blurry", r.warnings, r.metrics)

    def test_low_contrast(self):
        r = q.check_image(page(paper=215, ink=150), "faded")
        self.assertIn("low_contrast", r.warnings, r.metrics)

    def test_coloured_stamp_over_totals(self):
        r = q.check_image(page(stamp="red"), "stamp")
        self.assertIn("totals_obscured", r.warnings, r.metrics)

    def test_black_stamp_over_totals(self):
        r = q.check_image(page(stamp="black"), "black")
        self.assertIn("totals_obscured", r.warnings, r.metrics)

    def test_shadow_over_totals(self):
        r = q.check_image(page(stamp="shadow"), "shadow")
        self.assertIn("totals_obscured", r.warnings, r.metrics)

    def test_print_running_off_right_edge(self):
        r = q.check_image(page(text_to_edge=True), "clipped")
        self.assertIn("right_clipped", r.warnings, r.metrics)

    def test_scanner_border_on_right_is_not_clipping(self):
        im = page()
        ImageDraw.Draw(im).rectangle((im.width - 25, 0, im.width, im.height), fill=(40, 40, 40))
        self.assertNotIn("right_clipped", q.check_image(im, "border").warnings)


class Behaviour(unittest.TestCase):
    def test_one_plain_tip_per_scan_by_priority(self):
        im = page(text_to_edge=True, stamp="red").filter(ImageFilter.GaussianBlur(1))
        r = q.check_image(im, "many")
        self.assertGreaterEqual(len(r.warnings), 2, r.warnings)
        self.assertEqual(r.warnings[0], "right_clipped")
        self.assertEqual(r.tip, q.TIPS["right_clipped"])
        self.assertIsInstance(r.tip, str)

    def test_every_tip_is_plain_english_and_short(self):
        for code, tip in q.TIPS.items():
            self.assertLess(len(tip), 200, code)
            self.assertFalse(any(ch.isdigit() for ch in tip.replace("300 dpi", "")), code)

    def test_unreadable_file_warns_not_crashes(self):
        with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
            f.write(b"not an image")
            f.flush()
            r = q.check_file(f.name)
        self.assertEqual(r.warnings, ["unreadable_file"])

    def test_cli_never_rejects(self):
        """A warning is never a refusal: exit code 0 even when every scan warns."""
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "blur.jpg"
            page().filter(ImageFilter.GaussianBlur(6)).save(p)
            out = subprocess.run([sys.executable, str(HERE / "upload_quality_check.py"), str(p)],
                                 capture_output=True, text=True)
        self.assertEqual(out.returncode, 0)
        self.assertIn("WARNING", out.stdout)
        self.assertIn("never block", out.stdout)

    def test_no_network_or_model_imports(self):
        src = (HERE / "upload_quality_check.py").read_text()
        for banned in ("requests", "urllib", "http", "socket", "subprocess", "openrouter", "kie", "anthropic", "pytesseract"):
            self.assertNotIn(f"import {banned}", src)


@unittest.skipUnless((SCANS / "AP-174.jpg").exists(), "practice scans not present")
class PracticeScans(unittest.TestCase):
    """Behaviour on two practice scans whose problem is already known from bake-off 2."""

    def test_ap174_pence_cut_off_at_right_edge(self):
        self.assertIn("right_clipped", q.check_file(SCANS / "AP-174.jpg").warnings)

    def test_ap018_clean_photo_has_no_warning(self):
        self.assertTrue(q.check_file(SCANS / "AP-018.jpg").ok)


if __name__ == "__main__":
    unittest.main()
