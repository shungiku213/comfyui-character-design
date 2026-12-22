# Animagine XL 4.0 プロンプト資料

## タグの並び順
Animagine XL 4.0はDanbooruタグで学習されています。次の順に、カンマ区切りの英語タグで書きます。

```
<人数・性別>, <キャラ名>, <作品名>, <レーティング>, <一般タグ>, <品質タグ>
```

- 人数・性別: `1girl` / `1boy` と `solo`
- キャラ名・作品名: **使わない**（オリジナルキャラを作り、3Dモデルとして販売する前提のため、既存キャラや作品のタグは入れない）
- レーティング: `safe` を入れる
- 品質タグ（末尾）: `masterpiece, high score, great score, absurdres`
- 年代タグ（任意）: `newest`（最近の絵柄に寄る）

## 推奨設定
| 項目 | 値 |
|---|---|
| サンプラー | `euler_ancestral` |
| ステップ | 25〜28 |
| CFG | 4〜7（既定は5） |
| 解像度 | 832×1216（全身の縦長）、768×1344（上下に長いデザイン） |

その他にSDXLで使える解像度: 896×1152, 1152×896, 768×1344, 1344×768, 640×1536, 1536×640

## ネガティブ（既定値）
```
lowres, bad anatomy, bad hands, text, error, missing finger, extra digits, fewer digits, cropped, worst quality, low quality, low score, bad score, average score, signature, watermark, username, blurry, logo, brand logo, brand name, scenery, outdoors, landscape, tree, rock, sky, cloud, building, aura, magic circle, energy, swirl, special effects, light particles
```
後半の `scenery` 以降は白背景を守るための背景・エフェクト系。デザインとして竜の装飾や光る杖などがほしい場合は、該当タグを抜いた全文をジョブの `negative_replace` に書く（`negative` は既定値に足すだけで、外すことはできない）。

## 目的ごとの定型タグ

### 全身の立ち絵（キャラ案出し）
```
full body, standing, looking at viewer, (white background:1.2), (simple background:1.2)
```
足先まで写したいときは `shoes` や `boots` などの靴タグも入れる（足元が切れにくくなる）。

**上下に長い要素があるときは 768×1344 を使う。** 大きな帽子（`witch hat` など）、高い髪飾りや角、長いブーツ、長い杖を持つデザインは、832×1216 だと帽子の先や足先が切れやすい（魔女の案で帽子とブーツの両方が切れた例あり）。

### 白背景を守る
- **和風・魔法系・ファンタジー系は背景が入りやすい**（木・岩・渦・竜のようなエフェクトなど）。実際に8枚中3枚（魔女1、和風2）で背景が入った。
- 既定のネガティブに背景・エフェクト系のタグを入れてある。それでも入る場合は、背景の重みを `(white background:1.3)` まで上げる。
- `witch`, `onmyoji`, `miko` のように、背景や儀式の場面と結びつきやすいタグは、服のパーツのタグ（`witch hat`, `robe`, `hakama` など）に分解すると背景が入りにくい。
- `magic`, `spell`, `casting` のような動作を表すタグは避け、`holding staff` のように持ち物で表す。

### 正面像（/char-front）
スクリプトが次の形に組む。Claude が書くのは `spec` の配色タグとベースタグだけ。
```
1girl, solo, safe, <配色タグ>, <ベースタグ>, full body, standing, straight-on, looking at viewer, expressionless, closed mouth, (white background:1.2), (simple background:1.2), <品質タグ>
```
- ベースタグに表情・ポーズ・向き・風のタグ（`smile`, `open mouth`, `wind`, `floating hair`, `from side` など）があっても、スクリプトが除く。
- ネガティブに、なびく髪・服、横向き、影、武器・持ち物を足している（持ち物は3Dでは別パーツにするため）。
- Aポーズ（腕を体から少し離す）は ControlNet の骨格で決める。Animagine には効きの強い A-pose のタグがない。
- 白背景は正面像だけ `(white background:1.3)` に強めている。

### ControlNet（OpenPose）の試行結果（2026-12-20、魔女のキャラ）
- 骨格を頭頂6%〜足裏95%に置いたら、帽子が上端、ブーツが下端にかかった。今は頭頂12%〜足裏88%（`pose.py` の DEFAULT_TOP / DEFAULT_BOTTOM）。
- 強さ0.85・終わり0.9 だと、4枚中1〜2枚で背景が黒・紺・灰色になった（黒い骨格画像に引っぱられる）。ネガティブに black background などを足しても直らなかった。
- 強さ0.7・終わり0.6（前半だけ効かせる）＋白背景1.3 にしたら、8枚中7枚が白背景。姿勢（真正面・腕を少し離す）は保たれた。残りの1枚は、どの設定でも背景に色がつくシードだった。
- 正面像では Animagine の判断より配色タグを優先させたいので、配色タグは必ずベースタグより前に来る。

