#!/usr/bin/env python3
"""chardesign の入口。標準ライブラリだけで動く部分（setup と仮想環境への切り替え）をここに置く。

  python run.py setup          仮想環境を作って Pillow を入れ、設定ファイルを用意する（最初に1回）
  python run.py <サブコマンド>   設定ファイルの venv_python で chardesign.cli を実行する
"""
import json
import os
import subprocess
import sys
import venv
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from chardesign import config  # noqa: E402  （標準ライブラリだけを使うモジュール）

REQUIREMENTS = ["pillow>=10"]


def setup():
    cfg = config.load()
    vdir = config.config_path().parent / "venv"
    py = vdir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py.exists():
        print(f"[setup] 仮想環境を作ります: {vdir}")
        venv.EnvBuilder(with_pip=True).create(vdir)
    print("[setup] " + ", ".join(REQUIREMENTS) + " を入れます")
    subprocess.check_call([str(py), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *REQUIREMENTS])
    cfg["venv_python"] = str(py)
    path = config.save(cfg)
    print(json.dumps({"config": str(path), "venv_python": str(py),
                      "sub_url": cfg["sub"]["url"], "main_url": cfg["main"]["url"]}, ensure_ascii=False))


def main():
    if sys.argv[1:2] == ["setup"]:
        return setup()
    cfg = config.load()
    vpy = cfg.get("venv_python")
    try:
        import PIL  # noqa: F401
    except ImportError:
        # 一度切り替えたのにまだ Pillow がない（venv が壊れている）ときは、繰り返さずに止める
        if os.environ.get("CHARDESIGN_REEXEC") or not vpy or not Path(vpy).exists():
            sys.exit("[error] Pillow がありません。`python run.py setup` を実行してください。")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", CHARDESIGN_REEXEC="1")
        sys.exit(subprocess.call([vpy, str(Path(__file__).resolve()), *sys.argv[1:]], env=env))
    from chardesign import cli
    cli.main()


if __name__ == "__main__":
    main()
