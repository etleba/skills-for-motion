#!/usr/bin/env python3
"""Capture browser-rendered motion at controlled logical times, screen captured frames for flashing and moving area, and compare two frame sets.

capture drives a headless Chrome or Edge over the DevTools protocol: it loads a page at a fixed viewport and pixel ratio with seeded
Math.random, waits for fonts, seeks CSS animations, transitions, Web Animations and SVG SMIL (or a page-supplied seek function) to each
requested time, waits two animation frames so the frame has finished, and saves a PNG per time. screen applies the WCAG 2.2 general and
red flash definitions to a frame sequence and integrates the moving area over time. compare measures how far two frame sets differ.
Needs Pillow and numpy for screen and compare, and a Chromium browser for capture; a missing dependency reports NOT RUN.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from _ir_io import finding, main_wrapper, num, run_self_test, worst, write_text

TOOL = "browser_frame_capture"
PURPOSE = __doc__.strip().splitlines()[0]
FIELD_AREA_CSS_PX = 341 * 256
FLASH_AREA_LIMIT = 0.25 * FIELD_AREA_CSS_PX
WHITE_UV = (0.1978, 0.4683)

SEED_SCRIPT = """(() => { let s = %d >>> 0; Math.random = function () { s = (s + 0x6D2B79F5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; })();"""
SEEK_SCRIPT = """(async (t, seekFn) => {
  const out = {animations: 0, smil: 0, seek_fn: false};
  if (seekFn) { const f = (0, eval)(seekFn); if (typeof f === 'function') { await f(t); out.seek_fn = true; } }
  for (const a of document.getAnimations({subtree: true})) { try { a.pause(); a.currentTime = t; out.animations++; } catch (e) {} }
  for (const s of document.querySelectorAll('svg')) { if (s.pauseAnimations) { s.pauseAnimations(); s.setCurrentTime(t / 1000); out.smil++; } }
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  return out;
})(%s, %s)"""


# ---------------- minimal WebSocket client and DevTools session
class WebSocket:
    def __init__(self, url):
        u = urlparse(url)
        self.sock = socket.create_connection((u.hostname, u.port), timeout=60)
        key = base64.b64encode(os.urandom(16)).decode()
        request = (f"GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(request.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("browser closed the DevTools connection during the handshake")
            buf += chunk
        head, _, self.buf = buf.partition(b"\r\n\r\n")
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise ConnectionError("DevTools did not accept the WebSocket upgrade: " + head.split(b"\r\n")[0].decode(errors="replace"))

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(1 << 16)
            if not chunk:
                raise ConnectionError("DevTools connection closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    @staticmethod
    def encode(text, mask=None):
        payload = text.encode("utf-8")
        header = bytearray([0x81])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        mask = mask or os.urandom(4)
        header += mask
        return bytes(header) + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))

    def send(self, text):
        self.sock.sendall(self.encode(text))

    def recv(self):
        message = b""
        while True:
            b1, b2 = self._read(2)
            fin, op, ln = b1 & 0x80, b1 & 0x0F, b2 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", self._read(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", self._read(8))[0]
            data = self._read(ln)
            if op == 0x8:
                raise ConnectionError("DevTools closed the connection")
            if op == 0x9:
                self.sock.sendall(bytes([0x8A, 0x80]) + os.urandom(4))
                continue
            if op in (0x0, 0x1, 0x2):
                message += data
                if fin:
                    return message.decode("utf-8")

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class Devtools:
    def __init__(self, ws):
        self.ws, self.next_id, self.events = ws, 0, []

    def call(self, method, params=None, timeout=60):
        self.next_id += 1
        mid = self.next_id
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        end = time.time() + timeout
        while time.time() < end:
            self.ws.sock.settimeout(max(0.1, end - time.time()))
            try:
                msg = json.loads(self.ws.recv())
            except socket.timeout:
                break
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error'].get('message')}")
                return msg.get("result", {})
            if "method" in msg:
                self.events.append(msg["method"])
        raise TimeoutError(f"{method} did not answer in {timeout} s")

    def screenshot(self, first_wait=3, attempts=3):
        """Chrome 153 headless can leave the first Page.captureScreenshot unanswered for ever when it follows a seek of a running
        compositor animation (Runtime.evaluate keeps answering, and a second request is answered at once). Ask again after a short
        wait; replies to an abandoned id are ignored by call() because ids differ."""
        for n in range(attempts):
            try:
                return self.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False}, timeout=first_wait)
            except (TimeoutError, socket.timeout):
                if n == attempts - 1:
                    raise
        raise TimeoutError("Page.captureScreenshot did not answer")

    def wait_event(self, name, timeout=60):
        end = time.time() + timeout
        while time.time() < end:
            if name in self.events:
                self.events.remove(name)
                return True
            self.ws.sock.settimeout(max(0.1, end - time.time()))
            try:
                msg = json.loads(self.ws.recv())
            except socket.timeout:
                break
            if "method" in msg:
                self.events.append(msg["method"])
        return False


def find_browser(explicit=None):
    candidates = [explicit, os.environ.get("BROWSER_EXE")]
    candidates += [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                   r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                   "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/microsoft-edge"]
    for c in candidates:
        if c and Path(c).exists():
            return str(c)
    for name in ("google-chrome", "chromium", "chrome", "msedge"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _rm(path):
    def onexc(func, p, exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass
    try:
        shutil.rmtree(path, onexc=onexc)
    except TypeError:  # Python before 3.12
        shutil.rmtree(path, onerror=lambda f, p, e: (os.chmod(p, stat.S_IWRITE), f(p)))


def capture(url, out_dir, times, viewport, dpr, seed, seek_fn, reduced_motion, dark, browser, settle_ms, force):
    exe = find_browser(browser)
    if exe is None:
        return {"status": "NOT RUN", "findings": [finding("WARN", "no-browser", "no Chrome, Edge or Chromium was found; pass --browser or set BROWSER_EXE")]}
    out = Path(out_dir).expanduser().resolve()
    if out.exists() and any(out.glob("frame_*.png")) and not force:
        raise FileExistsError(f"{out} already holds frame_*.png files; pass --force to replace them")
    out.mkdir(parents=True, exist_ok=True)
    target = url if "://" in url else Path(url).resolve().as_uri()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    profile = tempfile.mkdtemp(prefix="ir_capture_")
    args = [exe, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
            "--hide-scrollbars", "--disable-lcd-text", "--font-render-hinting=none", "--allow-file-access-from-files", "--force-color-profile=srgb", f"--window-size={viewport[0]},{viewport[1]}", "about:blank"]
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ws = None
    try:
        info = None
        for _ in range(100):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as r:
                    tabs = [t for t in json.load(r) if t.get("type") == "page"]
                    if tabs:
                        info = tabs[0]
                        break
            except OSError:
                time.sleep(0.2)
        if info is None:
            raise RuntimeError("the browser did not open its DevTools port")
        ws = WebSocket(info["webSocketDebuggerUrl"])
        dt = Devtools(ws)
        version = dt.call("Browser.getVersion")
        dt.call("Page.enable")
        dt.call("Emulation.setDeviceMetricsOverride", {"width": viewport[0], "height": viewport[1], "deviceScaleFactor": dpr, "mobile": False})
        features = []
        if reduced_motion:
            features.append({"name": "prefers-reduced-motion", "value": "reduce"})
        features.append({"name": "prefers-color-scheme", "value": "dark" if dark else "light"})
        dt.call("Emulation.setEmulatedMedia", {"features": features})
        dt.call("Page.addScriptToEvaluateOnNewDocument", {"source": SEED_SCRIPT % seed})
        dt.events.clear()
        dt.call("Page.navigate", {"url": target})
        if not dt.wait_event("Page.loadEventFired", 60):
            raise TimeoutError("the page did not finish loading in 60 s")
        dt.call("Runtime.evaluate", {"expression": "document.fonts ? document.fonts.ready.then(() => true) : true", "awaitPromise": True}, 60)
        if settle_ms:
            time.sleep(settle_ms / 1000.0)
        frames = []
        for i, t in enumerate(times):
            res = dt.call("Runtime.evaluate", {"expression": SEEK_SCRIPT % (json.dumps(t), json.dumps(seek_fn)), "awaitPromise": True, "returnByValue": True}, 60)
            if "exceptionDetails" in res:
                raise RuntimeError("seek script failed: " + json.dumps(res["exceptionDetails"])[:300])
            seek = res.get("result", {}).get("value", {})
            shot = dt.screenshot()
            data = base64.b64decode(shot["data"])
            path = out / f"frame_{i:04d}.png"
            path.write_bytes(data)
            w, h = struct.unpack(">II", data[16:24])
            frames.append({"file": path.name, "time_ms": t, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "pixels": [w, h], "seek": seek})
        findings = []
        if frames and not any(f["seek"].get("animations") or f["seek"].get("smil") or f["seek"].get("seek_fn") for f in frames):
            findings.append(finding("WARN", "nothing-to-seek", "no CSS animation, Web Animation, SMIL timeline or seek function was found; the frames show a static page, or motion driven by script that this capture cannot seek. Expose window.seek(ms) in the page and pass --seek-fn"))
        manifest = {"tool": TOOL, "url": target, "browser": version.get("product"), "viewport_css_px": list(viewport), "device_pixel_ratio": dpr, "random_seed": seed,
                    "reduced_motion": reduced_motion, "color_scheme": "dark" if dark else "light", "times_ms": times, "frames": frames, "findings": findings,
                    "note": "Equal logical times do not make frames identical across machines; fonts, GPU and platform text rendering still differ."}
        (out / "capture.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        manifest["status"] = worst(findings)
        manifest["output_dir"] = str(out)
        return manifest
    finally:
        if ws:
            ws.close()
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        time.sleep(0.3)
        _rm(profile)


# ---------------- frame analysis (numpy, Pillow)
def _frames_from_dir(path, np, Image):
    files = sorted(Path(path).glob("*.png"), key=lambda p: [int(t) if t.isdigit() else t for t in __import__("re").split(r"(\d+)", p.name)])
    if not files:
        raise ValueError(f"no PNG frames in {path}")
    out = []
    for f in files:
        with Image.open(f) as im:
            out.append(np.asarray(im.convert("RGB"), dtype=np.int16))
    return files, out


def _states(np, rgb):
    c = rgb.astype(np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    x = 0.4124 * r + 0.3576 * g + 0.1805 * b
    z = 0.0193 * r + 0.1192 * g + 0.9505 * b
    den = x + 15 * lum + 3 * z
    safe = np.where(den > 1e-9, den, 1.0)
    u = np.where(den > 1e-9, 4 * x / safe, WHITE_UV[0])
    v = np.where(den > 1e-9, 9 * lum / safe, WHITE_UV[1])
    total = rgb.astype(np.float64).sum(axis=2)
    red = (total > 0) & (rgb[..., 0] / np.where(total > 0, total, 1) >= 0.8)
    return lum, red, u, v


def screen(frames_dir, times_ms, css_scale, viewport):
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        return {"status": "NOT RUN", "findings": [finding("WARN", "not-run", f"numpy and Pillow are needed to screen frames ({exc})")]}
    files, frames = _frames_from_dir(frames_dir, np, Image)
    if len(times_ms) != len(frames):
        raise ValueError(f"{len(frames)} frames but {len(times_ms)} times")
    states = [_states(np, f) for f in frames]
    shape = frames[0].shape[:2]
    extreme = states[0][0].copy()
    direction = np.zeros(shape, np.int8)
    ru, rv, rflag = states[0][2].copy(), states[0][3].copy(), states[0][1].copy()
    general, red_m = [], []
    for k in range(1, len(frames)):
        lum, red, u, v = states[k]
        delta = lum - extreme
        rising = (delta >= 0.1) & (direction <= 0)
        falling = (delta <= -0.1) & (direction >= 0)
        darker = np.minimum(lum, extreme)
        trans = (rising | falling) & (darker < 0.8)
        cont = ((direction > 0) & (lum > extreme)) | ((direction < 0) & (lum < extreme))
        extreme = np.where(trans | cont, lum, extreme)
        direction = np.where(rising & trans, 1, np.where(falling & trans, -1, direction)).astype(np.int8)
        chroma = np.hypot(u - ru, v - rv)
        rt = (chroma > 0.2) & (red | rflag)
        ru, rv, rflag = np.where(rt, u, ru), np.where(rt, v, rv), np.where(rt, red, rflag)
        general.append((times_ms[k], trans))
        red_m.append((times_ms[k], rt))

    def window(marks):
        best = {"max_transitions": 0, "flashing_area_css_px": 0.0, "window_start_ms": None}
        for i, (t0, _) in enumerate(marks):
            counts = np.zeros(shape, np.int32)
            for t, m in marks[i:]:
                if t >= t0 + 1000:
                    break
                counts += m
            area = float((counts >= 7).sum()) * css_scale ** 2
            if counts.max() > best["max_transitions"] or area > best["flashing_area_css_px"]:
                best = {"max_transitions": int(max(best["max_transitions"], counts.max())), "flashing_area_css_px": max(best["flashing_area_css_px"], area), "window_start_ms": t0}
        return best

    findings, res = [], {}
    for kind, marks in (("general", general), ("red", red_m)):
        r = window(marks) if marks else {"max_transitions": 0, "flashing_area_css_px": 0.0, "window_start_ms": None}
        r["flashes_per_second_max"] = r["max_transitions"] / 2.0
        res[kind] = r
        if r["flashing_area_css_px"] > FLASH_AREA_LIMIT:
            findings.append(finding("FAIL", f"{kind}-flash", f"{kind} flashing above three per second over more than the area limit ({r['flashing_area_css_px']:.0f} against {FLASH_AREA_LIMIT:.0f} CSS px)", **r))
        elif r["max_transitions"] >= 7:
            findings.append(finding("WARN", f"{kind}-flash-small-area", f"{kind} flashing above three per second in an area under the limit; avoid it where you can", **r))
    area_s, peak, moving = 0.0, 0.0, 0.0
    vp = viewport[0] * viewport[1]
    for k in range(1, len(frames)):
        dt = (times_ms[k] - times_ms[k - 1]) / 1000.0
        changed = float((np.abs(frames[k] - frames[k - 1]).max(axis=2) > 8).sum()) * css_scale ** 2
        if changed:
            area_s += changed / vp * dt
            peak = max(peak, changed / (shape[0] * shape[1] * css_scale ** 2))
            moving += dt * 1000.0
    return {"status": worst(findings), "frames": len(frames), "flash_area_limit_css_px": FLASH_AREA_LIMIT, "general_flash": res["general"], "red_flash": res["red"],
            "moving_area": {"viewport_area_seconds": round(area_s, 9), "peak_changed_fraction": round(peak, 4), "moving_ms": moving,
                            "note": "an exposure proxy for comparing versions under the same viewing conditions; not a comfort or medical threshold, and overlapping layers are counted once because pixels are compared, not layers"},
            "findings": findings, "note": "screening proxy following the WCAG 2.2 definitions; not a certified flash test"}


def compare(a_dir, b_dir, threshold):
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        return {"status": "NOT RUN", "findings": [finding("WARN", "not-run", f"numpy and Pillow are needed to compare frames ({exc})")]}
    fa, A = _frames_from_dir(a_dir, np, Image)
    fb, B = _frames_from_dir(b_dir, np, Image)
    findings, rows = [], []
    if len(A) != len(B):
        findings.append(finding("FAIL", "frame-count", f"{len(A)} frames against {len(B)}"))
    for i, (x, y, n1, n2) in enumerate(zip(A, B, fa, fb)):
        if x.shape != y.shape:
            findings.append(finding("FAIL", "size-mismatch", f"frame {i}: {x.shape[:2]} against {y.shape[:2]}"))
            continue
        d = np.abs(x - y).max(axis=2)
        rows.append({"index": i, "a": n1.name, "b": n2.name, "max_abs_diff": int(d.max()), "mean_abs_diff": round(float(np.abs(x - y).mean()), 4), "pixels_over_threshold": int((d > threshold).sum()), "fraction_over_threshold": round(float((d > threshold).mean()), 6)})
    bad = [r for r in rows if r["pixels_over_threshold"]]
    if bad:
        findings.append(finding("WARN", "frames-differ", f"{len(bad)} of {len(rows)} frames differ by more than {threshold} in some channel; look at those frames before accepting the change", first=bad[0]))
    return {"status": worst(findings), "threshold": threshold, "frames": rows, "findings": findings}


def _parse_times(args):
    if args.times:
        return [num(float(t), "times", minimum=0) for t in args.times.split(",")]
    fps, dur = num(args.fps, "fps", exclusive_min=0), num(args.duration_ms, "duration_ms", exclusive_min=0)
    n = int(round(dur / 1000.0 * fps))
    return [round(i * 1000.0 / fps, 3) for i in range(n + 1)]


def _vp(text):
    w, h = text.lower().split("x")
    return int(w), int(h)


def _self_test():
    checks = []
    msg = WebSocket.encode('{"a":1}', b"\x01\x02\x03\x04")
    body = bytes(b ^ b"\x01\x02\x03\x04"[i % 4] for i, b in enumerate(msg[6:]))
    checks.append(("WebSocket text frame is masked and round-trips", msg[0] == 0x81 and msg[1] & 0x80 and body == b'{"a":1}', ""))
    big = WebSocket.encode("x" * 70000, b"\0\0\0\0")
    checks.append(("a 70 000 byte message uses the 64-bit length form", big[1] & 0x7F == 127 and struct.unpack(">Q", big[2:10])[0] == 70000, ""))
    checks.append(("the seeded PRNG script carries the seed", "5 >>> 0" in SEED_SCRIPT % 5, ""))
    try:
        import numpy as np
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            blink = Path(tmp) / "blink"
            steady = Path(tmp) / "steady"
            blink.mkdir()
            steady.mkdir()
            for i in range(20):
                Image.fromarray(np.full((60, 80, 3), 255 if i % 2 == 0 else 0, np.uint8)).save(blink / f"f{i:03d}.png")
                Image.fromarray(np.full((60, 80, 3), 90, np.uint8)).save(steady / f"f{i:03d}.png")
            times = [i * 50.0 for i in range(20)]
            r = screen(blink, times, 8.0, (320, 240))
            checks.append(("10 flashes a second over the whole frame is a general flash FAIL", r["status"] == "FAIL" and r["general_flash"]["max_transitions"] >= 7, r["general_flash"]))
            r2 = screen(steady, times, 8.0, (320, 240))
            checks.append(("a steady frame passes with zero moving time", r2["status"] == "PASS" and r2["moving_area"]["moving_ms"] == 0, r2["moving_area"]))
            slow = Path(tmp) / "slow"
            slow.mkdir()
            for i in range(20):
                Image.fromarray(np.full((60, 80, 3), 255 if (i // 10) % 2 == 0 else 0, np.uint8)).save(slow / f"f{i:03d}.png")
            r3 = screen(slow, times, 8.0, (320, 240))
            checks.append(("one change in a second is not a flash", r3["status"] == "PASS", r3["general_flash"]))
            c = compare(blink, steady, 8)
            checks.append(("compare reports differing frames", c["status"] == "WARN" and c["frames"][0]["max_abs_diff"] == 165, c["frames"][0]))
            c2 = compare(steady, steady, 8)
            checks.append(("identical sets compare clean", c2["status"] == "PASS", ""))
    except ImportError:
        checks.append(("screen and compare self-test: NOT RUN (numpy or Pillow missing)", True, ""))
    exe = find_browser()
    if exe is None:
        checks.append(("live capture: NOT RUN (no Chrome, Edge or Chromium found)", True, ""))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "t.html"
            page.write_text("""<!doctype html><meta charset=utf-8><style>html,body{margin:0;background:#fff}#b{position:absolute;top:20px;left:0;width:20px;height:20px;background:#000;
animation:m 1s linear forwards}@keyframes m{from{left:0}to{left:100px}}</style><div id=b></div>
<svg width=200 height=60 style="position:absolute;top:60px;left:0"><rect id=s x=0 y=10 width=20 height=20 fill="#f00"><animate attributeName="x" from="0" to="100" dur="1s" fill="freeze"/></rect></svg>
<script>window.rnd=Math.random();</script>""", encoding="utf-8")
            out = Path(tmp) / "frames"
            try:
                m = capture(str(page), out, [0, 500, 1000], (240, 140), 1, 7, None, False, False, None, 100, False)
                if m["status"] == "NOT RUN":
                    checks.append(("live capture: NOT RUN", True, m["findings"]))
                else:
                    from PIL import Image
                    import numpy as np
                    xs = []
                    sx = []
                    for f in m["frames"]:
                        a = np.asarray(Image.open(out / f["file"]).convert("RGB"), dtype=np.int16)
                        row = a[30]
                        dark = np.where(row.sum(axis=1) < 100)[0]
                        xs.append(int(dark.min()) if dark.size else -1)
                        red = np.where((a[80, :, 0] > 200) & (a[80, :, 1] < 60))[0]
                        sx.append(int(red.min()) if red.size else -1)
                    checks.append(("CSS animation is seeked to 0, 500 and 1000 ms (box at 0, 50, 100 px)", all(abs(x - e) <= 2 for x, e in zip(xs, (0, 50, 100))), xs))
                    checks.append(("SVG SMIL is seeked to the same times", all(abs(x - e) <= 2 for x, e in zip(sx, (0, 50, 100))), sx))
                    checks.append(("the capture manifest records the browser and seek counts", bool(m["browser"]) and m["frames"][0]["seek"]["animations"] >= 1 and m["frames"][0]["seek"]["smil"] >= 1, m["frames"][0]["seek"]))
            except Exception as exc:  # noqa: BLE001
                checks.append(("live capture raised an error", False, repr(exc)))
    return run_self_test(TOOL, checks)


def main():
    ap = argparse.ArgumentParser(prog=TOOL, description=PURPOSE)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("capture", help="save a PNG per logical time from a page")
    p.add_argument("--url", required=True, help="http(s) URL or a local HTML file path")
    p.add_argument("--out-dir", required=True, help="folder for frame_0000.png, ... and capture.json")
    p.add_argument("--times", help="comma-separated logical times in milliseconds")
    p.add_argument("--fps", type=float, default=30, help="with --duration-ms, one frame per 1000/fps ms")
    p.add_argument("--duration-ms", type=float, default=1000)
    p.add_argument("--viewport", default="800x600", help="CSS pixels, WIDTHxHEIGHT")
    p.add_argument("--dpr", type=float, default=1.0, help="device pixel ratio")
    p.add_argument("--seed", type=int, default=1, help="seed for Math.random before any page script runs")
    p.add_argument("--seek-fn", help="JavaScript expression naming a page function f(ms) that moves script-driven motion to that time, for example window.seek")
    p.add_argument("--reduced-motion", action="store_true", help="emulate prefers-reduced-motion: reduce")
    p.add_argument("--dark", action="store_true", help="emulate prefers-color-scheme: dark")
    p.add_argument("--browser", help="path to Chrome, Edge or Chromium (or set BROWSER_EXE)")
    p.add_argument("--settle-ms", type=float, default=0, help="extra wait after load and fonts, for assets that load late")
    p.add_argument("--force", action="store_true", help="replace existing frame_*.png in --out-dir")
    p = sp.add_parser("screen", help="screen a frame sequence for flashing and moving area")
    p.add_argument("--frames-dir", required=True)
    p.add_argument("--times", help="comma-separated time of each frame in milliseconds")
    p.add_argument("--fps", type=float, default=30, help="used when --times is absent")
    p.add_argument("--css-scale", type=float, default=1.0, help="CSS pixels per frame pixel (1 for dpr 1; 1/dpr for retina captures)")
    p.add_argument("--viewport", default="1280x800", help="viewport the movement is expressed against")
    p.add_argument("--output", help="write the JSON report here as well as printing it")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("compare", help="measure how two frame sets differ")
    p.add_argument("--a-dir", required=True)
    p.add_argument("--b-dir", required=True)
    p.add_argument("--threshold", type=int, default=8, help="per-channel difference counted as a changed pixel")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return _self_test()
    if not a.cmd:
        ap.error("choose capture, screen or compare, or --self-test")
    if a.cmd == "capture":
        rep = capture(a.url, a.out_dir, _parse_times(a), _vp(a.viewport), a.dpr, a.seed, a.seek_fn, a.reduced_motion, a.dark, a.browser, a.settle_ms, a.force)
    elif a.cmd == "screen":
        times = [float(t) for t in a.times.split(",")] if a.times else None
        if times is None:
            n = len(list(Path(a.frames_dir).glob("*.png")))
            times = [i * 1000.0 / a.fps for i in range(n)]
        rep = screen(a.frames_dir, times, a.css_scale, _vp(a.viewport))
    else:
        rep = compare(a.a_dir, a.b_dir, a.threshold)
    rep = {"tool": TOOL, "operation": a.cmd, **rep}
    text = json.dumps(rep, indent=2) + "\n"
    if getattr(a, "output", None):
        write_text(a.output, text, a.force)
    sys.stdout.write(text)
    return 1 if rep.get("status") == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))
