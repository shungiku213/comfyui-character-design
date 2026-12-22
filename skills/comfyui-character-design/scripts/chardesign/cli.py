"""コマンドライン。工程ごとのサブコマンドを持つ。

  new / status / list / check
  explore      サブPC  案出し（txt2img）
  spec                 配色・背面・左右の仕様を記録
  front        サブPC  Aポーズの正面像（ControlNet OpenPose）
  turnaround   メインPC 横・背面・顔（Qwen-Image-Edit-2511）
  basebody     メインPC 素体の正面（追加の工程）
  pick                 候補を選んで確定する
  export               位置合わせ・三面図・色見本の書き出し
"""
import argparse
import io
import json
import random
import sys
from pathlib import Path

from . import comfy as cf
from . import config, graphs, tags
from .character import ADULT_AGE, SETTINGS_FILE, SETTINGS_TEMPLATE, Character, StepError

FRONT_TAGS = "full body, standing, straight-on, looking at viewer, expressionless, closed mouth"
FRONT_DROP = ("smile", "grin", "open mouth", "looking back", "looking away", "from side", "from behind",
              "dynamic pose", "action pose", "wind", "floating hair", "arms up", "hand on hip", "waving",
              "multiple views", "reference sheet")
RATING_DROP = ("sensitive", "nsfw", "explicit", "questionable")


def out(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=1))


def framed(prompt, extra_drop=()):
    """プロンプトを「人数 → safe → 本文 → 白背景 → 品質」の形にそろえる（レーティングは safe に固定）。"""
    t = tags.split(prompt)
    lead = []
    while t and tags.bare(t[0]) in tags.LEAD_TAGS:
        lead.append(t.pop(0))
    lead = [x for x in lead if tags.bare(x) not in RATING_DROP and tags.bare(x) != "safe"] or ["1girl", "solo"]
    body = tags.strip_frame(", ".join(t), extra_drop=RATING_DROP + tuple(extra_drop))
    return tags.compose(lead, ["safe"], body, tags.BACKGROUND_TAGS, tags.QUALITY_TAGS)


def seeds(seed, n):
    base = random.randint(0, 2**32 - 1) if seed is None or seed < 0 else seed
    return [(base + i) % 2**32 for i in range(n)]


def job_negative(p):
    """ジョブの negative は既定値に足す。既定値ごと置き換えたいときだけ negative_replace を使う。"""
    return tags.compose(p.get("negative_replace") or graphs.DEFAULT_NEGATIVE, p.get("negative") or "")


def save_candidate(ch, step, name, data, rec, full_body=True, mannequin=False, ref=None):
    """画像を保存して自動チェックし、manifest に記録する。
    顔のアップ（full_body=False）は端で切れるのが正しいので、アップになっているかだけを調べる。
    ref に高速版のファイル名を渡すと、仕上げで構図や左右が変わっていないかも調べる。
    mannequin=True のとき、灰色の人台になっていない画像は保存せず None を返す。"""
    from PIL import Image
    from . import imaging
    if mannequin:
        mat = imaging.check_material(Image.open(io.BytesIO(data)))
        if mat["issues"]:
            print(f"[ng] {name} は保存しません  {' / '.join(mat['issues'])}", flush=True)
            return None
        rec = dict(rec, material=mat)
    d = ch.step_dir(step)
    path = d / f"{name}.png"
    n = 1
    while path.exists():
        path = d / f"{name}_{n}.png"
        n += 1
    path.write_bytes(data)
    img = Image.open(io.BytesIO(data))
    chk = imaging.check(img) if full_body else imaging.check_face(img)
    if ref and (d / ref).exists():
        cmp = imaging.compare_pose(Image.open(d / ref), img, side=rec.get("view") in graphs.FACING)
        chk = dict(chk, compare=dict(cmp, ref=ref), issues=chk["issues"] + cmp["issues"])
    rec = ch.add_record(step, dict(rec, file=path.name, check=chk))
    # 案出しは構図を問わないので、余白の少なさは1枚ずつ出さない（最後にまとめて出す）
    shown = [i for i in chk["issues"] if step != "explore" or i != imaging.MARGIN_ISSUE]
    warn = f"  ⚠ {' / '.join(shown)}" if shown else ""
    print(f"[ok] {path}  seed={rec.get('seed')}  {rec.get('seconds')}s{warn}", flush=True)
    return path


# --- サーバー ---
def sub_server(cfg):
    c = cf.Comfy(cfg["sub"]["url"], "サブPC")
    c.require()
    return c


