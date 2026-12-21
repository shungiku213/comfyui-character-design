---
name: comfyui-character-design
description: オリジナルキャラの原案を Animagine XL 4.0（サブPCのComfyUI）で出し、Aポーズの正面像を確定してから、Qwen-Image-Edit-2511（メインPCのComfyUI）で横・背面・顔を作り、位置をそろえた三面図と色見本を書き出す。素体（無地の服・マネキン・水着）の三面図も追加で作れる。キャラ案出し、キャラデザイン、正面像、三面図、素体、VRoid用の資料作りを頼まれたときに使う。
---

# ComfyUI キャラクターデザイン

目的は **VRoid（や TRELLIS.2・Blender）で3Dモデルにするオリジナルキャラの資料を作ること**。
品質のばらつきを抑えるため、**正面像を1枚確定し、横・背面・顔はすべてその正面像から作る**。

## 工程と状態

キャラ1人につき1フォルダ（`<out_root>/<キャラID>/`）を作り、工程の結果を `character.json` に記録する。
前の工程が確定していないと次に進めない。前の工程を選び直すと、後の工程の確定は自動で取り消される（履歴に残る）。

| 工程 | コマンド | PC | 確定のしかた |
|---|---|---|---|
| 1. 案出し | `/char-explore` | サブ | `pick <id> explore <file>` |
| 2. 仕様 | `/char-spec` | – | `spec <id> ...`（ユーザーの確認後） |
| 3. 正面像 | `/char-front` | サブ | `pick <id> front <file>` |
| 4. 横・背面・顔 | `/char-turnaround` | メイン | `pick <id> turnaround <file>`（向きごと） |
| 5. 書き出し | `/char-export` | – | `export <id>` |
| 追加: 素体 | `/char-basebody` | メイン | `pick <id> basebody-front` → `turnaround --target basebody` → `export --target basebody` |

素体は通常の三面図と一続きにしない。正面像が確定していれば、いつでも追加で作れる。

どの工程から頼まれても、まず `status <id>` で今の状態と次にすべきことを確かめる。キャラIDが分からなければ `list`。

## スクリプトの実行

```
python "<skill_dir>/scripts/run.py" <サブコマンド> ...
```
- 初回だけ `python "<skill_dir>/scripts/run.py" setup` を実行する（`~/.config/comfyui-character-design/` に仮想環境を作って Pillow を入れ、設定ファイルを作る）。以後は run.py が自動でその仮想環境に切り替える。
- `python` が Microsoft Store を開くだけのスタブなら、python.org 版の Python を入れてもらう。
- 設定ファイル: `~/.config/comfyui-character-design/config.json`。既定値と違う値だけを書く（既定値は `scripts/chardesign/config.py`）。サブPCのIPが変わったら `{"sub": {"url": "..."}}` の形で書き換えてよい。
- 工程の最初に `check --server sub`（サブPCを使う工程）か `check --server main --start`（メインPCを使う工程）を実行する。メインPCの ComfyUI は止まっていれば自動で起動する。`missing` にモデルが出たら、ユーザーに伝えて止まる。
- 1回の実行が数分を超えるとき（通常設定の仕上げ、候補が多いとき）はバックグラウンドで実行し、途中の出力で進み具合を伝える。

## 守ること
- 既存のキャラクター名・作品名をタグに入れない。既存キャラにそっくりなデザインを狙わない（3Dモデルを販売する予定がある）。ユーザーが既存キャラ名を出したら、雰囲気の要素（髪型・配色・服の系統）に分けたタグに置き換え、そうしたことを伝える。
- レーティングは `safe`（スクリプトが強制する）。背景は白（スクリプトが白背景のタグ・指示を足す）。
- 画像を評価するときは必ず Read で実際に見る。スクリプトの自動チェック（`⚠`）は見切れ・背景の機械的な判定なので、それだけで合否を決めない。
- 生成物はメインPCの `out_root` にだけ残る（ComfyUI 側は PreviewImage の一時ファイル）。アップロードした元画像は各PCの `ComfyUI/input/claude/` に残るので、たまったら消すようユーザーに伝える。

---

## 1. 案出し（`/char-explore`）
最初に `references/animagine-prompting.md` を読む。

1. `new <id> --brief "<ユーザーの条件そのまま>"` でキャラを作る（IDは半角小文字・数字・`_`・`-`）。
2. 条件を「固定する要素」と「振る要素」に分け、互いに十分違う **8〜12パターン** を jobs.json にする（形式は下）。jobs.json は作業フォルダの外（%TEMP% など）に置く。
3. `explore <id> --jobs <jobs.json>`（各パターン2枚が既定）。
4. Read で全部見て、`references/review-checklist.md` の「原案」の観点で評価する。良い3〜5枚をファイル名と一言の特徴で挙げ、外れたパターンは理由を短く述べ、どれにするかユーザーに聞く。
5. 選ばれたら `pick <id> explore <file>`。