## VRoidで再現しやすいデザインにするために
3Dモデルにすることを前提に、次の点を意識します。
- 髪: 束の形が分かりやすいデザインがよい（`ponytail`, `twintails`, `bob cut`, `hair over one eye` など）。細かいアホ毛が大量にある髪や、複雑な編み込みは難しい
- 服: 体に沿った服、シンプルな上着、スカート、ズボン。大きなマント・ひらひらした装飾が多い服・鎧は後から別パーツで作る必要がある
- 色: 3〜4色に絞ると、テクスチャを塗りやすく見た目もまとまる
- 左右非対称のデザインは1〜2点にとどめる

## 細い髪の要素は効きにくい
- 三つ編みなどの細い要素は、長い髪に埋もれて出ないことが多い（`side braid` が出ずにただのロングヘアになった例あり）。
- `single braid` や `(side braid:1.2)` のように重みをつけ、髪型タグをプロンプトの前の方に置く。
- それでも出ない場合は `braided ponytail`, `twin braids`, `crown braid` のような目立つ形に変える。VRoidでも太い束の方が作りやすい。

## タグ辞書（ワイルドカード用の候補）
### 髪型
short hair, medium hair, long hair, very long hair, bob cut, ponytail, high ponytail, side ponytail, twintails, low twintails, braid, single braid, side braid（重み1.2推奨）, twin braids, braided ponytail, crown braid, hair bun, double bun, wavy hair, straight hair, messy hair, hime cut, blunt bangs, swept bangs, hair over one eye, ahoge

### 髪色
black hair, brown hair, blonde hair, silver hair, white hair, grey hair, red hair, pink hair, orange hair, blue hair, light blue hair, green hair, purple hair, two-tone hair, gradient hair, streaked hair

### 目の色
blue eyes, red eyes, green eyes, purple eyes, yellow eyes, brown eyes, aqua eyes, heterochromia

### 服装（テーマ別）
- ファンタジー: adventurer, cloak, leather armor, tunic, belt pouch, boots, gloves, witch hat, robe
- 学園・現代: school uniform, serafuku, blazer, hoodie, jacket, t-shirt, pleated skirt, shorts, pants, sneakers
- SF: bodysuit, pilot suit, techwear, headgear, mechanical parts, visor
- 和風: japanese clothes, kimono, haori, hakama, obi
- その他: maid, military uniform, sailor collar, apron, scarf, necktie, ribbon

### 小物（服装に添える）
hairclip, hair ribbon, headband, earrings, choker, glasses, hat, beret, bag, satchel, gauntlets, thighhighs, knee boots

### 体型・雰囲気
petite, tall, slim, muscular, smile, serious, expressionless, smug, confident

## 生成例から分かったこと（2026-12-13 のテスト）
案出し20枚・詰める7枚・タグだけの三面図8枚の結果から。

### うまくいったこと
- 白背景と全身は、既定のネガティブと `(white background:1.2), (simple background:1.2)` で20枚すべて守られた。
- パーツごとに色をタグで固定する方法がよく効いた（8枚中7枚で配色が保たれた）。

### 崩れやすいもの
- **持ち物**: 弓や杖は形が崩れやすい（弓2枚・杖1枚で崩れた）。武器や杖は3Dでは別パーツ（TRELLIS.2やBlender）で作るので、立ち絵では「持っていること」が分かれば十分。デザインの判断に影響しないなら、持ち物なしで出す方がキャラ本体の評価がしやすい。
- **指定していない武器**: 獣耳の案で大剣が出た。武器がいらないときは、ネガティブに `weapon, sword, holding weapon` を足す。
- **タグだけの三面図**: Animagine に1枚で3方向を描かせる方法は、向きがそろわない（正面＋背面3つになる等）。そのため三面図は Qwen-Image-Edit で正面像から作る方式に変えた（`qwen-edit.md`）。

### 髪型タグの出方
- `side ponytail`: ツインテールのように2本出ることがある（2枚中1枚）。1本にしたいときは `one side up` を試すか、ネガティブに `twintails` を入れる。
- `braided ponytail`: 後ろで結んだ三つ編みより、横に流した三つ編みとして出やすい（2枚中2枚）。`single braid, hair over shoulder` との違いをユーザーに見せて選んでもらう。後ろ姿は工程4の背面で確かめる。

### 所要時間（RTX 3060 Ti）
- 832×1216・28ステップ: 1枚あたり約17〜19秒

## ロゴ・商標を避ける
- 靴は `plain white sneakers`、`plain black loafers` のように `plain` をつける。`white sneakers` だけだと、既存ブランドに似たハイカットやマークが出た（2026-12-20）。同じシード4つで比べると、`plain` をつけた4枚はどれも側面が無地だった（2026-12-22）。
- 既定のネガティブに `logo, brand logo, brand name` が入っている。紋章のあるデザインを消さないよう、`emblem` は入れていない。

## 髪の小物の色
- 髪ゴムやリボンの色は、髪ににじみやすい。銀髪のキャラで `red hair ties` は6枚中6枚で髪に赤が混ざり、`black hair ties` と `(silver hair:1.2)` でも多くの候補で毛先が黒くなった（2026-12-20）。
- 色タグを外して `hair ties` だけにし、色は後で VRoid で塗るか、髪と同じ色にする。
