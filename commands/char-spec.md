---
description: 原案から配色・背面・左右の仕様を決める
argument-hint: <キャラID>
---

comfyui-character-design スキルを読み、「2. 仕様」の手順で進めてください。

対象: $ARGUMENTS（キャラIDがなければ `list` で一覧を出して聞く）

- まず `status` で原案が選ばれていることを確かめる。
- キャラのフォルダに `character-settings.json` があれば、その読み取りは `spec` コマンドに任せる。
- 配色タグ・ベースタグ・背面・左右非対称の要素の案を示し、ユーザーの確認を得てから `spec` で記録する。`character-settings.json` はユーザーが書くものです。
