---
description: 確定した正面像から素体（無地の服・マネキン・水着）の正面を作る（追加の工程）
argument-hint: <キャラID> [plain_clothes|mannequin|swimsuit]
---

comfyui-character-design スキルを読み、「追加: 素体」の手順で進めてください。

対象: $ARGUMENTS（キャラIDがなければ `list` で一覧を出して聞く）

- 通常の三面図とは別の、追加の工程です。正面像が確定していれば、三面図が終わっていなくても作れます。
- 種類の指定がなければ `plain_clothes`（無地のTシャツと短パン）で作ります。
- `swimsuit` は、仕様に18歳以上と記録されたキャラだけです。スクリプトが止めたら、理由と `plain_clothes`・`mannequin` を使えることを伝えてください。
- 候補は必ず Read で全部見てから選びます。
- 素体の正面を確定したら、横・背面は `/char-turnaround <id> --target basebody`、書き出しは `/char-export <id> --target basebody` で続けられることを伝える。
