---
description: 確定した正面像から横・背面・顔を作る（メインPC・Qwen）
argument-hint: <キャラID> [--target basebody]
---

comfyui-character-design スキルを読み、「4. 横・背面・顔」の手順で進めてください（`--target basebody` なら「追加: 素体」の3.）。

対象: $ARGUMENTS（キャラIDがなければ `list` で一覧を出して聞く）

- まず `status` で正面像（素体なら素体の正面）が確定していることを、`check --server main --start` でメインPCを確かめる。
- 高速設定で候補を出し、向きごとに良いものを選んでユーザーに見せる。仕上げ（1枚約5分）はユーザーが選んだものだけ、バックグラウンドで行う。
