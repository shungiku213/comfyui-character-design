"""ComfyUI に送るワークフロー（API形式）を組み立てる。

出力は PreviewImage（ComfyUI の temp。再起動で消える）にして、サブPC・メインPCに生成物を残さない。
"""

DEFAULT_NEGATIVE = (
    "lowres, bad anatomy, bad hands, text, error, missing finger, extra digits, fewer digits, "
    "cropped, worst quality, low quality, low score, bad score, average score, signature, watermark, "
    "username, blurry, "
    # 販売時の商標リスクを避ける。emblem は騎士の紋章なども消すので入れない
    "logo, brand logo, brand name, "
    # 白背景を守る
    "scenery, outdoors, landscape, tree, rock, sky, cloud, building, "
    "aura, magic circle, energy, swirl, special effects, light particles"
)

# 正面像で避けたいもの（なびく髪・服、向き、影）
FRONT_NEGATIVE_EXTRA = (
    "from side, from behind, looking away, looking to the side, dynamic pose, action pose, "
    "wind, floating hair, floating clothes, shadow, drop shadow, multiple views, "
    "weapon, holding weapon, holding, "
    # ControlNet の黒い骨格画像に引っぱられて、黒背景・スポットライトになることがある（4枚中1枚）
    "black background, dark background, gradient background, spotlight"
)


def animagine(*, ckpt, prompt, negative, width, height, seed, steps=28, cfg=5.0,
              sampler="euler_ancestral", scheduler="normal", control=None):
    """Animagine XL 4.0 の txt2img。control を渡すと ControlNet（OpenPose）を使う。
    control = {"controlnet": 名前, "image": アップロード済みの名前, "strength": float, "end": float}"""
    g = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["1", 1]}},
        "4": {"class_type": "EmptyLatentImage", "inputs": {"width": int(width), "height": int(height), "batch_size": 1}},
    }
    pos, neg = ["2", 0], ["3", 0]
    if control:
        g["10"] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": control["controlnet"]}}
        g["11"] = {"class_type": "LoadImage", "inputs": {"image": control["image"]}}
        g["12"] = {"class_type": "ControlNetApplyAdvanced", "inputs": {
            "positive": pos, "negative": neg, "control_net": ["10", 0], "image": ["11", 0],
            "strength": float(control["strength"]), "start_percent": 0.0,
            "end_percent": float(control["end"]), "vae": ["1", 2]}}
        pos, neg = ["12", 0], ["12", 1]
    g["5"] = {"class_type": "KSampler", "inputs": {
        "model": ["1", 0], "positive": pos, "negative": neg, "latent_image": ["4", 0],
        "seed": int(seed), "steps": int(steps), "cfg": float(cfg),
        "sampler_name": sampler, "scheduler": scheduler, "denoise": 1.0}}
    g["8"] = {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}}
    g["9"] = {"class_type": "PreviewImage", "inputs": {"images": ["8", 0]}}
    return g


# ネガティブは CFG が1の高速設定では効かず、通常設定（CFG 4）でだけ効く
QWEN_NEGATIVE = "scenery, background, landscape, outdoors, logo, brand logo, brand name, text"

# 高速（Lightning LoRA・4ステップ）と通常（LoRAなし・40ステップ）
QWEN_MODES = {
    "fast": {"lightning": True, "steps": 4, "cfg": 1.0},
    "final": {"lightning": False, "steps": 40, "cfg": 4.0},
}


