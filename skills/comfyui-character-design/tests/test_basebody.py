"""素体・年齢の記録・設定ファイルのテスト（ComfyUI なしで動く部分）。

実行: <venv_python> -m unittest discover -s tests -v   （スキルのフォルダで）
"""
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

from chardesign import cli, graphs, imaging  # noqa: E402
from chardesign.character import Character, StepError  # noqa: E402

GRAY = (190, 188, 185)
SKIN = (250, 222, 205)


def figure(color=GRAY):
    img = Image.new("RGB", (400, 600), (255, 255, 255))
    ImageDraw.Draw(img).rectangle([160, 60, 240, 540], fill=color)
    return img


def png(img):
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


class FakeServer:
    """main_server の代わり。渡されたグラフを覚えて、決めた画像を返す。"""
    def __init__(self, color=GRAY):
        self.color, self.graphs = color, []

    def upload(self, path):
        return "claude/x.png"

    def run(self, g):
        self.graphs.append(g)
        return [png(figure(self.color))], 1.0


class AsymTest(unittest.TestCase):
    def test_none_words(self):
        for s in (None, "", "  ", "none", "None", "なし", "無し"):
            self.assertEqual(cli.parse_asym(s), [], s)

    def test_items_and_fullwidth(self):
        want = [{"side": "left", "item": "hair clip"}, {"side": "right", "item": "pocket"}]
        self.assertEqual(cli.parse_asym("left: hair clip; right: pocket"), want)
        self.assertEqual(cli.parse_asym("left：hair clip；right：pocket"), want)

    def test_bad(self):
        with self.assertRaises(StepError):
            cli.parse_asym("hair clip")


class MaterialTest(unittest.TestCase):
    def test_gray_ok_skin_ng(self):
        self.assertEqual(imaging.check_material(figure())["issues"], [])
        self.assertTrue(imaging.check_material(figure(SKIN))["issues"])

    def test_partial_skin_ng(self):
        img = figure()
        ImageDraw.Draw(img).rectangle([160, 60, 240, 130], fill=SKIN)  # 頭だけ肌色
        self.assertTrue(imaging.check_material(img)["issues"])

    def test_blank_ng(self):
        self.assertTrue(imaging.check_material(Image.new("RGB", (400, 600), (255, 255, 255)))["issues"])


