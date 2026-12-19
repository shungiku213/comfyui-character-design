"""設定ファイル（プラグインの外）の読み書き。

場所: ~/.config/comfyui-character-design/config.json
環境変数 CHARDESIGN_CONFIG で別の場所を指定できる（テスト用）。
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
