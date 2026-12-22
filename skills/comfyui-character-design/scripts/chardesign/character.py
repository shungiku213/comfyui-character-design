"""キャラ1人ぶんのフォルダと character.json（工程の状態）の管理。

<out_root>/<id>/
  character.json
  character-settings.json   （利用者が書く仕様。spec --init で雛形を作る）
  01_explore/  02_front/  03_turnaround/  04_export/
  basebody/front/  basebody/turnaround/  basebody/export/   （追加の工程。必要なときだけ）
各工程のフォルダには manifest.jsonl（生成した候補の記録）を置く。
"""
import json
import re
from datetime import datetime
from pathlib import Path

STEP_DIRS = {
    "explore": "01_explore",
    "front": "02_front",
    "turnaround": "03_turnaround",
    "export": "04_export",
    "basebody-front": "basebody/front",
    "basebody-turnaround": "basebody/turnaround",
    "basebody-export": "basebody/export",
}

SETTINGS_FILE = "character-settings.json"
SETTINGS_TEMPLATE = {"lead": "1girl, solo", "palette": "", "base": "", "back": "", "asym": "なし",
                     "adult": False, "colors": 4}

ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")


class StepError(RuntimeError):
    """前の工程が終わっていない、などで先に進めないとき。"""


def now():
    return datetime.now().isoformat(timespec="seconds")