def main_server(cfg):
    c = cf.Comfy(cfg["main"]["url"], "メインPC")
    cf.ensure_main_running(c, cfg["main"].get("launch_dir"))
    return c


def cmd_check(a, cfg):
    res = {}
    for key, label in (("sub", "サブPC"), ("main", "メインPC")):
        if a.server not in ("all", key):
            continue
        c = cf.Comfy(cfg[key]["url"], label)
        if key == "main" and a.start:
            cf.ensure_main_running(c, cfg["main"].get("launch_dir"))
        r = {"url": c.url, "alive": c.alive()}
        if r["alive"]:
            st = c.stats()
            dev = (st.get("devices") or [{}])[0]
            r.update(comfyui=st.get("system", {}).get("comfyui_version"), gpu=dev.get("name"),
                     vram_free_MB=int(dev.get("vram_free", 0) / 1048576))
            missing = []
            wanted = ([("CheckpointLoaderSimple", "ckpt_name", cfg["sub"]["ckpt"]),
                       ("ControlNetLoader", "control_net_name", cfg["sub"]["controlnet"])] if key == "sub" else
                      [("UnetLoaderGGUF", "unet_name", cfg["main"]["unet"]),
                       ("CLIPLoader", "clip_name", cfg["main"]["clip"]),
                       ("VAELoader", "vae_name", cfg["main"]["vae"]),
                       ("LoraLoaderModelOnly", "lora_name", cfg["main"]["lora_lightning"]),
                       ("LoraLoaderModelOnly", "lora_name", cfg["main"]["lora_angle"])])
            for node, field, name in wanted:
                try:
                    c.resolve(node, field, name)
                except Exception as e:
                    missing.append(f"{node}.{field}={name}: {str(e)[:200]}")
            r["missing"] = missing
        res[key] = r
    out(res)


# --- キャラ ---
def cmd_new(a, cfg):
    ch = Character.create(config.out_root(cfg), a.id, a.brief or "")
    out(ch.status())


def cmd_status(a, cfg):
    out(Character.load(config.out_root(cfg), a.id).status())


def cmd_list(a, cfg):
    root = config.out_root(cfg)
    rows = []
    for p in sorted(root.glob("*/character.json")):
        ch = Character.load(root, p.parent.name)
        rows.append({"id": ch.id, "brief": ch.data.get("brief"), "next": ch.status()["next"]})
    out(rows)


# --- 案出し ---
def cmd_explore(a, cfg):
    ch = Character.load(config.out_root(cfg), a.id)
    base = {"width": a.width, "height": a.height, "count": a.count, "seed": a.seed, "negative": a.negative,
            "negative_replace": a.negative_replace}
    if a.jobs:
        spec = json.loads(Path(a.jobs).read_text(encoding="utf-8"))
        base.update({k: v for k, v in spec.get("defaults", {}).items() if v is not None})
        jobs = spec["jobs"]
    elif a.prompt:
        jobs = [{"prompt": a.prompt, "name": a.name or "p01"}]
    else:
        raise StepError("--jobs か --prompt が必要です")
    server = sub_server(cfg)
    ckpt = server.resolve("CheckpointLoaderSimple", "ckpt_name", cfg["sub"]["ckpt"])
    saved = []
    for i, job in enumerate(jobs):
        p = dict(base)
        p.update({k: v for k, v in job.items() if v is not None})
        if not p.get("prompt"):
            raise StepError(f"ジョブ{i + 1}に prompt がありません")
        name = p.get("name") or f"p{i + 1:02d}"
        prompt = framed(p["prompt"])
        negative = job_negative(p)
        for s in seeds(p.get("seed"), int(p.get("count") or 2)):
            g = graphs.animagine(ckpt=ckpt, prompt=prompt, negative=negative, width=p["width"],
                                 height=p["height"], seed=s, steps=p.get("steps", 28), cfg=p.get("cfg", 5.0))
            imgs, sec = server.run(g)
            saved.append(save_candidate(ch, "explore", f"{name}_{s}", imgs[0], {
                "name": name, "note": p.get("note"), "prompt": prompt, "negative": negative, "seed": s,
                "width": p["width"], "height": p["height"], "ckpt": ckpt, "seconds": sec}).name)
    from . import imaging
    tight = [r for r in ch.records("explore")
             if r["file"] in saved and imaging.MARGIN_ISSUE in r["check"]["issues"]]
    if tight:
        print(f"[info] 余白が少ない: {len(tight)}/{len(saved)}枚（案出しでは気にしなくてよい）")
    print(f"[next] 画像を確認し、原案を pick {a.id} explore <ファイル> で選ぶ")


