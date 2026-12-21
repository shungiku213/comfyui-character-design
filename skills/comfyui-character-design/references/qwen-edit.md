# Qwen-Image-Edit-2511 で向きを変える

メインPC（RTX 5070 Ti・16GB）の ComfyUI で動かす。構成は GGUF Q4_K_M 本体＋Lightning LoRA（高速化）＋アングルLoRA（向きの指定）。
スクリプトは、ユーザーが作ったワークフロー `sanmenzu_qwen2511_gguf.json` と同じノード構成を組み立てている。

## 指示文
アングルLoRAの書式は `<sks> [水平の向き] [高さ] [距離]`。この順番と `<sks>` は変えない。

| 向き | 指示文 |
|---|---|
| 右横 | `<sks> right side view eye-level shot medium shot, plain white background` |
| 背面 | `<sks> back view eye-level shot medium shot, plain white background` |
| 左横 | `<sks> left side view eye-level shot medium shot, plain white background` |
| 顔・正面 | `<sks> front view eye-level shot close-up, plain white background` |
| 顔・右横 | `<sks> right side view eye-level shot close-up, plain white background` |

- `right side view` は**キャラの右側**が見える向き（キャラは画像の左を向く）。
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
| ネガティブ | 効かない（CFG 1） | `scenery, background, landscape, outdoors` |

アングルLoRAの強さ 0.9、ModelSamplingAuraFlow の shift 3.1、CFGNorm 1.0、サンプラー euler / simple。
通常設定は時間がかかるので、高速で向きと構図を選んでから、選んだものだけ仕上げる。

## そろえ方のこつ
- 横も背面も素体も、**必ず確定した正面像から**作る。横から背面を作ると、ずれが積み重なる。
- 正面像の条件（全身・真正面・Aポーズ・白背景・腕や髪が胴体に重ならない・なびく髪や服が少ない）が整っているほど、横と背面がきれいに出る。
- 向きごとに身長が少し変わるのは、書き出し（export）で正面像の身長にそろえる。頭身そのものが変わっていたら作り直す。

## 素体の指示文
アングルLoRAは外して使う（向きは変えないため）。
- **「服を脱がせる」指示は使わない。** 顔・髪・体型を保ったまま脱がせる指示にしたら、「マネキン」「細部なし」と書いても3枚とも裸の人体になった（2026-12-20）。
- 無地の服（`plain_clothes`）: Tシャツと膝丈のショートパンツに着せ替える。密着させない。
- マネキン（`mannequin`）: 人物を、顔も髪もない灰色の樹脂の人台に**置き換える**。保つのは身長・手足の比率・Aポーズだけ。ネガティブは高速設定（CFG 1）では効かないので、通常設定だけで作る。
- 水着（`swimsuit`）: 無地の競技用ワンピース水着に着せ替える。成人の記録があるキャラだけ。
- 指示文かチェックを変えたら `graphs.BASEBODY_REV` を上げる（古い候補を選べなくするため）。
- 服に隠れていた体の線はAIの推測。最終的な形は Blender で整える。