class Character:
    def __init__(self, root, cid):
        self.id = cid
        self.dir = Path(root) / cid
        self.path = self.dir / "character.json"
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else None

    # --- 作成・保存 ---
    @classmethod
    def create(cls, root, cid, brief):
        if not ID_RE.match(cid):
            raise StepError(f"キャラIDは半角の小文字・数字・_・- で、先頭は英数字にしてください: {cid}")
        c = cls(root, cid)
        if c.data is not None:
            raise StepError(f"{c.dir} はすでにあります")
        c.dir.mkdir(parents=True, exist_ok=True)
        c.data = {"id": cid, "brief": brief, "created": now(), "steps": {}, "history": []}
        c.save()
        return c

    @classmethod
    def load(cls, root, cid):
        c = cls(root, cid)
        if c.data is None:
            raise StepError(f"キャラ '{cid}' がありません（{c.dir}）。先に new で作ってください")
        return c

    def save(self):
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    # --- 利用者が書く設定ファイル ---
    @property
    def settings_path(self):
        return self.dir / SETTINGS_FILE

    def init_settings(self):
        if self.settings_path.exists():
            raise StepError(f"{self.settings_path} はすでにあります（上書きしません）")
        self.settings_path.write_text(json.dumps(SETTINGS_TEMPLATE, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
        return self.settings_path

    def load_settings(self):
        """設定ファイルを読む。なければ空。書き間違いに気づけるよう、知らないキーはエラーにする。"""
        if not self.settings_path.exists():
            return {}
        try:
            data = json.loads(self.settings_path.read_text(encoding="utf-8-sig"))
        except ValueError as e:
            raise StepError(f"{self.settings_path} を JSON として読めません: {e}")
        if not isinstance(data, dict):
            raise StepError(f"{self.settings_path} は {{...}} の形で書いてください")
        unknown = [k for k in data if k not in SETTINGS_TEMPLATE]
        if unknown:
            raise StepError(f"{SETTINGS_FILE} に不明なキーがあります: {unknown}。使えるもの: {list(SETTINGS_TEMPLATE)}")
        for k in ("lead", "palette", "base", "back", "asym"):
            if data.get(k) is not None and not isinstance(data[k], str):
                raise StepError(f"{SETTINGS_FILE} の {k} は文字列で書いてください")
        v = data.get("colors")
        if v is not None and (isinstance(v, bool) or not isinstance(v, int)):
            raise StepError(f"{SETTINGS_FILE} の colors は整数で書いてください（未設定は null）")
        if data.get("adult") is not None and not isinstance(data["adult"], bool):
            raise StepError(f"{SETTINGS_FILE} の adult は true か false で書いてください")
        return data

    def adult_declared(self):
        """設定ファイルに adult: true と書かれているか（値だけで決める）。"""
        return self.load_settings().get("adult") is True

    # --- フォルダと manifest ---
    def step_dir(self, step, create=True):
        d = self.dir / STEP_DIRS[step]
        if create:
            d.mkdir(parents=True, exist_ok=True)
        return d

    def records(self, step):
        mf = self.step_dir(step, create=False) / "manifest.jsonl"
        if not mf.exists():
            return []
        return [json.loads(l) for l in mf.read_text(encoding="utf-8").splitlines() if l.strip()]

    def add_record(self, step, rec):
        rec = dict(rec, time=now())
        with open(self.step_dir(step) / "manifest.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def find_record(self, step, file):
        name = Path(file).name
        for r in self.records(step):
            if r["file"] == name:
                return r
        raise StepError(f"{STEP_DIRS[step]}/manifest.jsonl に {name} の記録がありません")

    def rel(self, path):
        return Path(path).resolve().relative_to(self.dir.resolve()).as_posix()

    def abs(self, rel):
        return self.dir / rel

    # --- 工程の状態 ---
    @property
    def steps(self):
        return self.data["steps"]

    def get(self, step):
        return self.steps.get(step)

    def require(self, step, message):
        if not self.steps.get(step):
            raise StepError(message)
        return self.steps[step]

    def set_step(self, step, value, invalidates=()):
        """工程の結果を記録する。後の工程（invalidates）が残っていたら履歴へ移して消す。"""
        dropped = []
        for later in invalidates:
            if later in self.steps:
                self.data["history"].append({"step": later, "value": self.steps.pop(later),
                                             "reason": f"{step} を変更したため", "time": now()})
                dropped.append(later)
        if step in self.steps:
            self.data["history"].append({"step": step, "value": self.steps[step], "reason": "上書き", "time": now()})
        self.steps[step] = dict(value, time=now())
        self.save()
        return dropped

    # 工程の順番。前を変えたら後ろは作り直し
    ORDER = ["explore", "spec", "front", "turnaround", "export"]
    BASEBODY_ORDER = ["basebody-front", "basebody-turnaround", "basebody-export"]

    def later_than(self, step):
        if step in self.ORDER:
            i = self.ORDER.index(step)
            later = self.ORDER[i + 1:]
            # 正面像が変われば素体も作り直し
            if step in ("explore", "spec", "front"):
                later += self.BASEBODY_ORDER
            return later
        i = self.BASEBODY_ORDER.index(step)
        return self.BASEBODY_ORDER[i + 1:]

    def asymmetric(self):
        spec = self.get("spec") or {}
        return bool(spec.get("asymmetry"))

    def required_views(self):
        return ["right", "back"] + (["left"] if self.asymmetric() else [])

    def missing_faces(self):
        """まだ選んでいない顔の向き（顔は任意）。"""
        views = (self.get("turnaround") or {}).get("views", {})
        return [v for v in ("face_front", "face_right") if v not in views]

    def status(self):
        """各工程の状態と、次にすべきこと。"""
        s = self.steps
        if not s.get("explore"):
            nxt = "案出し（/char-explore）で原案を選ぶ"
        elif not s.get("spec"):
            nxt = "仕様（/char-spec）で配色・背面・左右を決める"
        elif not s.get("front"):
            nxt = "正面像（/char-front）を作って確定する"
        elif not all(v in (s.get("turnaround") or {}).get("views", {}) for v in self.required_views()):
            nxt = "横・背面（/char-turnaround）を作って選ぶ"
        elif not s.get("export"):
            nxt = "書き出し（/char-export）"
            if self.missing_faces():
                nxt += f"。顔（任意）はまだ選んでいない: {', '.join(self.missing_faces())}"
        else:
            nxt = "完了。必要なら素体（/char-basebody）"
        return {"id": self.id, "dir": str(self.dir), "brief": self.data.get("brief"),
                "steps": {k: v for k, v in s.items()}, "next": nxt}