# --- 仕様 ---
def parse_asym(text):
    """'left: 髪飾り; right: ポケット' を読む。「なし」「none」・空は非対称なし。全角の：；も使える。"""
    text = (text or "").replace("：", ":").replace("；", ";").strip()
    if text.lower() in ("", "none", "なし", "無し"):
        return []
    asym = []
    for part in text.split(";"):
        if part.strip():
            side, _, item = part.partition(":")
            side = side.strip().lower()
            if side not in ("left", "right") or not item.strip():
                raise StepError(f"--asym は 'left: 髪飾り; right: ポケット' の形で書いてください: {part}")
            asym.append({"side": side, "item": item.strip()})
    return asym


def cmd_spec(a, cfg):
    ch = Character.load(config.out_root(cfg), a.id)
    if a.init:
        print(f"[ok] {ch.init_settings()}")
        print(f"[next] 中身を書いてから spec {a.id} で記録する")
        return
    ch.require("explore", "先に原案を選んでください（pick <id> explore <ファイル>）")
    # 既定値 < 設定ファイル < コマンドの指定
    v = dict(SETTINGS_TEMPLATE)
    v.update({k: x for k, x in ch.load_settings().items() if x is not None})
    v.update({k: getattr(a, k) for k in SETTINGS_TEMPLATE if getattr(a, k) is not None})
    asym = parse_asym(v["asym"])
    pal = tags.split(v["palette"])
    if not pal:
        raise StepError(f"配色タグ（色つき）が必要です。--palette か {SETTINGS_FILE} の palette に書いてください")
    if v["age"] is not None and v["age"] < 0:
        raise StepError("age は0以上の整数で書いてください")
    dropped = ch.set_step("spec", {"lead": v["lead"], "palette": ", ".join(pal), "base": v["base"],
                                   "back": v["back"], "asymmetry": asym, "colors": v["colors"], "age": v["age"],
                                   "age_conflict": a.age_conflict or None},
                          invalidates=ch.later_than("spec"))
    bleeding = tags.bleeding_hair_accessories(", ".join([*pal, v["base"]]))
    if bleeding:
        print(f"[warn] 髪の小物の色は髪ににじみやすいです: {', '.join(bleeding)}。"
              "色を外す（後で VRoid で塗る）か、髪と同じ色にするのが安全です")
    if dropped:
        print(f"[info] 仕様を変えたので、次の工程の確定を取り消しました: {', '.join(dropped)}")
    out(ch.get("spec"))


# --- 正面像 ---
def front_prompt(spec, extra=""):
    body = tags.strip_frame(", ".join([spec["base"], extra]), extra_drop=FRONT_DROP + RATING_DROP)
    # 正面像は ControlNet の黒い骨格画像に引っぱられて背景に色がつきやすいので、白背景を強める
    return tags.compose(tags.split(spec["lead"]), ["safe"], tags.split(spec["palette"]), body,
                        tags.split(FRONT_TAGS), ["(white background:1.3)", "(simple background:1.2)"],
                        tags.QUALITY_TAGS)


def cmd_front(a, cfg):
    from . import pose
    ch = Character.load(config.out_root(cfg), a.id)
    spec = ch.require("spec", "先に仕様を決めてください（/char-spec）")
    server = sub_server(cfg)
    ckpt = server.resolve("CheckpointLoaderSimple", "ckpt_name", cfg["sub"]["ckpt"])
    prompt = front_prompt(spec, a.extra or "")
    negative = graphs.DEFAULT_NEGATIVE + ", " + graphs.FRONT_NEGATIVE_EXTRA
    control = None
    if not a.no_control:
        cn = server.resolve("ControlNetLoader", "control_net_name", cfg["sub"]["controlnet"])
        top = pose.DEFAULT_TOP + (a.headroom or 0)
        pose_path = ch.step_dir("front") / f"pose_apose_{a.width}x{a.height}_top{round(top * 100)}.png"
        if not pose_path.exists():
            pose.draw(a.width, a.height, top=top).save(pose_path)
        control = {"controlnet": cn, "image": server.upload(pose_path),
                   "strength": a.cn_strength if a.cn_strength is not None else cfg["sub"]["cn_strength"],
                   "end": a.cn_end if a.cn_end is not None else cfg["sub"]["cn_end"]}
    for s in seeds(a.seed, a.count):
        g = graphs.animagine(ckpt=ckpt, prompt=prompt, negative=negative, width=a.width, height=a.height,
                             seed=s, control=control)
        imgs, sec = server.run(g)
        save_candidate(ch, "front", f"front_{s}", imgs[0], {
            "prompt": prompt, "negative": negative, "seed": s, "width": a.width, "height": a.height,
            "ckpt": ckpt, "control": dict({k: v for k, v in control.items() if k != "image"},
                                          pose=pose_path.name) if control else None,
            "spec_time": spec["time"], "seconds": sec})
    print(f"[next] 画像を確認し、正面像を pick {a.id} front <ファイル> で確定する")


