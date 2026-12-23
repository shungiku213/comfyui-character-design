# Qwen-Image-Edit-2511 で向きを変える

メインPC（RTX 5070 Ti・16GB）の ComfyUI で動かす。構成は GGUF Q4_K_M 本体＋Lightning LoRA（高速化）＋アングルLoRA（向きの指定）。
スクリプトは、ユーザーが作ったワークフロー `sanmenzu_qwen2511_gguf.json` と同じノード構成を組み立てている。

## 指示文
アングルLoRAの書式は `<sks> [水平の向き] [高さ] [距離]`。この順番と `<sks>` は変えない。

| 向き | 指示文 |
|---|---|
| 右横 | `<sks> right side view eye-level shot medium shot, plain white background` |
| 背面 | `<sks> back view eye-level shot medium shot, plain white background` |
| 左横 | `<sks> right side view eye-level shot medium shot, plain white background` |
| 顔・正面 | `<sks> front view eye-level shot close-up, plain white background` |
| 顔・右横 | `<sks> right side view eye-level shot close-up, plain white background` |

- **横向きには癖がある。** 高速設定では、「right side view」と書くと必ず画像の左を向いた絵（キャラの**左側**）になる（2キャラで12枚中12枚、2026-12-22）。向きを文で足しても安定しなかった（右横は最もよい文でも9枚中8枚、左横は3枚中1枚で、つま先だけ逆を向くこともあった）。そこで、この癖をそのまま使う。
  - 左横: 上の「右横」と同じ指示文で、そのまま作る。
  - 右横: 左右を反転した正面像から同じ指示文で作り、できた画像を反転して戻す（`graphs.MIRROR_VIEWS`）。小物の左右も正しくなる。
  - 顔・右横: 反転だと斜め向きになったので、末尾に `, the character faces the right edge of the image` を足して作る（3枚中3枚が真横）。
- 正しい向きは、右横と顔・右横が画像の右、左横が画像の左。通常設定の仕上げでは逆になることがあるので（2026-12-20）、`pick` で実際の向き（`--facing`）を受け取る。
- **ロゴは指示文では消せない。** 「ロゴ・文字のない無地の服と靴」と足しても、正面像の靴のマークが9枚中9枚に残った。正面像を選ぶときに防ぐ。
- **`plain white background` を外すと背景（街並み・石畳など）が描かれる**（2026-12-20 の試行で、外したら4枚すべてに背景が入った）。
- 距離は `wide shot` より `medium shot` がよい。`wide shot` は向きごとにキャラの大きさがばらつき、`medium shot` でも全身が入った（ユーザーの試行）。
- `close-up` は顔だけでなく胸元くらいまで入る。
- **入力の余白がそのまま効く。** 大きな帽子とブーツで高さの96%を占める正面像を渡したら、medium でも wide でも帽子の先と足が切れた。スクリプトは渡す前に、キャラが高さの85%以下になるよう白い余白を足す（`imaging.pad_for_edit`）。足したあとは帽子まで入った（2026-12-20）。
- 余白を足しても切れるときは `--distance wide`（全身の向きの距離を `wide shot` にする）。

## 設定
| 設定 | 高速（候補出し） | 通常（仕上げ） |
|---|---|---|
| Lightning LoRA | 使う | 使わない |
| ステップ / CFG | 4 / 1 | 40 / 4 |
| 1枚の時間（実測） | 約21秒（最初の1枚はモデル読み込みで約40秒） | **約300秒** |
| ネガティブ | 効かない（CFG 1） | 背景（`scenery` など）とロゴ（`logo` など） |

アングルLoRAの強さ 0.9、ModelSamplingAuraFlow の shift 3.1、CFGNorm 1.0、サンプラー euler / simple。
通常設定は時間がかかるので、高速で向きと構図を選んでから、選んだものだけ仕上げる。

## そろえ方のこつ
- 横も背面も素体も、**必ず確定した正面像から**作る。横から背面を作ると、ずれが積み重なる。
- 正面像の条件（全身・真正面・Aポーズ・白背景・腕や髪が胴体に重ならない・なびく髪や服が少ない）が整っているほど、横と背面がきれいに出る。
- 向きごとに身長が少し変わるのは、書き出し（export）で正面像の身長にそろえる。頭身そのものが変わっていたら作り直す。

## ローカル設定（利用者用）
アングルLoRAは外して使う（向きは変えないため）。

追加工程の指示文はプラグイン側に置かず、利用者が定義するバリアントとしてローカル設定に書く。キャラの `character-settings.json` に `adult: true` と書かれていることも前提になる。

- 置き場所: `~/.config/comfyui-character-design/prompts.local.json`（環境変数 `CHARDESIGN_PROMPTS` で変更可）
- 形式:
  ```json
  {
    "basebody": {
      "<バリアント名>": {
        "prompt": "<指示文>",
        "negative": "<任意。既定のQwenネガティブに追加される>",
        "mode": "fast か final（任意。既定は fast）",
        "count": 3
      }
    }
  }
  ```
- `prompt` だけが必須。未知のキーはエラーになる。
- ファイルがなければ、空の雛形（プレースホルダのみ）が作られ、置き場所と書き方が出力されて止まる。
- `--variant` の指定がなく、バリアントが1つだけならそれが使われる。複数あって指定がなければ一覧が出て止まる。
- 横・背面のネガティブにも、確定した正面のバリアントの `negative` が使われる。仕上げ（`--finalize`）でも、同じバリアントの現在の指示文とネガティブを使う。候補の記録に指示文は残らない。
- 服に隠れていた体の線はAIの推測。最終的な形は Blender で整える。
