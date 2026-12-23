"""追加工程・設定ファイル・ローカル設定のテスト（ComfyUI なしで動く部分）。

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

from chardesign import cli  # noqa: E402
from chardesign.character import Character, StepError  # noqa: E402

GRAY = (190, 188, 185)
COLORED = (200, 120, 90)

VARIANTS = {"basebody": {
    "v1": {"prompt": "template prompt one", "negative": "extra negative", "mode": "final", "count": 2},
    "v2": {"prompt": "template prompt two"},
}}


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


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        cfg = Path(self.tmp) / "config.json"
        cfg.write_text(json.dumps({"out_root": self.tmp}), encoding="utf-8")
        self.prompts = Path(self.tmp) / "prompts.local.json"
        self.prompts.write_text(json.dumps(VARIANTS), encoding="utf-8")
        p = mock.patch.dict(os.environ, {"CHARDESIGN_CONFIG": str(cfg),
                                         "CHARDESIGN_PROMPTS": str(self.prompts)})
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

    def make(self, adult=True):
        ch = Character.create(self.tmp, "c01", "テスト")
        figure().save(ch.step_dir("explore") / "p.png")
        ch.set_step("explore", {"file": "01_explore/p.png"})
        ch.set_step("spec", {"lead": "1girl, solo", "palette": "red hair", "base": "", "asymmetry": []})
        figure().save(ch.step_dir("front") / "f.png")
        ch.set_step("front", {"file": "02_front/f.png"})
        if adult is not None:
            (ch.dir / "character-settings.json").write_text(
                json.dumps({"adult": adult}), encoding="utf-8")
        return ch

    def files(self, step="basebody-front"):
        return [r["file"] for r in self.ch().records(step)]

    # --- 設定ファイル ---
    def test_settings_file(self):
        ch = Character.create(self.tmp, "c01", "")
        self.run_("spec", "c01", "--init")
        path = ch.dir / "character-settings.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertIs(data["adult"], False)
        ch.set_step("explore", {"file": "x.png"})
        self.fails("spec", "c01")  # 配色が空のまま
        data.update(palette="silver hair", adult=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        self.fails("spec", "c01", "--init")  # 書いた設定を上書きしない
        self.run_("spec", "c01")
        spec = self.ch().get("spec")
        self.assertEqual((spec["palette"], spec["adult"], spec["asymmetry"]), ("silver hair", True, []))
        self.run_("spec", "c01", "--palette", "black hair")  # コマンドの指定が優先
        self.assertEqual(self.ch().get("spec")["palette"], "black hair")

    def test_settings_bad_values(self):
        ch = Character.create(self.tmp, "c01", "")
        ch.set_step("explore", {"file": "x.png"})
        path = ch.dir / "character-settings.json"
        for bad in ({"adult": "true"}, {"adult": 1}, {"age": 24}):
            path.write_text(json.dumps(dict({"palette": "red hair"}, **bad)), encoding="utf-8")
            self.fails("spec", "c01")
        path.write_text("{", encoding="utf-8")
        self.assertIn("character-settings.json", self.fails("spec", "c01"))

    # --- adult の宣言 ---
    def test_basebody_needs_adult_true(self):
        for adult in (None, False):
            ch = self.make(adult=adult)
            self.assertIn("adult", self.fails("basebody", "c01", "--variant", "v1"))
            self.assertEqual(self.server.graphs, [])  # 生成そのものをしない
            (ch.dir / "character-settings.json").write_text(
                json.dumps({"adult": True}), encoding="utf-8")
            self.run_("basebody", "c01", "--variant", "v1", "--count", "1")
            self.assertEqual(len(self.files()), 1)
            break

    def test_adult_gate_in_later_steps(self):
        ch = self.make()
        self.run_("basebody", "c01", "--variant", "v1", "--count", "1")
        f = self.files()[0]
        self.run_("pick", "c01", "basebody-front", f)
        (ch.dir / "character-settings.json").write_text(
            json.dumps({"adult": False}), encoding="utf-8")
        self.fails("pick", "c01", "basebody-front", f)
        self.fails("basebody", "c01", "--finalize", f)
        self.fails("turnaround", "c01", "--target", "basebody")
        self.fails("export", "c01", "--target", "basebody")

    # --- ローカル設定 ---
    def test_template_missing_makes_scaffold(self):
        self.make()
        self.prompts.unlink()
        err = self.fails("basebody", "c01")
        self.assertIn("prompts.local.json", err)
        data = json.loads(self.prompts.read_text(encoding="utf-8"))
        variant = next(iter(data["basebody"].values()))
        self.assertEqual(variant["prompt"], "")  # 文面は入れない
        self.fails("basebody", "c01")  # 雛形のままでは生成しない
        self.assertEqual(self.server.graphs, [])

    def test_template_bad_values(self):
        self.make()
        for bad in ({"basebody": {"v": {"prompt": "x", "unknown": 1}}},
                    {"basebody": {"v": {"negative": "x"}}},
                    {"basebody": {"v": {"prompt": "x", "mode": "slow"}}},
                    {"basebody": {"v": {"prompt": "x", "count": 0}}}):
            self.prompts.write_text(json.dumps(bad), encoding="utf-8")
            self.fails("basebody", "c01")

    def test_variant_resolution(self):
        self.make()
        # 複数あって指定がなければ一覧を出して止まる
        err = self.fails("basebody", "c01")
        self.assertIn("v1", err)
        self.assertIn("v2", err)
        # 知らない名前も止まる
        self.assertIn("v9", self.fails("basebody", "c01", "--variant", "v9"))
        # 1つだけなら指定なしでそれを使う
        self.prompts.write_text(json.dumps({"basebody": {"only": {"prompt": "p"}}}), encoding="utf-8")
        self.run_("basebody", "c01", "--count", "1")
        self.assertTrue(self.files()[0].startswith("only_"))

    def test_template_values_are_used(self):
        self.make()
        o = self.run_("basebody", "c01", "--variant", "v1")
        self.assertEqual(len(self.files()), 2)  # テンプレートの count
        g = self.server.graphs[0]
        self.assertEqual(g["11"]["inputs"]["prompt"], "template prompt one")
        self.assertIn("extra negative", g["13"]["inputs"]["prompt"])
        self.assertEqual(g["15"]["inputs"]["cfg"], 4.0)  # テンプレートの mode: final
        for f in self.files():
            self.assertIn(f, o)  # 候補の一覧が出力される

    def test_record_has_no_prompt_and_finalize_reads_local_setting(self):
        self.make()
        self.run_("basebody", "c01", "--variant", "v2", "--count", "1")
        f = self.files()[0]
        r = self.ch().find_record("basebody-front", f)
        self.assertNotIn("prompt", r)  # 記録に文面を残さない
        self.assertNotIn("negative", r)
        self.prompts.write_text(json.dumps({"basebody": {"v2": {
            "prompt": "changed prompt", "negative": "changed negative"}}}), encoding="utf-8")
        self.run_("basebody", "c01", "--finalize", f)
        g = self.server.graphs[-1]
        self.assertEqual(g["11"]["inputs"]["prompt"], "changed prompt")
        self.assertIn("changed negative", g["13"]["inputs"]["prompt"])

    def test_candidates_are_always_saved(self):
        self.make()
        self.server.color = COLORED
        self.run_("basebody", "c01", "--variant", "v2")
        self.assertEqual(len(self.files()), 3)  # 既定の枚数。除外されない

    def test_through_export(self):
        self.make()
        self.run_("basebody", "c01", "--variant", "v1", "--count", "1")
        self.run_("pick", "c01", "basebody-front", self.files()[0])
        self.run_("turnaround", "c01", "--target", "basebody", "--seeds", "1")
        # 横・背面のネガティブにもバリアントの値が使われる
        self.assertIn("extra negative", self.server.graphs[-1]["13"]["inputs"]["prompt"])
        for f in self.files("basebody-turnaround"):
            self.run_("pick", "c01", "basebody-turnaround", f, "--facing", "right")
        self.run_("export", "c01", "--target", "basebody")
        self.assertTrue((self.ch().dir / "basebody/export/sheet.png").exists())


if __name__ == "__main__":
    unittest.main()