# --- 横・背面・顔（Qwen） ---
def qwen_models(cfg):
    m = cfg["main"]
    return {k: m[k] for k in ("unet", "clip", "vae", "lora_lightning", "lora_angle", "angle_strength", "shift")}


def padded_source(ch, step, rel, mirror=False):
    """Qwen に渡す元画像（頭上・足元に余白を足したもの）を工程のフォルダに作ってパスを返す。
    mirror=True なら左右を反転する。"""
    from PIL import Image, ImageOps
    from . import imaging
    out = ch.step_dir(step) / f"_source_{Path(rel).stem}{'_mirror' if mirror else ''}.png"
    if not out.exists():
        im = imaging.pad_for_edit(Image.open(ch.abs(rel)))
        (ImageOps.mirror(im) if mirror else im).save(out)
    return out


def mirror_png(data):
    from PIL import Image, ImageOps
    buf = io.BytesIO()
    ImageOps.mirror(Image.open(io.BytesIO(data)).convert("RGB")).save(buf, "PNG")
    return buf.getvalue()


def cmd_turnaround(a, cfg):
    ch = Character.load(config.out_root(cfg), a.id)
    variant = None
    if a.target == "basebody":
        src = require_basebody_front(ch)
        step = "basebody-turnaround"
        variant = src["variant"]
    else:
        src = ch.require("front", "先に正面像を確定してください（pick <id> front <ファイル>）")
        step = "turnaround"
    server = main_server(cfg)
    models = qwen_models(cfg)
    jobs = []  # (view, seed, mode, distance, prompt, 反転するか, 比べる高速版)
    if a.finalize:
        for f in a.finalize:
            r = ch.find_record(step, f)
            if r["source"] != src["file"]:
                raise StepError(f"{r['file']} は今の正面像（{src['file']}）から作ったものではありません")
            jobs.append((r["view"], r["seed"], "final", r.get("distance", "medium shot"),
                         r["prompt"], r.get("mirrored", False), r["file"]))  # 高速版と同じ条件で仕上げる
    else:
        default = ch.required_views() + list(graphs.FACE_VIEWS) if a.target == "clothed" else ["right", "back"]
        views = [v.strip() for v in a.views.split(",")] if a.views else default
        bad = [v for v in views if v not in graphs.VIEW_PROMPTS]
        if bad:
            raise StepError(f"不明な向き: {bad}。使えるもの: {list(graphs.VIEW_PROMPTS)}")
        # 同じシードで全部の向きを作る（候補ごとに比べやすい）
        for s in seeds(a.seed, a.seeds):
            for v in views:
                distance = a.distance + " shot"
                jobs.append((v, s, a.mode, distance, graphs.view_prompt(v, distance), v in graphs.MIRROR_VIEWS, None))
    negative = graphs.basebody_negative(variant) if variant else graphs.QWEN_NEGATIVE
    extra = {"variant": variant, "rev": graphs.BASEBODY_REV} if variant else {}
    images = {m: server.upload(padded_source(ch, step, src["file"], mirror=m)) for m in sorted({j[5] for j in jobs})}
    saved = 0
    for view, s, mode, distance, prompt, mirrored, ref in jobs:
        g = graphs.qwen_edit(models=models, image=images[mirrored], prompt=prompt, seed=s, mode=mode,
                             negative=negative)
        imgs, sec = server.run(g)
        data = mirror_png(imgs[0]) if mirrored else imgs[0]
        saved += save_candidate(ch, step, f"{view}_{s}" + ("_fast" if mode == "fast" else ""), data, {
            "view": view, "mirrored": mirrored, "seed": s, "mode": mode, "distance": distance, "prompt": prompt, "source": src["file"],
            "seconds": sec, **extra},
            full_body=view not in graphs.FACE_VIEWS, mannequin=variant == "mannequin", ref=ref) is not None
    if saved < len(jobs):
        print(f"[warn] 保存できたのは {saved}/{len(jobs)} 枚です")
    print(f"[next] 確認して、良いものを --finalize で通常設定に仕上げ、pick {a.id} {step} <ファイル> で選ぶ")


