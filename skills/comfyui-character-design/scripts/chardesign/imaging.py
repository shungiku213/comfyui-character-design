"""白背景の立ち絵の後処理：自動チェック、位置合わせ、三面図、色見本、重ね合わせ。"""
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

WHITE_THRESHOLD = 235  # どれかのチャンネルがこれ未満なら「白ではない」


def _pixels(img):
    """画素の並び（Pillow 12 以降の get_flattened_data と、それ以前の getdata の両方に対応）。"""
    f = getattr(img, "get_flattened_data", None)
    return f() if f else img.getdata()


def figure_mask(img):
    """キャラの部分を255にしたマスク。
    外周からつながった白だけを背景とみなす（白い服・銀髪・ハイライトなど、輪郭の内側の白はキャラに含める）。"""
    rgb = img.convert("RGB")
    w, h = rgb.size
    r, g, b = rgb.split()
    darkest = ImageChops.darker(ImageChops.darker(r, g), b)
    white = darkest.point(lambda v: 255 if v >= WHITE_THRESHOLD else 0)
    # 1px の白い枠を足して外周の白を1つにつなげ、そこから塗りつぶす（処理を軽くするため半分の大きさで）
    small = white.resize((max(1, w // 2), max(1, h // 2)), Image.NEAREST)
    framed = Image.new("L", (small.size[0] + 2, small.size[1] + 2), 255)
    framed.paste(small, (1, 1))
    ImageDraw.floodfill(framed, (0, 0), 128)
    bg = framed.crop((1, 1, small.size[0] + 1, small.size[1] + 1)).point(lambda v: 0 if v == 128 else 255)
    mask = bg.resize((w, h), Image.NEAREST)
    return mask.filter(ImageFilter.MedianFilter(3))


def figure_bbox(img):
    return figure_mask(img).getbbox()


MARGIN_ISSUE = "頭上か足元の余白が少ない"


def check(img, edge=3):
    """機械的に分かる問題を調べる。結果は manifest に残し、Claudeの確認の材料にする。"""
    w, h = img.size
    mask = figure_mask(img)
    bbox = mask.getbbox()
    issues = []
    if not bbox:
        return {"bbox": None, "issues": ["キャラが見つからない（真っ白）"]}
    x0, y0, x1, y1 = bbox
    if y0 <= edge:
        issues.append("頭が上端で切れている")
    if y1 >= h - edge:
        issues.append("足が下端で切れている")
    if x0 <= edge or x1 >= w - edge:
        issues.append("左右の端にかかっている")
    if (y0 > edge and y0 < h * 0.04) or (y1 < h - edge and y1 > h * 0.96):
        issues.append(MARGIN_ISSUE)
    # 外周の帯が白いか（背景が入っていないか）
    band = max(4, h // 100)
    border = [mask.crop(b) for b in ((0, 0, w, band), (0, h - band, w, h), (0, 0, band, h), (w - band, 0, w, h))]
    dark = sum(m.histogram()[255] for m in border)
    total = sum(m.size[0] * m.size[1] for m in border)
    if dark / total > 0.05:
        issues.append("外周が白くない（背景が入っている可能性）")
    area = mask.histogram()[255] / (w * h)
    return {"bbox": list(bbox), "height_ratio": round((y1 - y0) / h, 3), "fill": round(area, 3), "issues": issues}


def check_face(img, edge=3):
    """顔のアップになっているか。アップなら胸元が画像の下端で切れるので、下端に届いていなければ構図が違う。"""
    bbox = figure_bbox(img)
    if not bbox:
        return {"bbox": None, "issues": ["キャラが見つからない（真っ白）"]}
    issues = [] if bbox[3] >= img.size[1] - edge else ["顔のアップになっていない（全身が入っている可能性）"]
    return {"bbox": list(bbox), "issues": issues}


def _normalized(img, n=96):
    """キャラを高さ n にそろえて中央に置いた、色の画像とマスク。キャラがいなければ None。"""
    rgb = img.convert("RGB")
    mask = figure_mask(rgb)
    bbox = mask.getbbox()
    if not bbox:
        return None
    w = max(1, min(n * 2, round((bbox[2] - bbox[0]) * n / (bbox[3] - bbox[1]))))
    clean = Image.new("RGB", rgb.size, (255, 255, 255))
    clean.paste(rgb, (0, 0), mask)
    color, shape = Image.new("RGB", (n * 2, n), (255, 255, 255)), Image.new("L", (n * 2, n), 0)
    color.paste(clean.crop(bbox).resize((w, n)), (n - w // 2, 0))
    shape.paste(mask.crop(bbox).resize((w, n)), (n - w // 2, 0))
    return color, shape.point(lambda v: 255 if v > 127 else 0)


def compare_pose(ref, img, side=False, min_iou=0.68, flip_ratio=0.85):
    """高速版（ref）と仕上げ版（img）で、構図と左右の向きが変わっていないかを調べる。
    side=True（横向き）のときだけ左右を調べる。輪郭だけでは左右を見分けにくいので、色の差で比べる。
    しきい値は 2026-12 のテスト画像から決めた（逆だった組の比は0.48、正常な組は1.07以上。
    構図が崩れた組の一致度は0.58、正常な組は0.79以上）。"""
    a, b = _normalized(ref), _normalized(img)
    if not a or not b:
        return {"issues": ["キャラが見つからない（真っ白）"]}

    def score(x, y):
        union = ImageChops.lighter(x[1], y[1]).histogram()[255]
        both = ImageChops.darker(x[1], y[1]).histogram()[255]
        diff = sum(_pixels(ImageChops.difference(x[0], y[0]).convert("L")))
        return both / union, diff / union

    iou, diff = score(a, b)
    flip_iou, flip_diff = score(a, tuple(ImageOps.mirror(x) for x in b))
    issues = []
    if side and flip_diff < diff * flip_ratio:
        issues.append("高速版と左右が逆")
    if (max(iou, flip_iou) if side else iou) < min_iou:
        issues.append("高速版から構図が変わった")
    return {"iou": round(iou, 2), "flip_iou": round(flip_iou, 2), "diff": round(diff, 1),
            "flip_diff": round(flip_diff, 1), "issues": issues}


def check_material(img, chroma=20, limit=0.05):
    """灰色の人台になっているかを、色のついた画素の割合で調べる（肌・髪が残っていれば色がつく）。
    灰色の裸体は見分けられないので、合格でも必ず目で確認する。"""
    rgb = img.convert("RGB")
    mask = figure_mask(rgb)
    total = mask.histogram()[255]
    if not total:
        return {"colored": None, "issues": ["人台が見つからない（真っ白）"]}
    r, g, b = rgb.split()
    hi = ImageChops.lighter(ImageChops.lighter(r, g), b)
    lo = ImageChops.darker(ImageChops.darker(r, g), b)
    colored = ImageChops.subtract(hi, lo).point(lambda v: 255 if v > chroma else 0)
    ratio = ImageChops.multiply(colored, mask).histogram()[255] / total
    issues = [f"灰色の人台になっていない（色のついた部分が{round(ratio * 100)}%）"] if ratio > limit else []
    return {"colored": round(ratio, 3), "issues": issues}


def align(images, margin=0.06):
    """複数の立ち絵を、同じキャンバス・同じ身長・同じ足元位置にそろえる。
    基準は1枚目（正面像）の身長。返り値は同じ大きさの画像のリスト。
    背景はわずかに灰色がかっていることがあるので、キャラの外側を純白にする（輪郭の内側の白はそのまま）。"""
    crops = []
    for im in images:
        im = im.convert("RGB")
        mask = figure_mask(im)
        bbox = mask.getbbox()
        if not bbox:
            raise ValueError("キャラが見つからない画像があります")
        clean = Image.new("RGB", im.size, (255, 255, 255))
        clean.paste(im, (0, 0), mask)
        crops.append(clean.crop(bbox))
    target_h = crops[0].size[1]
    scaled = []
    for c in crops:
        s = target_h / c.size[1]
        scaled.append(c.resize((max(1, round(c.size[0] * s)), target_h), Image.LANCZOS))
    pad = round(target_h * margin)
    cw = max(c.size[0] for c in scaled) + pad * 2
    ch = target_h + pad * 2
    out = []
    for c in scaled:
        canvas = Image.new("RGB", (cw, ch), (255, 255, 255))
        canvas.paste(c, ((cw - c.size[0]) // 2, pad))  # 頭頂と足裏が全員同じ高さになる
        out.append(canvas)
    return out


def sheet(images, labels=None, gap=0):
    """そろえた画像を横に並べる。labels があれば上に小さく書く。"""
    w, h = images[0].size
    out = Image.new("RGB", (w * len(images) + gap * (len(images) - 1), h), (255, 255, 255))
    d = ImageDraw.Draw(out)
    for i, im in enumerate(images):
        x = i * (w + gap)
        out.paste(im, (x, 0))
        if labels:
            d.text((x + 10, 8), labels[i], fill=(120, 120, 120))
    return out


def guides(img, divisions=8, pad_ratio=0.06):
    """頭頂から足裏までを等分する水平線を引いた確認用の画像（向きごとの高さのずれを見る）。"""
    out = img.copy()
    d = ImageDraw.Draw(out)
    w, h = out.size
    pad = round((h / (1 + 2 * pad_ratio)) * pad_ratio)
    top, bottom = pad, h - pad
    for i in range(divisions + 1):
        y = round(top + (bottom - top) * i / divisions)
        d.line([(0, y), (w, y)], fill=(255, 80, 80) if i in (0, divisions) else (80, 160, 255), width=2)
    return out


def _lab(rgb):
    """sRGB → CIE Lab（明るさと色みを分けて比べるため）。"""
    r, g, b = (v / 255 / 12.92 if v <= 10 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in rgb)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.9505
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.089
    fx, fy, fz = (t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116 for t in (x, y, z))
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def palette(img, n=6, light_weight=0.3, distance=9):
    """キャラ部分の代表色を最大 n 色取り出す。[(hex, 割合)] を多い順に返す。
    細かく分けた色のうち、色みが近く明るさだけが違うもの（同じ物の影）をまとめ、明るい側の色で代表させる。
    濃く色づいた影や、細い紐などの小さな部分までは分けられないので、目安として使う。"""
    rgb = img.convert("RGB")
    size = (max(1, rgb.size[0] // 4), max(1, rgb.size[1] // 4))
    # 平均すると境目に実在しない色ができるので、間引くだけにする
    small, mask = rgb.resize(size, Image.NEAREST), figure_mask(rgb).resize(size, Image.NEAREST)
    px = [p for p, m in zip(_pixels(small), _pixels(mask)) if m > 128]
    if not px:
        return []
    strip = Image.new("RGB", (len(px), 1))
    strip.putdata(px)
    q = strip.quantize(colors=64, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    groups = []  # {"lab": 中心の色, "members": [(画素数, 色)]}。中心を動かすと似た色が連なって混ざるので固定する
    for count, i in sorted(q.getcolors(), reverse=True):
        color = tuple(pal[i * 3:i * 3 + 3])
        lab = _lab(color)

        def dist(g):
            dl, da, db = (a - b for a, b in zip(lab, g["lab"]))
            return ((light_weight * dl) ** 2 + da ** 2 + db ** 2) ** 0.5

        best = min(groups, key=dist, default=None)
        if best and dist(best) <= distance:
            best["members"].append((count, color))
        else:
            groups.append({"lab": lab, "members": [(count, color)]})
    out = []
    for g in groups:
        total, seen = sum(c for c, _ in g["members"]), 0
        for count, color in sorted(g["members"], key=lambda m: -_lab(m[1])[0]):
            seen += count
            if seen >= total * 0.35:  # 明るい側から35%の位置の色（いちばん明るいハイライトは避ける）
                break
        out.append(("#%02x%02x%02x" % color, round(total / len(px), 3)))
    return sorted(out, key=lambda c: -c[1])[:n]


def swatch(colors, tags_text="", size=120):
    """色見本の画像。colors は palette() の返り値。"""
    w = size * max(1, len(colors))
    out = Image.new("RGB", (w, size + 60 + (24 if tags_text else 0)), (255, 255, 255))
    d = ImageDraw.Draw(out)
    for i, (hx, ratio) in enumerate(colors):
        x = i * size
        d.rectangle([x, 0, x + size - 1, size - 1], fill=hx)
        d.text((x + 6, size + 6), hx, fill=(0, 0, 0))
        d.text((x + 6, size + 24), f"{round(ratio * 100)}%", fill=(90, 90, 90))
    if tags_text:
        d.text((6, size + 48), tags_text[:180], fill=(0, 0, 0))
    return out


def pad_for_edit(img, fill_ratio=0.85):
    """Qwen に渡す前に白い余白を足す。Qwen は入力の構図を保つので、
    入力に余白がないと横・背面で頭や足が切れる。キャラの高さが画像の fill_ratio 以下になるようにする。"""
    img = img.convert("RGB")
    w, h = img.size
    bbox = figure_bbox(img)
    if not bbox:
        return img
    fig_h = bbox[3] - bbox[1]
    if fig_h <= h * fill_ratio:
        return img
    new_h = round(fig_h / fill_ratio)
    new_w = round(w * new_h / h)  # 縦横比は元のまま
    canvas = Image.new("RGB", (new_w, new_h), (255, 255, 255))
    canvas.paste(img, ((new_w - w) // 2, (new_h - h) // 2))
    return canvas


def overlay(a, b):
    """2枚をそろえて半透明で重ねる（素体と着衣の頭・肩・腰・足の位置の確認用）。"""
    a2, b2 = align([a, b])
    return Image.blend(a2, b2, 0.5)