jobs.json:
```json
{"defaults": {"count": 2},
 "jobs": [{"name": "p01_ponytail_knight", "note": "ポニテ・銀髪・軽装騎士",
           "prompt": "1girl, solo, silver hair, high ponytail, blue eyes, light armor, cape, brown boots, smile, full body, standing, looking at viewer"}]}
```
- `name` は半角英数字と `_` だけ。各ジョブで `width`, `height`, `count`, `seed`, `negative`, `steps`, `cfg` を指定できる（ジョブの値 > defaults > コマンドライン）。
- `safe`・白背景・品質タグはスクリプトが足す（書いてあれば重複しない）。
- 大きな帽子・角・長いブーツなど上下に長いものは `"width": 768, "height": 1344`。

## 2. 仕様（`/char-spec`）
正面像に写らない部分や、向きによって変わる部分を、先に決めておく工程。

1. 原案を Read で見て、次をまとめてユーザーに見せる。
   - **配色タグ**: 髪・目・上着・中の服・下の服・ベルトや帯・靴・目立つ小物を、すべて色つきのタグにする（例: `silver hair, blue eyes, silver armor, beige tunic, brown belt, brown boots`）。色のないタグ（`haori` だけ等）は残さない。主な色が3〜4色に収まっているかも伝える。
   - **ベースタグ**: 色以外のキャラ固有のタグ（髪型・服の形・小物）。表情・ポーズ・向き・背景のタグは入れない（スクリプトも除く）。
   - **背面**: 後ろ髪や服の背中側の形（例: ポニーテールが背中の中ほどまで、背中に交差したベルト）。原案で見えない部分は提案して決めてもらう。
   - **左右非対称の要素**: 片側だけの髪飾り・ポケットなどが**キャラ自身の**どちらの側か。なければ「なし」。
   - **年齢設定**: ユーザーが決めた整数。決まっていなければ未記録のままでよい（素体の `swimsuit` だけが作れなくなる）。Claude が推測で埋めない。
   - 年齢設定が、条件（`brief`）・仕様・原案の見た目と食い違わないかを**ここで1回だけ**確かめる（例: 18歳以上とあるのに、条件に中学生とある、幼い体型で描かれている）。食い違うときはユーザーに伝え、そのまま記録するなら `--age-conflict "<理由>"` を付ける。
2. ユーザーが確認したら記録する:
   ```
   spec <id> --palette "<配色タグ>" --base "<ベースタグ>" --back "<背面>" --asym "left: hair clip; right: pocket" --age 24
   ```
   ユーザーが自分で書く場合は、`spec <id> --init` でキャラのフォルダに `character-settings.json` の雛形を作る。書き終わったら内容を読んで上の観点で確かめ、`spec <id>` で記録する（コマンドの指定があればそちらが優先）。
   記録し直すと、年齢だけの変更でも正面像より後の確定は取り消される。
   非対称の要素があると、横は右と左の両方が必要になる。

## 3. 正面像（`/char-front`）
サブPCに ControlNet（OpenPose SDXL）が必要。`check --server sub` の `missing` に controlnet が出たら、`references/setup.md` の手順をユーザーに案内して止まる。

1. `front <id>`（既定6枚）。プロンプトは「人数 → safe → 配色タグ → ベースタグ → 正面の定型（全身・真正面・無表情）→ 白背景 → 品質」の順にスクリプトが組む。Aポーズの骨格画像はスクリプトが描いて ControlNet に渡す。
2. Read で全部見て、`references/review-checklist.md` の「正面像」で確認する。正面像は横・背面・素体すべての元なので、妥協しない。
3. 外れが多いとき:
   - 色が違う → 効いていない色を `spec` の配色タグで `(red obi:1.2)` のように重みづけして記録し直す（記録し直すと、それより前に作った候補は選べなくなるので作り直す）。
   - 背景に色がつく → 別の候補を選ぶ。ControlNet を強めると背景に色がつきやすい（既定は強さ0.7・前半60%だけ）。シードによっては何度でも色がつくので、そのシードは捨てる。
   - Aポーズにならない → `--cn-strength 0.85 --cn-end 0.8`。背景に色がつきやすくなるので候補を多めに。
   - 帽子や頭飾りが上端にかかる → `--headroom 0.05`（骨格を下げて頭上を空ける）。上下に長いデザインは `--width 768 --height 1344`。
   - 今回だけタグを足す → `--extra "tag1, tag2"`。
   - 頭上か足元の余白が少ない（`⚠`）ものも使えるが、横・背面で切れやすい（スクリプトが Qwen に渡す前に余白を足すが、元の余白が多いほど安全）。
4. ユーザーと決めたら `pick <id> front <file>`。

## 4. 横・背面・顔（`/char-turnaround`）
メインPCの Qwen-Image-Edit-2511 で、**確定した正面像から**向きを変える。横から背面を作るような孫引きはしない（スクリプトが常に正面像を入力にする）。

