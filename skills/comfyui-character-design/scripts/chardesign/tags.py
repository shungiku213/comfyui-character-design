"""Danbooruタグ（カンマ区切り）の操作。"""
import re

LEAD_TAGS = {"1girl", "1boy", "2girls", "2boys", "1other", "solo", "safe", "sensitive"}
QUALITY_TAGS = ["masterpiece", "high score", "great score", "absurdres"]
BACKGROUND_TAGS = ["(white background:1.2)", "(simple background:1.2)"]


def split(s):
    return [t.strip() for t in (s or "").split(",") if t.strip()]


def bare(t):
    """(side view:1.2) → side view。重みと括弧を外して小文字にする。"""
    t = t.strip()
    while t[:1] in "([{" and t[-1:] in ")]}":
        t = t[1:-1].strip()
    if ":" in t:
        head, _, tail = t.rpartition(":")
        try:
            float(tail)
            t = head
        except ValueError:
            pass
    return t.strip("()[]{} ").lower()


def remove(tags, names):
    rm = {bare(n) for n in names}
    return [t for t in tags if bare(t) not in rm]


def compose(*groups, drop=()):
    """タググループを順に並べ、同じタグは最初に出たものだけ残す（重みつきでも同じタグとみなす）。
    前のグループほど強く効くので、確実に効かせたい要素を先のグループに入れる。"""
    seen = {bare(d) for d in drop}
    out = []
    for g in groups:
        for t in (split(g) if isinstance(g, str) else g):
            b = bare(t)
            if b and b not in seen:
                seen.add(b)
                out.append(t)
    return ", ".join(out)


def strip_frame(prompt, extra_drop=()):
    """プロンプトから人数・レーティング・品質・背景のタグを除き、キャラ固有のタグだけにする。"""
    frame = set(LEAD_TAGS) | {bare(t) for t in QUALITY_TAGS + BACKGROUND_TAGS} | {"newest"}
    frame |= {bare(t) for t in extra_drop}
    return [t for t in split(prompt) if bare(t) not in frame]


_COLOR = (r"(?:(?:light|dark|pale) )?(?:red|blue|green|yellow|orange|pink|purple|black|white|gray|grey|silver|gold|"
          r"golden|brown|blonde|beige|navy|aqua|teal)")
_HAIR = re.compile(rf"({_COLOR}) hair")
_HAIR_ACCESSORY = re.compile(rf"({_COLOR}) (?:hair (?:tie|ribbon|bow|band|clip|ornament|flower)|"
                             r"scrunchie|hairband|hairclip|hairpin|headband)s?")


def bleeding_hair_accessories(prompt):
    """髪と違う色がついた髪の小物のタグ。小物の色は髪ににじみやすい（2026-12 のテスト）。"""
    items = split(prompt)
    hair = {m.group(1) for m in (_HAIR.fullmatch(bare(t)) for t in items) if m}
    if not hair:
        return []
    hits = ((t, _HAIR_ACCESSORY.fullmatch(bare(t))) for t in items)
    return [t for t, m in hits if m and m.group(1) not in hair]
