"""ネガティブ・髪の小物の色・背景・色見本・警告のまとめ方のテスト（ComfyUI なしで動く部分）。"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from PIL import Image, ImageDraw  # noqa: E402

from chardesign import cli, graphs, imaging, tags  # noqa: E402
from chardesign.character import Character  # noqa: E402


def figure(top=60, bottom=540, bg=(255, 255, 255)):
    img = Image.new("RGB", (400, 600), bg)
    ImageDraw.Draw(img).rectangle([160, top, 240, bottom], fill=(40, 60, 120))
    return img


def png(img):
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def rgb(hx):
    return tuple(int(hx[i:i + 2], 16) for i in (1, 3, 5))


def near(a, b, tol=30):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


class NegativeTest(unittest.TestCase):
    def test_append_and_replace(self):
        self.assertEqual(cli.job_negative({}), graphs.DEFAULT_NEGATIVE)
        n = cli.job_negative({"negative": "hat, scenery"})
        self.assertTrue(n.startswith(graphs.DEFAULT_NEGATIVE))
        self.assertTrue(n.endswith(", hat"))  # すでにあるタグは重ねない
        self.assertEqual(cli.job_negative({"negative_replace": "hat"}), "hat")
        self.assertEqual(cli.job_negative({"negative_replace": "hat", "negative": "cape"}), "hat, cape")


class HairAccessoryTest(unittest.TestCase):
    def test_detect(self):
        f = tags.bleeding_hair_accessories
        self.assertEqual(f("silver hair, red hair ties, blue eyes"), ["red hair ties"])
        self.assertEqual(f("(silver hair:1.2), (black hair ribbon:1.1)"), ["(black hair ribbon:1.1)"])
        self.assertEqual(f("silver hair, dark blue scrunchie"), ["dark blue scrunchie"])
        self.assertEqual(f("black hair, black hair ties, hair ribbon, red bowtie, red belt"), [])
        self.assertEqual(f("red hair ties"), [])  # 髪の色が分からなければ何も言わない


class BackgroundTest(unittest.TestCase):
    def test_align_whitens_only_background(self):
        img = figure(bg=(246, 246, 248))
        ImageDraw.Draw(img).rectangle([190, 200, 210, 220], fill=(244, 244, 244))  # 輪郭の内側の白い模様
        out = imaging.align([img])[0]
        x0, y0, x1, y1 = imaging.figure_bbox(out)
        self.assertEqual(out.getpixel((2, 2)), (255, 255, 255))
        self.assertEqual(out.getpixel((x0 - 3, (y0 + y1) // 2)), (255, 255, 255))
        self.assertTrue(near(out.getpixel(((x0 + x1) // 2, y0 + 150)), (244, 244, 244), 2))


class PaletteTest(unittest.TestCase):
    def test_shadow_is_merged_and_small_colors_survive(self):
        """青い服の半分以上が影でも、代表色は明るい側の青になり、黒い小さな部分も別の色として残る。"""
        img = Image.new("RGB", (400, 600), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle([100, 60, 300, 260], fill=(110, 160, 205))
        d.rectangle([100, 230, 300, 460], fill=(60, 95, 135))
        d.rectangle([100, 460, 300, 480], fill=(20, 20, 24))
        d.rectangle([100, 480, 300, 540], fill=(245, 215, 200))
        cols = [rgb(c) for c, _ in imaging.palette(img, n=4)]
        self.assertTrue(near(cols[0], (110, 160, 205)), cols)
        self.assertEqual(sum(c[2] > c[0] + 40 for c in cols), 1, cols)  # 青は1色にまとまる
        self.assertTrue(any(near(c, (20, 20, 24)) for c in cols), cols)
        self.assertTrue(any(near(c, (245, 215, 200)) for c in cols), cols)

    def test_ratio(self):
        cols = imaging.palette(figure(), n=3)
        self.assertEqual(len(cols), 1)
        self.assertAlmostEqual(cols[0][1], 1.0, places=2)


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        cfg = Path(self.tmp) / "config.json"
        cfg.write_text(json.dumps({"out_root": self.tmp}), encoding="utf-8")
        p = mock.patch.dict(os.environ, {"CHARDESIGN_CONFIG": str(cfg)})
        p.start()
        self.addCleanup(p.stop)
        self.server = mock.Mock()
        self.server.resolve.return_value = "model"
        self.result = figure(top=10)  # 頭上の余白が少ない
        self.server.run.side_effect = lambda g: ([png(self.result)], 1.0)
        p = mock.patch.object(cli, "sub_server", lambda cfg: self.server)
        p.start()
        self.addCleanup(p.stop)
        self.ch = Character.create(self.tmp, "c01", "")

    def run_(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            cli.main(list(args))
        return o.getvalue()

    def test_explore_margin_is_one_line(self):
        o = self.run_("explore", "c01", "--prompt", "1girl", "--count", "3")
        self.assertNotIn("⚠", o)
        self.assertEqual(o.count("余白が少ない"), 1)
        self.assertIn("3/3", o)
        self.result = figure(top=0)  # 切れているものは今までどおり1枚ずつ出す
        self.assertIn("⚠ 頭が上端で切れている", self.run_("explore", "c01", "--prompt", "1girl", "--count", "1"))

    def test_explore_negative(self):
        self.run_("explore", "c01", "--prompt", "1girl", "--count", "1", "--negative", "hat")
        n = self.server.run.call_args.args[0]["3"]["inputs"]["text"]
        self.assertIn("scenery", n)
        self.assertIn("hat", n)

    def test_spec_warns_hair_accessory(self):
        self.ch.set_step("explore", {"file": "x.png"})
        self.assertIn("にじみ", self.run_("spec", "c01", "--palette", "silver hair, red hair ties"))
        self.assertNotIn("にじみ", self.run_("spec", "c01", "--palette", "silver hair", "--base", "hair ties"))

    def test_face_is_optional_but_told(self):
        self.ch.set_step("explore", {"file": "x.png"})
        self.ch.set_step("spec", {"palette": "red hair", "asymmetry": []})
        figure().save(self.ch.step_dir("front") / "f.png")
        self.ch.set_step("front", {"file": "02_front/f.png"})
        v = {"file": "02_front/f.png", "facing": "right"}
        self.ch.set_step("turnaround", {"views": {"right": v, "back": v}})
        self.assertIn("顔（任意）", self.ch.status()["next"])
        self.assertIn("顔（任意）", self.run_("export", "c01"))
        self.ch.set_step("turnaround", {"views": {k: v for k in ("right", "back", "face_front", "face_right")}})
        self.assertNotIn("顔（任意）", self.ch.status()["next"])


if __name__ == "__main__":
    unittest.main()
