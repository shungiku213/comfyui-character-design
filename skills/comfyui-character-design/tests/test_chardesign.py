"""単体テスト（ComfyUI なしで動く部分）。

実行: <venv_python> -m unittest discover -s tests -v   （スキルのフォルダで）
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from PIL import Image, ImageDraw  # noqa: E402

from chardesign import cli, graphs, imaging, pose, tags  # noqa: E402
from chardesign.character import Character, StepError  # noqa: E402


def figure(w=400, h=600, top=60, bottom=540, cx=None, color=(40, 60, 120)):
    """白背景に縦長の四角（キャラの代わり）を描いた画像。"""
    img = Image.new("RGB", (w, h), (255, 255, 255))
    cx = w // 2 if cx is None else cx
    ImageDraw.Draw(img).rectangle([cx - 40, top, cx + 40, bottom], fill=color)
    return img


class TagsTest(unittest.TestCase):
    def test_bare(self):
        self.assertEqual(tags.bare("((white background:1.3))"), "white background")
        self.assertEqual(tags.bare("Side View"), "side view")
        self.assertEqual(tags.bare("foo:bar"), "foo:bar")

    def test_compose_first_wins_and_moves_front(self):
        # 以前のバグ: 既にあるタグを前に足しても移動しなかった。compose では前のグループが勝つ
        s = tags.compose(["(red hair:1.2)"], "1girl, red hair, smile")
        self.assertEqual(s, "(red hair:1.2), 1girl, smile")

    def test_framed_forces_safe_and_background(self):
        s = cli.framed("1girl, solo, nsfw, red hair, masterpiece")
        t = tags.split(s)
        self.assertEqual(t[:3], ["1girl", "solo", "safe"])
        self.assertNotIn("nsfw", s)
        self.assertIn("(white background:1.2)", t)
        self.assertEqual(t[-4:], tags.QUALITY_TAGS)

    def test_framed_default_lead(self):
        self.assertTrue(cli.framed("red hair").startswith("1girl, solo, safe, red hair"))

    def test_front_prompt(self):
        spec = {"lead": "1girl, solo", "palette": "silver hair, blue eyes, white haori",
                "base": "high ponytail, smile, haori, wind, (white background:1.2)"}
        t = tags.split(cli.front_prompt(spec))
        self.assertEqual(t[:6], ["1girl", "solo", "safe", "silver hair", "blue eyes", "white haori"])
        for gone in ("smile", "wind"):
            self.assertNotIn(gone, t)
        self.assertIn("expressionless", t)
        self.assertEqual([x for x in t if "white background" in x], ["(white background:1.3)"])


class ConfigTest(unittest.TestCase):
    def test_save_writes_only_overrides(self):
        from chardesign import config
        tmp = Path(tempfile.mkdtemp()) / "c.json"
        os.environ["CHARDESIGN_CONFIG"] = str(tmp)
        try:
            cfg = config.load()
            cfg["sub"]["url"] = "http://10.0.0.5:8188"
            cfg["venv_python"] = "x"
            config.save(cfg)
            saved = json.loads(tmp.read_text(encoding="utf-8"))
            self.assertEqual(saved, {"sub": {"url": "http://10.0.0.5:8188"}, "venv_python": "x"})
            self.assertEqual(config.load()["sub"]["cn_end"], config.DEFAULT_CONFIG["sub"]["cn_end"])
        finally:
            os.environ.pop("CHARDESIGN_CONFIG", None)


class GraphsTest(unittest.TestCase):
    MODELS = {"unet": "u.gguf", "clip": "c", "vae": "v", "lora_lightning": "light", "lora_angle": "angle",
              "angle_strength": 0.9, "shift": 3.1}

    def links_ok(self, g):
        for nid, node in g.items():
            for v in node["inputs"].values():
                if isinstance(v, list) and len(v) == 2 and isinstance(v[1], int):
                    self.assertIn(v[0], g, f"{nid} が存在しないノード {v[0]} を参照")

    def test_animagine_plain_and_control(self):
        g = graphs.animagine(ckpt="a", prompt="p", negative="n", width=832, height=1216, seed=1)
        self.links_ok(g)
        self.assertEqual(g["5"]["inputs"]["positive"], ["2", 0])
        g = graphs.animagine(ckpt="a", prompt="p", negative="n", width=832, height=1216, seed=1,
                             control={"controlnet": "cn", "image": "claude/pose.png", "strength": 0.8, "end": 0.9})
        self.links_ok(g)
        self.assertEqual(g["5"]["inputs"]["positive"], ["12", 0])
        self.assertEqual(g["5"]["inputs"]["negative"], ["12", 1])

    def test_qwen_fast_final(self):
        g = graphs.qwen_edit(models=self.MODELS, image="claude/f.png", prompt="x", seed=3, mode="fast")
        self.links_ok(g)
        self.assertEqual((g["15"]["inputs"]["steps"], g["15"]["inputs"]["cfg"]), (4, 1.0))
        self.assertEqual(g["15"]["inputs"]["model"], ["10", 0])
        g = graphs.qwen_edit(models=self.MODELS, image="claude/f.png", prompt="x", seed=3, mode="final")
        self.links_ok(g)
        self.assertNotIn("10", g)
        self.assertEqual((g["15"]["inputs"]["steps"], g["15"]["inputs"]["cfg"]), (40, 4.0))

    def test_qwen_without_angle(self):
        g = graphs.qwen_edit(models=self.MODELS, image="i", prompt="x", seed=3, angle=False)
        self.links_ok(g)
        self.assertNotIn("7", g)
        self.assertEqual(g["8"]["inputs"]["model"], ["3", 0])

    def test_view_prompt_distance(self):
        self.assertIn("wide shot", graphs.view_prompt("back", "wide shot"))
        self.assertIn("close-up", graphs.view_prompt("face_front", "wide shot"))
        self.assertTrue(graphs.view_prompt("right").startswith("<sks> right side view eye-level shot medium shot, plain white background"))

    def test_view_prompt_format(self):
        for v, p in graphs.VIEW_PROMPTS.items():
            self.assertTrue(p.startswith("<sks> "), v)


class PoseTest(unittest.TestCase):
    def test_keypoints_inside_and_symmetric(self):
        pts = pose.keypoints(832, 1216)
        self.assertEqual(len(pts), 18)
        for x, y in pts:
            self.assertTrue(0 < x < 832 and 0 < y < 1216)
        i, j = pose.ORDER.index("r_wrist"), pose.ORDER.index("l_wrist")
        self.assertAlmostEqual(pts[i][0] + pts[j][0], 832)
        self.assertLess(pts[i][0], 416)  # キャラの右手は画像の左

    def test_draw(self):
        img = pose.draw(832, 1216)
        self.assertEqual(img.size, (832, 1216))
        self.assertIsNotNone(img.getbbox())


class ImagingTest(unittest.TestCase):
    def test_check_clean(self):
        r = imaging.check(figure())
        self.assertEqual(r["issues"], [])
        self.assertEqual(r["bbox"][1], 60)

    def test_check_cut_and_background(self):
        self.assertIn("足が下端で切れている", imaging.check(figure(bottom=599))["issues"])
        img = figure()
        ImageDraw.Draw(img).rectangle([0, 0, 399, 30], fill=(90, 140, 90))
        self.assertTrue(any("外周" in i for i in imaging.check(img)["issues"]))

    def test_align_same_height_and_feet(self):
        a = figure(top=60, bottom=540)               # 身長480
        b = figure(w=500, h=500, top=100, bottom=340)  # 身長240、別サイズ
        out = imaging.align([a, b])
        self.assertEqual(out[0].size, out[1].size)
        ba, bb = imaging.figure_bbox(out[0]), imaging.figure_bbox(out[1])
        self.assertLessEqual(abs(ba[1] - bb[1]), 2)  # 頭頂
        self.assertLessEqual(abs(ba[3] - bb[3]), 2)  # 足裏

    def test_mask_keeps_white_inside_outline(self):
        # 白い服（輪郭の内側の白）はキャラに含め、外周につながった白だけを背景にする
        img = figure(top=60, bottom=540)
        d = ImageDraw.Draw(img)
        d.rectangle([150, 40, 250, 60], fill=(20, 20, 20))     # 黒い輪郭の帽子のつば
        d.rectangle([170, 70, 230, 300], fill=(250, 250, 250))  # 白い服（周りは輪郭の色）
        bbox = imaging.figure_bbox(img)
        self.assertLessEqual(bbox[1], 42)
        mask = imaging.figure_mask(img)
        self.assertEqual(mask.getpixel((200, 200)), 255)

    def test_pad_for_edit(self):
        tall = figure(w=400, h=600, top=5, bottom=595)
        self.assertIn("頭上か足元の余白が少ない", imaging.check(tall)["issues"])
        padded = imaging.pad_for_edit(tall)
        bbox = imaging.figure_bbox(padded)
        self.assertLessEqual((bbox[3] - bbox[1]) / padded.size[1], 0.86)
        self.assertAlmostEqual(padded.size[0] / padded.size[1], 400 / 600, places=2)
        roomy = figure()

        self.assertEqual(imaging.pad_for_edit(roomy).size, roomy.size)

    def test_palette_ignores_white(self):
        cols = imaging.palette(figure(color=(200, 30, 30)), n=3)
        self.assertTrue(cols)
        r, g, b = (int(cols[0][0][i:i + 2], 16) for i in (1, 3, 5))
        self.assertGreater(r, 150)
        self.assertLess(g, 80)

    def test_sheet_guides_overlay(self):
        al = imaging.align([figure(), figure()])
        s = imaging.sheet(al, ["FRONT", "BACK"])
        self.assertEqual(s.size[0], al[0].size[0] * 2)
        self.assertEqual(imaging.guides(s).size, s.size)
        ov = imaging.overlay(figure(), figure(top=100))
        self.assertEqual(ov.size[1], imaging.align([figure(), figure(top=100)])[0].size[1])


class CharacterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def make(self):
        return Character.create(self.tmp, "c01", "テスト")

    def add(self, ch, step, name, **rec):
        figure().save(ch.step_dir(step) / name)
        ch.add_record(step, dict(rec, file=name))

    def test_id_validation(self):
        with self.assertRaises(StepError):
            Character.create(self.tmp, "Bad Name", "")

    def test_invalidation_chain(self):
        ch = self.make()
        ch.set_step("explore", {"file": "01_explore/a.png"})
        ch.set_step("spec", {"palette": "red hair", "asymmetry": []})
        ch.set_step("front", {"file": "02_front/f.png"})
        ch.set_step("turnaround", {"views": {"right": {}}})
        ch.set_step("basebody-front", {"file": "basebody/front/b.png"})
        dropped = ch.set_step("front", {"file": "02_front/g.png"}, invalidates=ch.later_than("front"))
        self.assertIn("turnaround", dropped)
        self.assertIn("basebody-front", dropped)
        self.assertNotIn("turnaround", Character.load(self.tmp, "c01").steps)
        self.assertTrue(ch.data["history"])

    def test_required_views(self):
        ch = self.make()
        ch.set_step("spec", {"asymmetry": []})
        self.assertEqual(ch.required_views(), ["right", "back"])
        ch.set_step("spec", {"asymmetry": [{"side": "left", "item": "clip"}]})
        self.assertEqual(ch.required_views(), ["right", "back", "left"])

    def test_pick_flow_and_export(self):
        os.environ["CHARDESIGN_CONFIG"] = str(Path(self.tmp) / "config.json")
        (Path(self.tmp) / "config.json").write_text(json.dumps({"out_root": self.tmp}), encoding="utf-8")
        ch = self.make()
        run = lambda *args: cli.main(list(args))  # noqa: E731
        self.add(ch, "explore", "p01_1.png", seed=1, prompt="1girl")
        run("pick", "c01", "explore", "p01_1.png")
        with self.assertRaises(SystemExit):  # 仕様の前に正面像は選べない
            self.add(ch, "front", "front_5.png", seed=5)
            run("pick", "c01", "front", "front_5.png")
        run("spec", "c01", "--palette", "red hair, blue eyes", "--asym", "left: hair clip")
        with self.assertRaises(SystemExit):  # 仕様より前に作った候補は選べない
            run("pick", "c01", "front", "front_5.png")
        spec_time = Character.load(self.tmp, "c01").get("spec")["time"]
        self.add(ch, "front", "front_7.png", seed=7, spec_time=spec_time)
        run("pick", "c01", "front", "front_7.png")
        ch = Character.load(self.tmp, "c01")
        src = ch.get("front")["file"]
        for v in ("right", "back", "left", "face_front"):
            self.add(ch, "turnaround", f"{v}_9.png", view=v, seed=9, mode="final", source=src)
        self.add(ch, "turnaround", "back_8_fast.png", view="back", seed=8, mode="fast", source="02_front/old.png")
        with self.assertRaises(SystemExit):  # 古い正面像から作った候補は選べない
            run("pick", "c01", "turnaround", "back_8_fast.png")
        with self.assertRaises(SystemExit):  # 向きがそろう前は書き出せない
            run("export", "c01")
        for v in ("right", "back", "left", "face_front"):
            run("pick", "c01", "turnaround", f"{v}_9.png", "--facing", "left" if v == "left" else "right")
        run("export", "c01")
        d = Path(self.tmp) / "c01" / "04_export"
        for f in ("front.png", "right.png", "back.png", "left.png", "sheet.png", "sheet_guides.png",
                  "palette.png", "face_front.png", "export.json"):
            self.assertTrue((d / f).exists(), f)
        # 非対称をやめて書き出し直すと、前回の left.png は残らない
        run("spec", "c01", "--palette", "red hair, blue eyes")
        st = Character.load(self.tmp, "c01").get("spec")["time"]
        self.add(ch, "front", "front_8.png", seed=8, spec_time=st)
        run("pick", "c01", "front", "front_8.png")
        src = Character.load(self.tmp, "c01").get("front")["file"]
        for v in ("right", "back"):
            self.add(ch, "turnaround", f"{v}_10.png", view=v, seed=10, mode="final", source=src)
            run("pick", "c01", "turnaround", f"{v}_10.png", "--facing", "right")
        run("export", "c01")
        self.assertFalse((d / "left.png").exists())
        self.assertFalse((d / "face_front.png").exists())
        # 正面像を選び直すと、横・背面と書き出しの確定は取り消される
        self.add(ch, "front", "front_6.png", seed=6, spec_time=st)
        run("pick", "c01", "front", "front_6.png")
        steps = Character.load(self.tmp, "c01").steps
        self.assertNotIn("turnaround", steps)
        self.assertNotIn("export", steps)

    def tearDown(self):
        os.environ.pop("CHARDESIGN_CONFIG", None)


if __name__ == "__main__":
    unittest.main()