1. 候補（高速設定: 1枚約20秒）: `turnaround <id>`。既定でシード3つ × 必要な向き（右横・背面、非対称なら左横も）＋顔（正面・右横）。各シードで全部の向きを同じシードで作る。
   - 向きを絞るとき: `--views back` / `--views right,back`。候補を増やすとき: `--seeds 5`。
   - 正面像はスクリプトが頭上・足元に白い余白を足してから渡す（`_source_*.png`）。Qwen は入力の構図を保つので、余白がないと頭や足が切れる。
   - それでも頭・足が切れる候補ばかりなら `--distance wide`。
2. Read で全部見て、`references/review-checklist.md` の「横・背面」で確認する。向きごとに一番良いものを選んで、ユーザーに見せる（シードがそろっていなくてよい）。
3. 仕上げ（通常設定: 1枚**約5分**）: `turnaround <id> --finalize <file> [<file> ...]`。同じ向き・シードで描き直し、細部がきれいになる。時間がかかるので、選んだものだけにし、バックグラウンドで実行する。仕上げで崩れることもあるので、仕上げ後も Read で確認する。
4. 向きごとに `pick <id> turnaround <file>`。高速のままでも選べるが、警告が出る。

## 5. 書き出し（`/char-export`）
`export <id>` で `04_export/` に次を作る。作ったら `sheet.png`・`sheet_guides.png`・`palette.png` を Read で確認し、結果をユーザーに伝える。
- `front.png`, `right.png`, `back.png`（, `left.png`）: 同じキャンバス・同じ身長・同じ足元位置にそろえた画像（Blenderの下絵に使える）
- `sheet.png`: 横に並べた三面図。`sheet_guides.png`: 頭頂から足裏を8等分した線入り（向きごとの高さのずれを見る）
- `face_front.png`, `face_right.png`: 顔のアップ
- `palette.png`: 正面像から取った色見本と配色タグ
- `export.json`: 使った画像・シード・設定

身長は正面像に合わせてそろえるので、横や背面で頭身が変わっている（脚が短いなど）と線がずれる。その場合はその向きを作り直す。

## 追加: 素体（`/char-basebody`）
TRELLIS.2 や Blender で体から作るときだけ。VRoid だけなら不要。

| 種類 | 内容 | 作れるキャラ |
|---|---|---|
| `plain_clothes`（既定） | 無地のTシャツと膝丈のショートパンツ。頭身・肩幅・手足の長さの資料 | すべて |
| `mannequin` | 顔も髪もない灰色の人台。通常設定だけ（1枚約5分、既定2枚） | すべて |
| `swimsuit` | 無地の競技用ワンピース水着 | 仕様に18歳以上と記録され、食い違いの記録がないキャラ |

- 年齢の判定は仕様の記録を使ってスクリプトが行う。毎回見直さなくてよい。ただし `swimsuit` で、着衣の正面像が年齢の記録と明らかに違って見えるときは、作らずに理由を伝える。
- `swimsuit` が断られた後に、年齢の数字だけを変えて作り直さない。デザインごと見直すなら仕様からやり直す。
- 指示文を「服を脱がせる」形に変えない（裸の人体になる）。

1. `basebody <id> [--variant <種類>]`。`mannequin` で灰色の人台にならなかった画像は、スクリプトが保存しない（`[ng]`）。
2. **必ず Read で全部見る。** 体型と頭身が着衣の正面像と合うか、`references/review-checklist.md` の「素体」に反する描写がないかを確かめる。灰色の裸体はスクリプトでは見分けられない。裸や体の細部が描かれたものは選ばず、ファイルを消してよいかユーザーに聞く。2回続けて使えるものがなければ、その種類はやめて `plain_clothes` をすすめる。
   高速設定の候補は `basebody <id> --finalize <file>` で仕上げ、もう一度見てから `pick <id> basebody-front <file>`。
3. `turnaround <id> --target basebody`（右横・背面のみ。顔は作らない）→ 確認 → 仕上げ → `pick <id> basebody-turnaround <file>`。
4. `export <id> --target basebody` で `basebody/export/` に書き出す。`overlay_clothed.png`（着衣の正面像と重ねた画像）で頭・肩・腰・足の位置が合うか確かめる。
5. 販売するときは、販売サイトごとの年齢制限や掲載ルールを確認するよう伝える。

## うまくいかないとき
- 接続できない: エラーの確認項目を伝える。サブPCは `--listen` 付きで起動しているか、IPが変わっていないか。
- Qwen の出力に背景が入る: 指示文の末尾の `plain white background` は消さない。通常設定ならネガティブ（背景系）も効く。
- 横向きで脚が重なる・体がねじれる: シードを変えて作り直す。
- `right side view` は**キャラの右側**が見える向き。左右の小物が仕様と逆なら、`right` と `left` を入れ替えて作る。
- 正面像を選び直すと、横・背面・書き出し・素体の確定はすべて取り消される（作り直しが必要）。
