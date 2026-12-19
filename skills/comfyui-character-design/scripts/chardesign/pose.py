"""ControlNet（OpenPose）用のAポーズの骨格画像を描く。

OpenPose の18点（COCO順）と、controlnet_aux と同じ色・つなぎ方で描く。
xinsir/controlnet-openpose-sdxl-1.0 の作者は太めの線を推奨しているので、線は太くする。
キャラの右（R）は、正面を向いているので画像の左側になる。
"""
from PIL import Image, ImageDraw

# 座標: x は体の中心からの横位置、y は頭頂からの縦位置。どちらも身長（頭頂〜足裏）を1とした値
A_POSE = {
    "nose": (0.0, 0.070), "neck": (0.0, 0.150),
    "r_shoulder": (-0.085, 0.170), "r_elbow": (-0.130, 0.315), "r_wrist": (-0.170, 0.455),
    "l_shoulder": (0.085, 0.170), "l_elbow": (0.130, 0.315), "l_wrist": (0.170, 0.455),
    "r_hip": (-0.048, 0.500), "r_knee": (-0.055, 0.720), "r_ankle": (-0.062, 0.930),
    "l_hip": (0.048, 0.500), "l_knee": (0.055, 0.720), "l_ankle": (0.062, 0.930),
    "r_eye": (-0.020, 0.058), "l_eye": (0.020, 0.058),
    "r_ear": (-0.045, 0.068), "l_ear": (0.045, 0.068),
}
ORDER = ["nose", "neck", "r_shoulder", "r_elbow", "r_wrist", "l_shoulder", "l_elbow", "l_wrist",
         "r_hip", "r_knee", "r_ankle", "l_hip", "l_knee", "l_ankle", "r_eye", "l_eye", "r_ear", "l_ear"]
# controlnet_aux の limbSeq（1始まり）
LIMBS = [(2, 3), (2, 6), (3, 4), (4, 5), (6, 7), (7, 8), (2, 9), (9, 10), (10, 11), (2, 12), (12, 13),
         (13, 14), (2, 1), (1, 15), (15, 17), (1, 16), (16, 18)]
COLORS = [(255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0),
          (0, 255, 85), (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255), (0, 0, 255), (85, 0, 255),
          (170, 0, 255), (255, 0, 255), (255, 0, 170), (255, 0, 85)]


# 頭頂と足裏の位置（画像の高さに対する割合）。帽子・髪飾り・靴の厚みのぶん余白を残す
# （top=0.06, bottom=0.95 では魔女の帽子が上端、ブーツが下端にかかった。bottom=0.92 でも厚底のブーツがかかった）
DEFAULT_TOP = 0.12
DEFAULT_BOTTOM = 0.88


def keypoints(width, height, top=DEFAULT_TOP, bottom=DEFAULT_BOTTOM, pose=A_POSE):
    """画像上の座標（ORDER順）。頭頂を top、足裏を bottom（画像の高さに対する割合）に置く。"""
    fig_h = (bottom - top) * height
    cx = width / 2
    return [(cx + pose[k][0] * fig_h, top * height + pose[k][1] * fig_h) for k in ORDER]


def draw(width, height, **kw):
    pts = keypoints(width, height, **kw)
    img = Image.new("RGB", (width, height), (0, 0, 0))
    d = ImageDraw.Draw(img)
    w = max(4, round(height / 150))
    for i, (a, b) in enumerate(LIMBS):
        c = tuple(int(v * 0.6) for v in COLORS[i])
        d.line([pts[a - 1], pts[b - 1]], fill=c, width=w * 2)
    r = max(4, round(w * 0.8))
    for i, (x, y) in enumerate(pts):
        d.ellipse([x - r, y - r, x + r, y + r], fill=COLORS[i])
    return img