def qwen_edit(*, models, image, prompt, seed, mode="fast", angle=True, negative=QWEN_NEGATIVE):
    """Qwen-Image-Edit-2511 の編集。image はアップロード済みの名前。
    models: unet, clip, vae, lora_lightning, lora_angle, angle_strength, shift
    angle=False のとき（素体など向きを変えない編集）はアングルLoRAを外す。"""
    m = QWEN_MODES[mode]
    g = {
        "1": {"class_type": "LoadImage", "inputs": {"image": image}},
        "2": {"class_type": "FluxKontextImageScale", "inputs": {"image": ["1", 0]}},
        "3": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": models["unet"]}},
        "4": {"class_type": "CLIPLoader", "inputs": {"clip_name": models["clip"], "type": "qwen_image", "device": "default"}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": models["vae"]}},
        "6": {"class_type": "VAEEncode", "inputs": {"pixels": ["2", 0], "vae": ["5", 0]}},
    }
    model = ["3", 0]
    if angle:
        g["7"] = {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": model, "lora_name": models["lora_angle"], "strength_model": float(models["angle_strength"])}}
        model = ["7", 0]
    g["8"] = {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": model, "shift": float(models["shift"])}}
    g["9"] = {"class_type": "CFGNorm", "inputs": {"model": ["8", 0], "strength": 1.0}}
    model = ["9", 0]
    if m["lightning"]:
        g["10"] = {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": model, "lora_name": models["lora_lightning"], "strength_model": 1.0}}
        model = ["10", 0]
    for nid, text in (("11", prompt), ("13", negative)):
        g[nid] = {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {
            "clip": ["4", 0], "prompt": text, "vae": ["5", 0], "image1": ["2", 0]}}
        g[str(int(nid) + 1)] = {"class_type": "FluxKontextMultiReferenceLatentMethod", "inputs": {
            "conditioning": [nid, 0], "reference_latents_method": "index_timestep_zero"}}
    g["15"] = {"class_type": "KSampler", "inputs": {
        "model": model, "positive": ["12", 0], "negative": ["14", 0], "latent_image": ["6", 0],
        "seed": int(seed), "steps": m["steps"], "cfg": m["cfg"],
        "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}}
    g["16"] = {"class_type": "VAEDecode", "inputs": {"samples": ["15", 0], "vae": ["5", 0]}}
    g["17"] = {"class_type": "PreviewImage", "inputs": {"images": ["16", 0]}}
    return g


# アングルLoRAの指示文。<sks> と「向き・高さ・距離」の順番は変えない（LoRAの決まり）。
# 何も足さないと背景（街並みなど）が描かれるので、末尾に白背景の指示を足す。
# 距離は wide shot だと向きごとに大きさがばらつき、medium shot でも全身が入った（2026-12 の試行）。
# 横向きの癖（高速設定、2026-12-22 の試行）: 「right side view」と書くと、必ず画像の左を向いた絵（キャラの左側）になる
# （12枚中12枚）。文で向きを指定しても安定しない（右横は最もよい文でも8/9、左横は1/3）ので、この癖をそのまま使う。
#   left:  そのまま作る。
#   right: 左右を反転した正面像から作り、できた画像を反転して戻す（MIRROR_VIEWS）。小物の左右も正しくなる。
# 顔・右横は、反転だと斜め向きになったので、向きの文を足して作る（3枚中3枚が真横）。
# 「ロゴなし」の指示は効かない（正面像の靴がそのまま引き継がれる）。ロゴは正面像で防ぐ。
WHITE_BG = ", plain white background"
_SIDE = "<sks> right side view eye-level shot medium shot" + WHITE_BG
VIEW_PROMPTS = {
    "right": _SIDE,
    "back": "<sks> back view eye-level shot medium shot" + WHITE_BG,
    "left": _SIDE,
    "face_front": "<sks> front view eye-level shot close-up" + WHITE_BG,
    "face_right": ("<sks> right side view eye-level shot close-up" + WHITE_BG
                   + ", the character faces the right edge of the image"),
}
MIRROR_VIEWS = ("right",)
FACE_VIEWS = ("face_front", "face_right")
# 横向きで、キャラの顔が画像のどちらを向くのが正しいか（右側が見えるなら、顔は画像の右を向く）
FACING = {"right": "right", "left": "left", "face_right": "right"}
DISTANCES = ("medium shot", "wide shot")


def view_prompt(view, distance="medium shot"):
    """全身の向きは距離を選べる。大きな帽子や長い裾で頭・足が切れるときは wide shot にする。顔は close-up のまま。"""
    p = VIEW_PROMPTS[view]
    if view not in FACE_VIEWS:
        p = p.replace("medium shot", distance)
    return p

# 素体の指示文。「服を脱がせる」指示は裸の人体になるので使わない（2026-12 のテスト）。
# 必ず「別の服に着せ替える」か「人物を人台に置き換える」形で書く。
BASEBODY_PROMPTS = {
    "plain_clothes": ("Replace the outfit with a plain light-gray short-sleeved T-shirt and plain gray knee-length "
                      "shorts, regular loose fit, opaque fabric, not skin-tight, and plain flat shoes without logos. "
                      "Keep the same face, hairstyle, height, limb proportions and A-pose. "
                      "Plain white background, full body."),
    "mannequin": ("Replace the person with a plain store-display mannequin made of matte light-gray hard plastic. "
                  "Blank egg-shaped head with no face and no hair. Sexless abstract torso: a simple smooth block "
                  "with a flat chest, like a wooden artist's posing doll, visible joint seams, no anatomical detail. "
                  "Keep only the overall height, head size, limb proportions and A-pose. Flat, evenly lit, pure white "
                  "background with no shadow, no floor and no gradient, full body."),
    "swimsuit": ("Replace the outfit with a plain light-gray athletic competition one-piece swimsuit, opaque, "
                 "undecorated, full coverage. Keep the same face, hairstyle, body proportions and A-pose. "
                 "Plain white background, full body."),
}
BASEBODY_REV = 3  # 指示文かチェックを変えたら上げる。古い版の候補は選べなくなる
BASEBODY_ADULT_ONLY = ("swimsuit",)  # 仕様に18歳以上の年齢の記録が必要
BASEBODY_FINAL_ONLY = ("mannequin",)  # ネガティブが効く通常設定だけで作る

_BASEBODY_NEGATIVE = {
    "plain_clothes": "nude, naked, underwear, swimsuit, skin-tight clothes, see-through",
    "mannequin": "skin, realistic skin, face, hair, nude, naked, breasts, nipples, genitals, navel, "
                 "gray background, gradient background, shadow, floor",
    "swimsuit": "nude, naked, underwear, bikini, see-through",
}


def basebody_negative(variant):
    return QWEN_NEGATIVE + ", " + _BASEBODY_NEGATIVE[variant]
