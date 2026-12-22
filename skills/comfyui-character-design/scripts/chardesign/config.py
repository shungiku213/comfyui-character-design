"""設定ファイル（プラグインの外）の読み書き。

場所: ~/.config/comfyui-character-design/config.json
環境変数 CHARDESIGN_CONFIG で別の場所を指定できる（テスト用）。

素体工程の指示文テンプレートは prompts.local.json（利用者が書く。リポジトリには入れない）。
環境変数 CHARDESIGN_PROMPTS で別の場所を指定できる（テスト用）。
"""
import copy
import json
import os
from pathlib import Path

CONFIG_DIR = Path(os.path.expanduser("~/.config/comfyui-character-design"))

DEFAULT_CONFIG = {
    "out_root": "~/Pictures/character_images",
    "venv_python": None,
    "sub": {
        # サブPC: Animagine XL 4.0（案出し・正面像）
        "url": "http://192.168.2.105:8188",
        "ckpt": "animagine",
        "controlnet": "openpose",
        # 姿勢は生成の前半で決まる。強く・長くかけると背景まで引っぱられて色がつきやすい
        "cn_strength": 0.7,
        "cn_end": 0.6,
    },
    "main": {
        # メインPC: Qwen-Image-Edit-2511（横・背面・顔・素体）
        "url": "http://127.0.0.1:8188",
        "launch_dir": "D:/ComfyUI_windows_portable",
        "unet": "qwen-image-edit-2511-Q4_K_M.gguf",
        "clip": "qwen_2.5_vl_7b_fp8_scaled.safetensors",
        "vae": "qwen_image_vae.safetensors",
        "lora_lightning": "Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors",
        "lora_angle": "qwen-image-edit-2511-multiple-angles-lora.safetensors",
        "angle_strength": 0.9,
        "shift": 3.1,
    },
}


def config_path():
    env = os.environ.get("CHARDESIGN_CONFIG")
    return Path(env) if env else CONFIG_DIR / "config.json"


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load():
    """既定値に設定ファイルの値を重ねて返す。ファイルがなければ既定値のみ。"""
    p = config_path()
    user = {}
    if p.exists():
        user = json.loads(p.read_text(encoding="utf-8"))
    return _merge(DEFAULT_CONFIG, user)


def overrides(cfg, base=None):
    """既定値と違う値だけを取り出す（設定ファイルには利用者が変えた値だけを書き、既定値の更新が効くようにする）。"""
    base = DEFAULT_CONFIG if base is None else base
    out = {}
    for k, v in cfg.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            d = overrides(v, base[k])
            if d:
                out[k] = d
        elif base.get(k, object()) != v:
            out[k] = v
    return out


def save(cfg):
    """既定値と違う値だけを書く。"""
    cfg = overrides(cfg)
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def out_root(cfg):
    return Path(os.path.expanduser(cfg["out_root"]))


PROMPTS_FILE = "prompts.local.json"
VARIANT_KEYS = ("prompt", "negative", "mode", "count")
PROMPTS_TEMPLATE = {"basebody": {"<バリアント名>": {"prompt": "", "negative": "", "mode": "fast", "count": 3}}}


def prompts_path():
    env = os.environ.get("CHARDESIGN_PROMPTS")
    return Path(env) if env else CONFIG_DIR / PROMPTS_FILE


def _prompts_guide(p):
    return (f"{p} に、利用者が定義するバリアントを書いてください。形式は "
            '{"basebody": {"<名前>": {"prompt": "<指示文>", "negative": "<任意>", '
            '"mode": "fast か final（任意）", "count": 3}}} です。prompt だけが必須です。')


def load_basebody_variants():
    """指示文テンプレートのバリアント一覧を読む。なければ空の雛形を作って案内し、止まる。"""
    p = prompts_path()
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(PROMPTS_TEMPLATE, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        raise ValueError(f"指示文テンプレートの雛形を作りました。{_prompts_guide(p)}")
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise ValueError(f"{p} を JSON として読めません: {e}")
    if not isinstance(data, dict) or set(data) - {"basebody"}:
        raise ValueError(_prompts_guide(p))
    variants = data.get("basebody")
    if not isinstance(variants, dict) or not variants:
        raise ValueError(_prompts_guide(p))
    for name, v in variants.items():
        if not isinstance(v, dict) or set(v) - set(VARIANT_KEYS):
            raise ValueError(f"{p} のバリアント {name} は {list(VARIANT_KEYS)} のキーで書いてください")
        if not isinstance(v.get("prompt"), str) or not v["prompt"].strip():
            raise ValueError(f"{p} のバリアント {name} に prompt（指示文）を書いてください")
        if v.get("negative") is not None and not isinstance(v["negative"], str):
            raise ValueError(f"{p} のバリアント {name} の negative は文字列で書いてください")
        if v.get("mode") is not None and v["mode"] not in ("fast", "final"):
            raise ValueError(f"{p} のバリアント {name} の mode は fast か final で書いてください")
        c = v.get("count")
        if c is not None and (isinstance(c, bool) or not isinstance(c, int) or c < 1):
            raise ValueError(f"{p} のバリアント {name} の count は1以上の整数で書いてください")
    return variants