# --- 素体 ---
def require_variant(ch, variant):
    """この種類の素体を、このキャラで作ってよいかを仕様の記録だけで決める。"""
    if variant not in graphs.BASEBODY_PROMPTS:
        raise StepError(f"素体の種類 {variant} は使えません。使えるもの: {list(graphs.BASEBODY_PROMPTS)}")
    if variant in graphs.BASEBODY_ADULT_ONLY and not ch.recorded_adult():
        spec = ch.get("spec") or {}
        why = spec.get("age_conflict") or f"年齢の記録: {spec.get('age')}"
        raise StepError(f"{variant} は、仕様に{ADULT_AGE}歳以上と記録されたキャラでだけ作れます（{why}）。"
                        "plain_clothes か mannequin を使ってください")


def require_basebody(ch, rec, label):
    """素体の記録が、今の指示文とチェックで作られたものかを確かめる。"""
    if rec.get("rev") != graphs.BASEBODY_REV:
        raise StepError(f"{label} は古い指示文で作った素体なので使えません。basebody で作り直してください")
    require_variant(ch, rec.get("variant"))


def require_basebody_front(ch):
    src = ch.require("basebody-front", "先に素体の正面を確定してください（pick <id> basebody-front <ファイル>）")
    require_basebody(ch, src, src["file"])
    return src


def cmd_basebody(a, cfg):
    ch = Character.load(config.out_root(cfg), a.id)
    front = ch.require("front", "先に正面像を確定してください")
    final_only = a.variant in graphs.BASEBODY_FINAL_ONLY
    if a.finalize:
        for f in a.finalize:
            require_basebody(ch, ch.find_record("basebody-front", f), f)
    else:
        require_variant(ch, a.variant)
        if final_only and a.mode == "fast":
            raise StepError(f"{a.variant} は、ネガティブが効く通常設定（final）でだけ作れます")
    server = main_server(cfg)
    image = server.upload(padded_source(ch, "basebody-front", front["file"]))
    models = qwen_models(cfg)
    jobs = []
    if a.finalize:
        for f in a.finalize:
            r = ch.find_record("basebody-front", f)
            if r["source"] != front["file"]:
                raise StepError(f"{r['file']} は今の正面像から作ったものではありません")
            jobs.append((r["variant"], r["seed"], "final", r["file"]))
    else:
        mode = a.mode or ("final" if final_only else "fast")
        count = a.count if a.count is not None else (2 if final_only else 3)
        jobs = [(a.variant, s, mode, None) for s in seeds(a.seed, count)]
    saved = 0
    for variant, s, mode, ref in jobs:
        prompt = graphs.BASEBODY_PROMPTS[variant]
        g = graphs.qwen_edit(models=models, image=image, prompt=prompt, seed=s, mode=mode, angle=False,
                             negative=graphs.basebody_negative(variant))
        imgs, sec = server.run(g)
        saved += save_candidate(ch, "basebody-front", f"{variant}_{s}" + ("_fast" if mode == "fast" else ""), imgs[0], {
            "variant": variant, "rev": graphs.BASEBODY_REV, "seed": s, "mode": mode, "prompt": prompt,
            "source": front["file"], "seconds": sec}, mannequin=variant == "mannequin", ref=ref) is not None
    if saved < len(jobs):
        print(f"[warn] 保存できたのは {saved}/{len(jobs)} 枚です")
    print(f"[next] 確認して pick {a.id} basebody-front <ファイル> で素体の正面を確定する")


# --- 選ぶ ---
SIDE_NAMES = {"right": "右横", "left": "左横", "face_right": "顔・右横"}


