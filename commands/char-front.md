---
description: Aポーズの正面像を作って確定する（サブPC・ControlNet）
argument-hint: <キャラID> [枚数]
---

comfyui-character-design スキルを読み、「3. 正面像」の手順で進めてください。

対象: $ARGUMENTS（キャラIDがなければ `list` で一覧を出して聞く）

- まず `status` で仕様が決まっていることを、`check --server sub` でサブPCと ControlNet を確かめる。
- 候補を Read で確認し、良いものを挙げて、どれを正面像にするかユーザーに聞く。確定は `pick <id> front <file>`。
