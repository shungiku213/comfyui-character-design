# 環境の準備

## このPC（メインPC）
1. `python "<skill_dir>/scripts/run.py" setup` を1回実行する。
   - `~/.config/comfyui-character-design/venv/` に仮想環境を作り、Pillow を入れる。
   - `~/.config/comfyui-character-design/config.json` を作る（既にあれば値を保ったまま `venv_python` を書き足す）。
   - 設定ファイルには既定値と違う値だけが入る。既定値はプラグインの更新で変わることがある。
2. `config.json` の主な項目:
   - `out_root`: 保存先（既定 `~/Pictures/character_images`）
   - `sub.url`: サブPCの ComfyUI（例 `http://192.168.2.105:8188`）
   - `main.url`: メインPCの ComfyUI（`http://127.0.0.1:8188`）、`main.launch_dir`: ポータブル版のフォルダ（止まっていたら自動起動に使う）
   - モデルのファイル名（`sub.ckpt`, `sub.controlnet` は名前の一部でよい）
3. Qwen-Image-Edit-2511 の導入はユーザーのドキュメント「Qwen-Image-Edit-2511 導入手順（三面図用）」の通り（済み）。

## サブPC: ControlNet（OpenPose SDXL）の導入
正面像をAポーズに固定するために使う。骨格画像はスクリプトが描くので、プリプロセッサ（controlnet_aux などのカスタムノード）は不要。

| ファイル | 入手元 | ライセンス |
|---|---|---|
| `diffusion_pytorch_model.safetensors`（2.5GB） | [xinsir/controlnet-openpose-sdxl-1.0](https://huggingface.co/xinsir/controlnet-openpose-sdxl-1.0) | Apache 2.0 |

1. 上のファイルを落とし、`ComfyUI/models/controlnet/` に `controlnet-openpose-sdxl-1.0.safetensors` のように名前を変えて置く（名前に `openpose` が入っていれば、設定の `sub.controlnet` の既定値で見つかる）。
2. サブPCの ComfyUI を再起動する（`--listen` 付き）。
3. メインPCで `run.py check --server sub` を実行し、`missing` が空になることを確かめる。

注意:
- 同じリポジトリの `diffusion_pytorch_model_twins.safetensors` は別版。どちらか1つでよい。
- このモデルは SDXL base から作られている。Animagine XL 4.0 と組み合わせた生成物の商用利用は、Animagine 側のライセンスに従う。
- VRAM 8GB で Animagine と一緒に動く想定。足りないときは ComfyUI が自動でメモリに逃がす（遅くなる）。