class PromptTest(unittest.TestCase):
    def test_variants(self):
        self.assertEqual(set(graphs.BASEBODY_PROMPTS), {"plain_clothes", "mannequin", "swimsuit"})
        for v, p in graphs.BASEBODY_PROMPTS.items():
            self.assertNotIn("remove the clothes", p.lower(), v)
        m = graphs.BASEBODY_PROMPTS["mannequin"].lower()
        for word in ("no face", "no hair", "no anatomical detail", "flat chest", "pure white"):
            self.assertIn(word, m)
        self.assertIn("nude", graphs.basebody_negative("mannequin"))


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        cfg = Path(self.tmp) / "config.json"
        cfg.write_text(json.dumps({"out_root": self.tmp}), encoding="utf-8")
        p = mock.patch.dict(os.environ, {"CHARDESIGN_CONFIG": str(cfg)})
        p.start()
        self.addCleanup(p.stop)
        self.server = FakeServer()
        p = mock.patch.object(cli, "main_server", lambda cfg: self.server)
        p.start()
        self.addCleanup(p.stop)

    def run_(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            cli.main(list(args))
        return o.getvalue()

    def fails(self, *args):
        """失敗することを確かめ、エラーの文を返す。"""
        with contextlib.redirect_stderr(io.StringIO()) as e, self.assertRaises(SystemExit):
            self.run_(*args)
        return e.getvalue()

    def ch(self):
        return Character.load(self.tmp, "c01")

    def make(self, **spec):
        ch = Character.create(self.tmp, "c01", "テスト")
        figure().save(ch.step_dir("explore") / "p.png")
        ch.set_step("explore", {"file": "01_explore/p.png"})
        ch.set_step("spec", dict({"lead": "1girl, solo", "palette": "red hair", "base": "", "asymmetry": []}, **spec))
        figure().save(ch.step_dir("front") / "f.png")
        ch.set_step("front", {"file": "02_front/f.png"})
        return ch

    def files(self, step="basebody-front"):
        return [r["file"] for r in self.ch().records(step)]

    # --- 設定ファイル ---
    def test_settings_file(self):
        ch = Character.create(self.tmp, "c01", "")
        self.run_("spec", "c01", "--init")
        path = ch.dir / "character-settings.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertIsNone(data["age"])
        ch.set_step("explore", {"file": "x.png"})
        self.fails("spec", "c01")  # 配色が空のまま
        data.update(palette="silver hair", age=24)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        self.fails("spec", "c01", "--init")  # 書いた設定を上書きしない
        self.run_("spec", "c01")
        spec = self.ch().get("spec")
        self.assertEqual((spec["palette"], spec["age"], spec["asymmetry"]), ("silver hair", 24, []))
        self.run_("spec", "c01", "--palette", "black hair")  # コマンドの指定が優先
        self.assertEqual(self.ch().get("spec")["palette"], "black hair")

    def test_settings_bad_values(self):
        ch = Character.create(self.tmp, "c01", "")
        ch.set_step("explore", {"file": "x.png"})
        path = ch.dir / "character-settings.json"
        for bad in ({"age": "24"}, {"age": True}, {"age": -1}, {"adult": True}):
            path.write_text(json.dumps(dict({"palette": "red hair"}, **bad)), encoding="utf-8")
            self.fails("spec", "c01")
        path.write_text("{", encoding="utf-8")
        self.assertIn("character-settings.json", self.fails("spec", "c01"))

    # --- 年齢 ---
    def test_swimsuit_needs_recorded_adult(self):
        ch = self.make()
        for spec in ({}, {"age": 17}, {"age": 24, "age_conflict": "条件に中学生とある"}):
            ch.data["steps"]["spec"] = dict({"palette": "red hair", "asymmetry": []}, **spec)
            ch.save()
            self.assertIn("swimsuit", self.fails("basebody", "c01", "--variant", "swimsuit"))
        self.assertEqual(self.server.graphs, [])  # 生成そのものをしない
        ch.data["steps"]["spec"] = {"palette": "red hair", "asymmetry": [], "age": 18}
        ch.save()
        self.run_("basebody", "c01", "--variant", "swimsuit", "--count", "1")
        self.assertEqual(len(self.files()), 1)

    def test_adult_gate_in_later_steps(self):
        ch = self.make(age=24)
        self.run_("basebody", "c01", "--variant", "swimsuit", "--count", "1")
        f = self.files()[0]
        self.run_("pick", "c01", "basebody-front", f)
        ch = self.ch()
        ch.data["steps"]["spec"]["age"] = None
        ch.save()
        self.fails("pick", "c01", "basebody-front", f)
        self.fails("basebody", "c01", "--finalize", f)
        self.fails("turnaround", "c01", "--target", "basebody")
        self.fails("export", "c01", "--target", "basebody")

    # --- 種類ごとの動き ---
    def test_default_is_plain_clothes_without_age(self):
        self.make()
        self.run_("basebody", "c01")
        self.assertEqual(len(self.files()), 3)
        self.assertTrue(all(f.startswith("plain_clothes_") for f in self.files()))

    def test_mannequin_final_only(self):
        self.make()
        self.fails("basebody", "c01", "--variant", "mannequin", "--mode", "fast")
        self.run_("basebody", "c01", "--variant", "mannequin")
        self.assertEqual(len(self.server.graphs), 2)
        self.assertEqual(self.server.graphs[0]["15"]["inputs"]["cfg"], 4.0)  # ネガティブが効く設定
        self.assertIn("nipples", self.server.graphs[0]["13"]["inputs"]["prompt"])

    def test_colored_mannequin_is_not_saved(self):
        self.make()
        self.server.color = SKIN
        o = self.run_("basebody", "c01", "--variant", "mannequin")
        self.assertIn("0/2", o)
        self.assertEqual(self.files(), [])
        self.assertEqual(list(self.ch().step_dir("basebody-front").glob("mannequin_*.png")), [])

    def test_old_candidates_rejected(self):
        ch = self.make(age=24)
        figure().save(ch.step_dir("basebody-front") / "mannequin_1_fast.png")
        ch.add_record("basebody-front", {"file": "mannequin_1_fast.png", "variant": "mannequin", "seed": 1,
                                         "mode": "fast", "source": "02_front/f.png"})
        self.fails("pick", "c01", "basebody-front", "mannequin_1_fast.png")
        self.fails("basebody", "c01", "--finalize", "mannequin_1_fast.png")
        ch = self.ch()
        ch.set_step("basebody-front", {"file": "basebody/front/mannequin_1_fast.png", "variant": "mannequin"})
        self.fails("turnaround", "c01", "--target", "basebody")

    def test_mannequin_through_export(self):
        self.make()
        self.run_("basebody", "c01", "--variant", "mannequin", "--count", "1")
        self.run_("pick", "c01", "basebody-front", self.files()[0])
        self.server.color = SKIN  # 横・背面でも肌色なら保存しない
        self.run_("turnaround", "c01", "--target", "basebody", "--seeds", "1")
        self.assertEqual(self.files("basebody-turnaround"), [])
        self.server.color = GRAY
        self.run_("turnaround", "c01", "--target", "basebody", "--seeds", "1")
        for f in self.files("basebody-turnaround"):
            self.run_("pick", "c01", "basebody-turnaround", f, "--facing", "right")
        self.run_("export", "c01", "--target", "basebody")
        self.assertTrue((self.ch().dir / "basebody/export/sheet.png").exists())


if __name__ == "__main__":
    unittest.main()
