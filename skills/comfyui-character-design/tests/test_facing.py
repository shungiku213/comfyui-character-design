"""向き・構図・ロゴ対策のテスト（ComfyUI なしで動く部分）。"""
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

from PIL import Image, ImageDraw, ImageOps  # noqa: E402

from chardesign import cli, graphs, imaging  # noqa: E402
from chardesign.character import Character  # noqa: E402

BLUE, RED = (40, 60, 160), (200, 40, 40)


def side(facing="right"):
    """横向きの代わり。体の前側（向いている方）に赤い帯と、つま先の出っぱりがある。"""
    img = Image.new("RGB", (400, 600), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([160, 60, 240, 540], fill=BLUE)
    d.rectangle([215, 60, 240, 540], fill=RED)
    d.rectangle([240, 510, 275, 540], fill=BLUE)
    return img if facing == "right" else ImageOps.mirror(img)


def face():
    """顔のアップの代わり。下端で切れている。"""
    img = Image.new("RGB", (400, 600), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.ellipse([100, 60, 300, 330], fill=RED)
    d.rectangle([20, 300, 380, 600], fill=BLUE)
    return img


def png(img):
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


class CompareTest(unittest.TestCase):
    def issues(self, a, b, **k):
        return " ".join(imaging.compare_pose(a, b, **k)["issues"])

    def test_same(self):
        self.assertEqual(self.issues(side(), side(), side=True), "")

    def test_flip(self):
        self.assertIn("左右が逆", self.issues(side("left"), side("right"), side=True))
        self.assertNotIn("左右", self.issues(side("left"), side("right"), side=False))  # 正面・背面では調べない

    def test_composition(self):
        self.assertIn("構図が変わった", self.issues(face(), side()))

    def test_blank(self):
        self.assertTrue(self.issues(side(), Image.new("RGB", (400, 600), (255, 255, 255))))

    def test_face(self):
        self.assertEqual(imaging.check_face(face())["issues"], [])
        self.assertTrue(imaging.check_face(side())["issues"])  # 全身が入ってしまっている
        self.assertTrue(imaging.check_face(Image.new("RGB", (400, 600), (255, 255, 255)))["issues"])


class LogoTest(unittest.TestCase):
    def test_prompts(self):
        for neg in (graphs.DEFAULT_NEGATIVE, graphs.QWEN_NEGATIVE):
            self.assertIn("brand logo", neg)
            self.assertNotIn("emblem", neg)  # 騎士の紋章などまで消えるので入れない
        for v, p in graphs.VIEW_PROMPTS.items():
            self.assertIn("plain white background", p, v)


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        cfg = Path(self.tmp) / "config.json"
        cfg.write_text(json.dumps({"out_root": self.tmp}), encoding="utf-8")
        p = mock.patch.dict(os.environ, {"CHARDESIGN_CONFIG": str(cfg)})
        p.start()
        self.addCleanup(p.stop)
        self.result = side()
        self.server = server = mock.Mock()
        server.upload.return_value = "claude/x.png"
        server.run.side_effect = lambda g: ([png(self.result)], 1.0)
        p = mock.patch.object(cli, "main_server", lambda cfg: server)
        p.start()
        self.addCleanup(p.stop)

    def run_(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            cli.main(list(args))
        return o.getvalue()

    def fails(self, *args):
        with contextlib.redirect_stderr(io.StringIO()) as e, self.assertRaises(SystemExit):
            self.run_(*args)
        return e.getvalue()

    def make(self, asym=()):
        ch = Character.create(self.tmp, "c01", "")
        ch.set_step("spec", {"palette": "red hair", "asymmetry": list(asym)})
        side().save(ch.step_dir("front") / "f.png")
        ch.set_step("front", {"file": "02_front/f.png"})
        return ch

    def add(self, ch, view, facing="right"):
        name = f"{view}_1.png"
        side(facing).save(ch.step_dir("turnaround") / name)
        ch.add_record("turnaround", {"file": name, "view": view, "seed": 1, "mode": "final", "source": "02_front/f.png"})
        return name

    def views(self):
        return Character.load(self.tmp, "c01").get("turnaround")["views"]

    def test_finalize_is_compared_with_fast(self):
        self.make()
        self.result = side("left")
        self.run_("turnaround", "c01", "--views", "right", "--seeds", "1", "--seed", "5")
        self.result = side("right")
        self.assertIn("左右が逆", self.run_("turnaround", "c01", "--finalize", "right_5_fast.png"))

    def test_right_is_made_from_mirrored_front(self):
        ch = self.make()
        self.result = side("left")  # Qwen は必ず画像の左を向いた絵を返す
        self.run_("turnaround", "c01", "--views", "right,left", "--seeds", "1", "--seed", "5")
        names = sorted(Path(c.args[0]).name for c in self.server.upload.call_args_list)
        self.assertEqual(names, ["_source_f.png", "_source_f_mirror.png"])
        d = ch.step_dir("turnaround")
        src, mir = (Image.open(d / n).convert("RGB") for n in names)
        self.assertEqual(list(ImageOps.mirror(src).tobytes()), list(mir.tobytes()))
        self.assertEqual(Image.open(d / "right_5_fast.png").tobytes(), side("right").tobytes())
        self.assertEqual(Image.open(d / "left_5_fast.png").tobytes(), side("left").tobytes())
        self.assertNotIn("左右が逆", self.run_("turnaround", "c01", "--finalize", "right_5_fast.png"))

    def test_finalize_keeps_recorded_conditions(self):
        ch = self.make()
        side().save(ch.step_dir("turnaround") / "right_1_fast.png")
        ch.add_record("turnaround", {"file": "right_1_fast.png", "view": "right", "seed": 1, "mode": "fast",
                                     "prompt": "古い指示文", "source": "02_front/f.png"})  # 反転を使う前の記録
        self.run_("turnaround", "c01", "--finalize", "right_1_fast.png")
        self.assertEqual(self.server.run.call_args.args[0]["11"]["inputs"]["prompt"], "古い指示文")
        self.assertFalse(ch.records("turnaround")[-1]["mirrored"])

    def test_facing_required_for_side_views(self):
        ch = self.make()
        f = self.add(ch, "right")
        self.assertIn("--facing", self.fails("pick", "c01", "turnaround", f))
        self.run_("pick", "c01", "turnaround", self.add(ch, "back"))  # 背面には要らない

    def test_symmetric_is_mirrored_on_export(self):
        ch = self.make()
        self.run_("pick", "c01", "turnaround", self.add(ch, "right", "left"), "--facing", "left")
        self.assertTrue(self.views()["right"]["mirror"])
        self.run_("pick", "c01", "turnaround", self.add(ch, "back"))
        self.run_("export", "c01")
        out = Image.open(ch.dir / "04_export/right.png").convert("RGB")
        x0, _, x1, y1 = imaging.figure_bbox(out)
        r, _, b = out.getpixel((x1 - 5, y1 - 5))  # つま先が画像の右にある
        self.assertGreater(b, r)
        self.assertEqual(out.getpixel((x0 + 5, y1 - 5))[0] > 200, False)
        self.assertGreater(out.getpixel(((x0 + x1) // 2 + 20, y1 // 2))[0], 150)

    def test_asymmetric_goes_to_the_side_actually_drawn(self):
        ch = self.make([{"side": "left", "item": "hair clip"}])
        o = self.run_("pick", "c01", "turnaround", self.add(ch, "right", "left"), "--facing", "left")
        self.assertIn("左横", o)
        self.assertEqual(list(self.views()), ["left"])
        self.assertFalse(self.views()["left"].get("mirror"))
        self.fails("pick", "c01", "turnaround", self.add(ch, "face_right", "left"), "--facing", "left")


if __name__ == "__main__":
    unittest.main()