def resolve_facing(ch, step, view, facing):
    """横向きの候補を、実際に描かれた向きに合わせて登録する。(登録する向き, 左右反転するか) を返す。
    Qwen は指示と逆の側を描くことがあるので、画像を見て確かめた向き（--facing）を必ず受け取る。"""
    want = graphs.FACING.get(view)
    if not want:
        return view, False
    if not facing:
        raise StepError(f"{SIDE_NAMES[view]}は、画像を見て、顔が画像の左右どちらを向いているかを "
                        "--facing left か --facing right で書いてください")
    if facing == want:
        return view, False
    if step == "turnaround" and ch.asymmetric():
        if view == "face_right":
            raise StepError(f"顔が画像の{'左' if facing == 'left' else '右'}を向いているので、右横ではありません。"
                            "左右非対称のキャラは反転できないので、別の候補を選んでください")
        print(f"[info] 顔が画像の{'左' if facing == 'left' else '右'}を向いているので、{SIDE_NAMES[facing]}として登録します。"
              "片側だけの小物の位置が仕様どおりか確かめてください")
        return facing, False
    print(f"[info] {SIDE_NAMES[view]}の向きが逆なので、書き出しで左右を反転します")
    return view, True


def open_view(ch, view):
    """選んだ向きの画像を開く（反転の記録があれば左右を反転する）。"""
    from PIL import Image, ImageOps
    im = Image.open(ch.abs(view["file"]))
    return ImageOps.mirror(im) if view.get("mirror") else im


def cmd_pick(a, cfg):
    ch = Character.load(config.out_root(cfg), a.id)
    step = a.step
    r = ch.find_record(step, a.file)
    rel = f"{ch.step_dir(step, create=False).relative_to(ch.dir).as_posix()}/{r['file']}"
    if not (ch.dir / rel).exists():
        raise StepError(f"{rel} がありません")
    if r.get("check", {}).get("issues"):
        print(f"[warn] 自動チェックの指摘: {' / '.join(r['check']['issues'])}")
    keep = {k: r.get(k) for k in ("seed", "prompt", "mode", "view", "variant", "rev", "source") if r.get(k) is not None}
    if step in ("explore", "front", "basebody-front"):
        if step == "front":
            spec = ch.require("spec", "先に仕様を決めてください")
            if r.get("spec_time") != spec.get("time"):
                raise StepError(f"{r['file']} は今の仕様（{spec.get('time')}）より前の仕様で作った候補です。"
                                "front で作り直してください")
        if step == "basebody-front":
            require_basebody(ch, r, r["file"])
            front = ch.require("front", "先に正面像を確定してください")
            if r["source"] != front["file"]:
                raise StepError("この素体は今の正面像から作ったものではありません")
        if r.get("mode") == "fast":
            print("[warn] 高速設定の画像です。--finalize で通常設定に仕上げたものを選ぶのがおすすめです")
        dropped = ch.set_step(step, dict(keep, file=rel), invalidates=ch.later_than(step))
    else:  # turnaround / basebody-turnaround: 向きごとに選ぶ
        src_step = "front" if step == "turnaround" else "basebody-front"
        src = ch.require(src_step, "元になる正面がまだ確定していません")
        if step == "basebody-turnaround":
            require_basebody_front(ch)
            require_basebody(ch, r, r["file"])
        if r["source"] != src["file"]:
            raise StepError(f"{r['file']} は今の正面（{src['file']}）から作ったものではありません")
        if r.get("mode") == "fast":
            print("[warn] 高速設定の画像です。--finalize で通常設定に仕上げたものを選ぶのがおすすめです")
        cur = dict(ch.get(step) or {"views": {}})
        views = dict(cur.get("views", {}))
        view, mirror = resolve_facing(ch, step, r["view"], a.facing)
        views[view] = dict(keep, file=rel, view=view)
        if view in graphs.FACING:
            views[view].update(facing=a.facing, mirror=mirror)
        dropped = ch.set_step(step, {"views": views}, invalidates=ch.later_than(step))
    if dropped:
        print(f"[info] 次の工程の確定を取り消しました（作り直しが必要）: {', '.join(dropped)}")
    out(ch.status())


