---
description: 確定した正面像から素体（マネキン・水着）の正面を作る（追加の工程）
argument-hint: <キャラID> [mannequin|swimsuit|mannequin_shorthair]
---

comfyui-character-design スキルを読み、「追加: 素体」の手順で進めてください。

対象: $ARGUMENTS（キャラIDがなければ `list` で一覧を出して聞く）

- 通常の三面図とは別の、追加の工程です。正面像が確定していれば、三面図が終わっていなくても作れます。
- 成人と分かる体型のキャラであることが前提です。そうでなければ作らず、理由を伝えてください。
- 素体の正面を確定したら、横・背面は `/char-turnaround <id> --target basebody`、書き出しは `/char-export <id> --target basebody` で続けられることを伝える。
