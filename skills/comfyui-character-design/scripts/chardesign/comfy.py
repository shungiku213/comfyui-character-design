"""ComfyUI の HTTP API クライアント。"""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path


class ComfyError(RuntimeError):
    pass


class Comfy:
    def __init__(self, url, label):
        self.url = url.rstrip("/")
        self.label = label  # "サブPC" / "メインPC"（メッセージ用）
        self.client_id = str(uuid.uuid4())

    # --- 低レベル ---
    def _json(self, path, data=None, timeout=30):
        body, headers = None, {}
        if data is not None:
            body = json.dumps(data).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.url + path, data=body, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def stats(self, timeout=5):
        return self._json("/system_stats", timeout=timeout)

    def alive(self):
        try:
            self.stats(timeout=3)
            return True
        except Exception:
            return False

    def require(self):
        if not self.alive():
            raise ComfyError(
                f"{self.label}の ComfyUI（{self.url}）に接続できません。\n"
                "  - ComfyUI が --listen 付きで起動しているか（サブPC）\n"
                "  - IPアドレスが変わっていないか（変わったら設定ファイルの url を直す）\n"
                "  - ファイアウォールで8188番ポートを許可しているか")

    def options(self, node, field):
        """ノードの選択肢（モデル名など）の一覧。"""
        info = self._json(f"/object_info/{node}")
        spec = info.get(node, {}).get("input", {}).get("required", {}).get(field, [[]])
        names = spec[0]
        if isinstance(names, str) and len(spec) > 1:  # ["COMBO", {"options": [...]}]
            names = spec[1].get("options", [])
        return list(names)

    def resolve(self, node, field, wanted):
        """完全一致、なければ部分一致が1件だけのものを返す。"""
        names = self.options(node, field)
        if wanted in names:
            return wanted
        hits = [n for n in names if wanted.lower() in n.lower()]
        if len(hits) == 1:
            return hits[0]
        raise ComfyError(f"{self.label}の {node}.{field} で '{wanted}' を特定できません。候補: {hits or names}")

    def upload(self, path):
        """画像を input/claude/ に上げ、LoadImage に渡す名前を返す。"""
        path = Path(path)
        boundary = "----chardesign" + uuid.uuid4().hex
        parts = []
        for name, value in (("type", "input"), ("subfolder", "claude"), ("overwrite", "true")):
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode())
        parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{path.name}\"\r\n"
                      "Content-Type: image/png\r\n\r\n").encode() + path.read_bytes() + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        req = urllib.request.Request(self.url + "/upload/image", data=b"".join(parts),
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            info = json.loads(r.read().decode("utf-8"))
        return f"{info['subfolder']}/{info['name']}" if info.get("subfolder") else info["name"]

    def run(self, graph, timeout=900):
        """グラフを実行し、出力画像のバイト列のリストと所要秒数を返す。"""
        try:
            resp = self._json("/prompt", {"prompt": graph, "client_id": self.client_id})
        except urllib.error.HTTPError as e:
            raise ComfyError(f"{self.label}の /prompt が拒否しました ({e.code}): "
                             f"{e.read().decode('utf-8', 'replace')[:1500]}")
        pid = resp["prompt_id"]
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                hist = self._json(f"/history/{pid}")
            except (urllib.error.URLError, OSError):  # 一時的な切断・タイムアウトは待ち直す
                hist = {}
            entry = hist.get(pid)
            if entry:
                status = entry.get("status", {})
                if status.get("status_str") == "error":
                    raise ComfyError(f"{self.label}でエラー: "
                                     f"{json.dumps(status.get('messages', []), ensure_ascii=False)[:800]}")
                if entry.get("outputs"):
                    images = []
                    for out in entry["outputs"].values():
                        for im in out.get("images", []):
                            q = urllib.parse.urlencode({"filename": im["filename"],
                                                        "subfolder": im.get("subfolder", ""),
                                                        "type": im.get("type", "output")})
                            with urllib.request.urlopen(f"{self.url}/view?{q}", timeout=120) as r:
                                images.append(r.read())
                    return images, round(time.time() - t0, 1)
            time.sleep(1.5)
        raise ComfyError(f"{timeout}秒以内に終わりませんでした (prompt_id={pid})")


def ensure_main_running(comfy, launch_dir, wait=180):
    """メインPCの ComfyUI が止まっていれば、ポータブル版を新しいコンソールで起動し、応答するまで待つ。"""
    if comfy.alive():
        return False
    if not launch_dir:
        comfy.require()
    d = Path(launch_dir)
    py = d / "python_embeded" / "python.exe"
    if not py.exists():
        raise ComfyError(f"メインPCの ComfyUI が起動しておらず、{py} も見つかりません。"
                         "設定ファイルの main.launch_dir を確認してください。")
    print(f"[info] メインPCの ComfyUI を起動します（{d}）", file=sys.stderr)
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    subprocess.Popen([str(py), "-s", "ComfyUI\\main.py", "--windows-standalone-build"],
                     cwd=str(d), creationflags=flags)
    t0 = time.time()
    while time.time() - t0 < wait:
        if comfy.alive():
            print(f"[info] 起動しました（{round(time.time() - t0)}秒）", file=sys.stderr)
            return True
        time.sleep(3)
    raise ComfyError(f"メインPCの ComfyUI が{wait}秒以内に応答しませんでした。開いたコンソールのエラーを確認してください。")