# --- 書き出し ---
def cmd_export(a, cfg):
    from PIL import Image
    from . import imaging
    ch = Character.load(config.out_root(cfg), a.id)
    base = a.target == "basebody"
    front = require_basebody_front(ch) if base else ch.require("front", "正面がまだ確定していません")
    ta = ch.get("basebody-turnaround" if base else "turnaround") or {"views": {}}
    order = ["right", "back"] if base else ch.required_views()
    if base:
        for v in ta["views"].values():
            require_basebody(ch, v, v["file"])
    missing = [v for v in order if v not in ta["views"]]
    if missing:
        raise StepError(f"まだ選ばれていない向き: {missing}（pick {a.id} {'basebody-' if base else ''}turnaround <ファイル>）")
    step = "basebody-export" if base else "export"
    d = ch.step_dir(step)
    for old in ("front", "right", "back", "left", "sheet", "sheet_guides", "palette", "overlay_clothed",
                *graphs.FACE_VIEWS):
        (d / f"{old}.png").unlink(missing_ok=True)  # 前回の書き出しが残って混ざらないように
    if not base and ch.missing_faces():
        print(f"[info] 顔（任意）は選ばれていないので書き出しません: {', '.join(ch.missing_faces())}")
    names = ["front"] + order
    files = [front["file"]] + [ta["views"][v]["file"] for v in order]
    unchecked = [v for v in ta["views"] if v in graphs.FACING and "facing" not in ta["views"][v]]
    if unchecked:
        print(f"[warn] 向きを確かめずに選んだものがあります: {unchecked}（pick をやり直すと --facing で確かめられます）")
    imgs = [open_view(ch, v) for v in [front] + [ta["views"][v] for v in order]]
    aligned = imaging.align(imgs)
    for n, im in zip(names, aligned):
        im.save(d / f"{n}.png")
    labels = [n.upper() for n in names]
    sheet = imaging.sheet(aligned, labels)
    sheet.save(d / "sheet.png")
    imaging.guides(sheet).save(d / "sheet_guides.png")
    result = {"files": dict(zip(names, files)),
              "seeds": {n: (front if n == "front" else ta["views"][n]).get("seed") for n in names},
              "modes": {n: ta["views"][n].get("mode") for n in order}}
    for fv in graphs.FACE_VIEWS:
        if fv in ta["views"]:
            open_view(ch, ta["views"][fv]).save(d / f"{fv}.png")
            result["files"][fv] = ta["views"][fv]["file"]
    spec = ch.get("spec") or {}
    if not base:  # 素体の色見本は意味がないので作らない
        n = a.colors or spec.get("colors") or 4
        colors = imaging.palette(imgs[0], n=n + 2)  # 肌・影の色も入るので少し多めに取る
        imaging.swatch(colors, spec.get("palette", "")).save(d / "palette.png")
        result["palette"] = {"tags": spec.get("palette"), "colors": colors}
    if base:
        clothed = Image.open(ch.abs(ch.require("front", "正面像がありません")["file"]))
        imaging.overlay(clothed, imgs[0]).save(d / "overlay_clothed.png")
    fast = [n for n, m in result["modes"].items() if m == "fast"]
    if fast:
        print(f"[warn] 高速設定のままの向きがあります: {fast}")
    (d / "export.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    ch.set_step(step, {"dir": ch.rel(d)})
    print(f"[ok] {d}")
    out(sorted(p.name for p in d.iterdir()))


def build_parser():
    ap = argparse.ArgumentParser(prog="chardesign", description="キャラデザイン（Animagine＋Qwen）")
    sp = ap.add_subparsers(dest="cmd", required=True)

    p = sp.add_parser("check", help="接続とモデルの確認")
    p.add_argument("--server", choices=["all", "sub", "main"], default="all")
    p.add_argument("--start", action="store_true", help="メインPCの ComfyUI が止まっていたら起動する")
    p.set_defaults(fn=cmd_check)

    p = sp.add_parser("new", help="キャラのフォルダを作る")
    p.add_argument("id")
    p.add_argument("--brief", help="ユーザーの条件（日本語のまま）")
    p.set_defaults(fn=cmd_new)

    p = sp.add_parser("status")
    p.add_argument("id")
    p.set_defaults(fn=cmd_status)

    p = sp.add_parser("list")
    p.set_defaults(fn=cmd_list)

    p = sp.add_parser("explore", help="案出し（サブPC）")
    p.add_argument("id")
    p.add_argument("--jobs", help="jobs.json")
    p.add_argument("--prompt")
    p.add_argument("--name")
    p.add_argument("--count", type=int, default=2)
    p.add_argument("--seed", type=int, default=-1)
    p.add_argument("--width", type=int, default=832)
    p.add_argument("--height", type=int, default=1216)
    p.add_argument("--negative", help="既定のネガティブに足すタグ")
    p.add_argument("--negative-replace", help="既定のネガティブを丸ごと置き換える（白背景・品質・ロゴ対策も消える）")
    p.set_defaults(fn=cmd_explore)

    p = sp.add_parser("spec", help="仕様（配色・背面・左右）を記録")
    p.add_argument("id")
    p.add_argument("--init", action="store_true", help=f"キャラのフォルダに {SETTINGS_FILE} の雛形を作って終わる")
    p.add_argument("--palette", help="色つきの配色タグ（例: silver hair, blue eyes, white haori）")
    p.add_argument("--base", help="色以外のキャラ固有タグ（髪型・服の形・小物）")
    p.add_argument("--lead", help="人数のタグ（既定は 1girl, solo）")
    p.add_argument("--back", help="背面の仕様（後ろ髪・背中側の形）")
    p.add_argument("--asym", help="左右非対称の要素（例: 'left: hair clip; right: pocket'）。キャラ自身の左右。なければ「なし」")
    p.add_argument("--age", type=int, help="キャラの年齢設定。書かなければ未記録")
    p.add_argument("--age-conflict", help="年齢設定が条件や見た目と食い違うとき、その理由")
    p.add_argument("--colors", type=int, help="主な色の数（3〜4。既定は4）")
    p.set_defaults(fn=cmd_spec)

    p = sp.add_parser("front", help="Aポーズの正面像（サブPC、ControlNet）")
    p.add_argument("id")
    p.add_argument("--count", type=int, default=6)
    p.add_argument("--seed", type=int, default=-1)
    p.add_argument("--width", type=int, default=832)
    p.add_argument("--height", type=int, default=1216)
    p.add_argument("--extra", help="今回だけ足すタグ")
    p.add_argument("--cn-strength", type=float)
    p.add_argument("--cn-end", type=float)
    p.add_argument("--no-control", action="store_true", help="ControlNet を使わない")
    p.add_argument("--headroom", type=float, help="頭上の余白を増やす（画像の高さに対する割合。大きな帽子なら 0.05〜0.08）")
    p.set_defaults(fn=cmd_front)

    p = sp.add_parser("turnaround", help="横・背面・顔（メインPC、Qwen）")
    p.add_argument("id")
    p.add_argument("--target", choices=["clothed", "basebody"], default="clothed")
    p.add_argument("--views", help=f"カンマ区切り。既定は必要な向き＋顔。使えるもの: {','.join(graphs.VIEW_PROMPTS)}")
    p.add_argument("--seeds", type=int, default=3, help="候補のシードの数（各シードで全部の向きを作る）")
    p.add_argument("--seed", type=int, default=-1)
    p.add_argument("--mode", choices=["fast", "final"], default="fast")
    p.add_argument("--distance", choices=["medium", "wide"], default="medium",
                   help="全身の距離。大きな帽子や長い裾で頭・足が切れるときは wide")
    p.add_argument("--finalize", nargs="+", help="高速で作った候補を、同じ向き・シード・距離で通常設定に仕上げる")
    p.set_defaults(fn=cmd_turnaround)

    p = sp.add_parser("basebody", help="素体の正面（メインPC、追加の工程）")
    p.add_argument("id")
    p.add_argument("--variant", choices=list(graphs.BASEBODY_PROMPTS), default="plain_clothes")
    p.add_argument("--count", type=int, help="既定は3枚（mannequin は2枚）")
    p.add_argument("--seed", type=int, default=-1)
    p.add_argument("--mode", choices=["fast", "final"], help="既定は fast（mannequin は final だけ）")
    p.add_argument("--finalize", nargs="+")
    p.set_defaults(fn=cmd_basebody)

    p = sp.add_parser("pick", help="候補を選んで確定する")
    p.add_argument("id")
    p.add_argument("step", choices=["explore", "front", "turnaround", "basebody-front", "basebody-turnaround"])
    p.add_argument("file")
    p.add_argument("--facing", choices=["left", "right"],
                   help="横向きの候補で、顔が画像のどちらを向いているか（画像を見て書く。横向きでは必須）")
    p.set_defaults(fn=cmd_pick)

    p = sp.add_parser("export", help="位置合わせ・三面図・色見本")
    p.add_argument("id")
    p.add_argument("--target", choices=["clothed", "basebody"], default="clothed")
    p.add_argument("--colors", type=int, help="色見本の主な色の数（既定は仕様の colors）")
    p.set_defaults(fn=cmd_export)
    return ap


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    a = build_parser().parse_args(argv)
    cfg = config.load()
    try:
        a.fn(a, cfg)
    except (StepError, cf.ComfyError, ValueError) as e:
        print(f"[error] {e}", file=sys.stderr)
        sys.exit(2)
    except OSError as e:  # 接続切れ・ファイルの読み書き
        print(f"[error] {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(3)
