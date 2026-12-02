#!/usr/bin/env python3
"""Check target sizes, focus, text scaling and host preferences in a page as a real browser renders it, or check target geometry from a list.

page     loads an HTML file in headless Chrome or Edge over the DevTools protocol, once for each emulated condition, and measures:
         - interactive targets: size and spacing against WCAG 2.2 SC 2.5.8 (24 CSS px, or an undersized target whose 24 px circle meets no other
           target or circle), overlapping hit areas, inline targets and other exceptions you list;
         - focus: for every focusable element in turn, whether focusing it changes how it looks (outline, shadow, border, background, underline),
           the contrast of the indicator against its surround, and how much of the element is covered by other content once focused (sticky headers,
           overlays), SC 2.4.7 and 2.4.11;
         - reflow at 320 x 640 CSS px (SC 1.4.10) and at the other viewports you give, with two-dimensional scrolling reported;
         - text spacing: line height 1.5, paragraph spacing 2, letter spacing 0.12 and word spacing 0.16 times the font size applied together (SC 1.4.12),
           reporting text newly clipped or overflowing;
         - preferences: running animations and transitions with prefers-reduced-motion reduce against no preference, and under forced colours the
           interactive elements that lose their boundary (custom controls with no border, outline or underline), plus dark, increased contrast and
           reduced transparency; --screenshots saves a picture of each condition for a person to look at.
targets  takes {"targets": [{"id", "x", "y", "w", "h", "exception": "inline|equivalent|essential|user-agent"}]} or {"states": [{"name", "targets": [...]}]}
         for animated or reflowed states, and applies the same size, spacing and overlap rules without a browser.
Measurements describe this browser at these settings. Real assistive technology, other engines and real devices are not covered. If no browser is
found, page mode reports NOT RUN.

Usage:
  rendered_state_check.py page FILE.html [--viewports 1280x800,320x640] [--modes default,reduced-motion,forced-colors,dark,contrast-more,reduced-transparency]
        [--minimum 24] [--settle-ms 600] [--screenshots DIR] [--output r.json] [--force]
  rendered_state_check.py targets targets.json [--minimum 24] [--output r.json] [--force]
  rendered_state_check.py --self-test
Exit codes: 0 PASS or WARN, 1 FAIL, 2 invalid input or refused overwrite. 3 browser not found (NOT RUN).
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_colour import wcag_ratio  # noqa: E402
from _access_io import emit_json, finding, finite, load_json, overall, parse_size, write_bytes  # noqa: E402

BROWSERS = (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

# Every condition starts from no user preference, so the result does not depend on the host's own
# settings (CI runners on macOS and Windows report prefers-reduced-motion: reduce by default).
BASE_MEDIA = [("prefers-reduced-motion", "no-preference"), ("forced-colors", "none"), ("prefers-color-scheme", "light"),
              ("prefers-contrast", "no-preference"), ("prefers-reduced-transparency", "no-preference")]
MODES = {
    "default": [],
    "reduced-motion": [("prefers-reduced-motion", "reduce")],
    "forced-colors": [("forced-colors", "active")],
    "dark": [("prefers-color-scheme", "dark")],
    "contrast-more": [("prefers-contrast", "more")],
    "reduced-transparency": [("prefers-reduced-transparency", "reduce")],
}


# ---------------------------------------------------------------- target geometry (SC 2.5.8)

def _circle_hits_rect(cx, cy, r, rect):
    x, y, w, h = rect
    dx = max(x - cx, 0.0, cx - (x + w))
    dy = max(y - cy, 0.0, cy - (y + h))
    return math.hypot(dx, dy) < r - 1e-9


def check_targets(targets, minimum=24.0):
    """SC 2.5.8: a target is fine at minimum x minimum; an undersized one needs a free circle of that diameter centred on its box."""
    findings, rows = [], []
    items = []
    for i, t in enumerate(targets):
        for key in ("x", "y", "w", "h"):
            finite(t.get(key), f"targets[{i}].{key}")
        items.append({"id": str(t.get("id", i)), "rect": (float(t["x"]), float(t["y"]), float(t["w"]), float(t["h"])), "exception": t.get("exception")})
    r = minimum / 2.0
    for a in items:
        x, y, w, h = a["rect"]
        centre = (x + w / 2.0, y + h / 2.0)
        under = w < minimum or h < minimum
        row = {"id": a["id"], "size": [round(w, 1), round(h, 1)], "undersized": under, "exception": a["exception"], "ok": True, "reason": None}
        if under and not a["exception"]:
            blockers = []
            for b in items:
                if b is a:
                    continue
                if _circle_hits_rect(centre[0], centre[1], r, b["rect"]):
                    blockers.append(b["id"])
                    continue
                bx, by, bw, bh = b["rect"]
                if (bw < minimum or bh < minimum) and not b["exception"] and math.hypot(centre[0] - (bx + bw / 2), centre[1] - (by + bh / 2)) < minimum - 1e-9:
                    blockers.append(b["id"])
            if blockers:
                row.update(ok=False, reason=f"undersized and a {minimum:g} px circle on it meets {', '.join(blockers[:4])}")
                findings.append(finding("FAIL", "target-too-small-and-crowded", f"{a['id']} is {w:.0f} x {h:.0f} px and its {minimum:g} px circle meets {', '.join(blockers[:4])}; enlarge it to "
                                        f"{minimum:g} x {minimum:g}, add space, or make its hit area larger than its drawing", target=a["id"], size=[w, h], near=blockers[:6]))
            else:
                row["reason"] = "undersized, passes through the spacing exception"
        rows.append(row)
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            ax, ay, aw, ah = a["rect"]
            bx, by, bw, bh = b["rect"]
            ox, oy = min(ax + aw, bx + bw) - max(ax, bx), min(ay + ah, by + bh) - max(ay, by)
            if ox > 0.5 and oy > 0.5 and not (a["exception"] == "inline" or b["exception"] == "inline"):
                findings.append(finding("WARN", "hit-areas-overlap", f"{a['id']} and {b['id']} overlap by {ox:.0f} x {oy:.0f} px; a tap in the overlap is ambiguous", targets=[a["id"], b["id"]]))
    return rows, findings


# ---------------------------------------------------------------- DevTools protocol (stdlib WebSocket)

class WebSocket:
    def __init__(self, host, port, path, timeout=30):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("browser closed the connection during the handshake")
            buf += chunk
        head, _, rest = buf.partition(b"\r\n\r\n")
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise RuntimeError("DevTools handshake refused: " + head.split(b"\r\n")[0].decode(errors="replace"))
        self.buf = rest

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(1 << 20)
            if not chunk:
                raise RuntimeError("DevTools connection closed")
            self.buf += chunk
        data, self.buf = self.buf[:n], self.buf[n:]
        return data

    def send(self, text):
        payload = text.encode("utf-8")
        header = bytearray([0x81])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            header += bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload)) if n < 4096 else (
            int.from_bytes(payload, "little") ^ int.from_bytes((mask * (n // 4 + 1))[:n], "little")).to_bytes(n, "little")
        self.sock.sendall(bytes(header) + masked)

    def recv(self):
        message = b""
        while True:
            b1, b2 = self._read(2)
            opcode, fin, length = b1 & 0x0F, b1 & 0x80, b2 & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._read(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._read(8))[0]
            data = self._read(length)
            if opcode == 0x9:
                self.sock.sendall(bytes([0x8A, 0x80]) + os.urandom(4))
                continue
            if opcode == 0x8:
                raise RuntimeError("browser closed the DevTools connection")
            message += data
            if fin:
                return message.decode("utf-8", errors="replace")


class Browser:
    def __init__(self, exe, width, height, scale=1.0):
        self.profile = tempfile.mkdtemp(prefix="rsc_profile_")
        self.proc = subprocess.Popen([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                                      "--remote-debugging-port=0", "--remote-allow-origins=*", f"--user-data-dir={self.profile}",
                                      f"--window-size={int(width)},{int(height)}", "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = Path(self.profile) / "DevToolsActivePort"
        deadline = time.time() + 30
        while not port_file.exists() and time.time() < deadline:
            time.sleep(0.1)
        if not port_file.exists():
            self.close()
            raise RuntimeError("the browser did not open a DevTools port")
        time.sleep(0.3)
        self.port = int(port_file.read_text().splitlines()[0])
        targets = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=15).read())
        page = next(t for t in targets if t.get("type") == "page")
        path = "/" + page["webSocketDebuggerUrl"].split("/", 3)[3]
        self.ws = WebSocket("127.0.0.1", self.port, path)
        self.next_id = 0
        self.version = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/version", timeout=15).read()).get("Browser")

    def call(self, method, **params):
        self.next_id += 1
        mine = self.next_id
        self.ws.send(json.dumps({"id": mine, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mine:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error'].get('message')}")
                return msg.get("result", {})

    def evaluate(self, expression):
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in result:
            raise RuntimeError("page script failed: " + json.dumps(result["exceptionDetails"])[:300])
        return result["result"].get("value")

    def close(self):
        try:
            self.proc.kill()
            self.proc.wait(timeout=10)
        except Exception:
            pass
        shutil.rmtree(self.profile, ignore_errors=True)


def find_browser():
    explicit = os.environ.get("BROWSER")
    for candidate in ([explicit] if explicit else []) + list(BROWSERS):
        if candidate and Path(candidate).exists():
            return candidate
    return shutil.which("chrome") or shutil.which("msedge") or shutil.which("chromium")


MEASURE_JS = r"""
(() => {
  const vis = el => { const r = el.getBoundingClientRect(), cs = getComputedStyle(el); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0; };
  const sel = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[role=link],[role=checkbox],[role=tab],[role=menuitem],[role=switch],[tabindex]:not([tabindex="-1"]),[onclick]';
  const name = el => (el.getAttribute('aria-label') || el.getAttribute('title') || el.innerText || el.value || el.alt || '').trim().replace(/\s+/g, ' ').slice(0, 50);
  const path = el => { if (!el || !el.tagName) return ''; let s = el.tagName.toLowerCase(); if (el.id) s += '#' + el.id; else if (el.classList && el.classList.length) s += '.' + [...el.classList].slice(0, 2).join('.'); return s; };
  const bgOf = el => { let e = el; while (e) { const c = getComputedStyle(e).backgroundColor; const m = c.match(/[\d.]+/g); if (m && (m.length < 4 || +m[3] > 0.95) && !(m.length >= 4 && +m[3] === 0)) return c; e = e.parentElement; } return 'rgb(255,255,255)'; };
  const snap = el => { const c = getComputedStyle(el); return { outline: c.outlineStyle + ' ' + c.outlineWidth + ' ' + c.outlineColor, shadow: c.boxShadow, border: c.borderTopWidth + c.borderTopStyle + c.borderTopColor + c.borderBottomWidth + c.borderBottomColor, bg: c.backgroundColor, deco: c.textDecorationLine, color: c.color }; };
  const els = [...document.querySelectorAll(sel)].filter(vis);
  const targets = els.map(el => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    const inline = el.tagName === 'A' && cs.display === 'inline' && el.parentElement && el.parentElement.innerText.length > (el.innerText || '').length + 20;
    const ua = ['INPUT', 'SELECT'].includes(el.tagName) && !(cs.appearance === 'none' || cs.webkitAppearance === 'none');
    return { id: path(el) + (name(el) ? ' "' + name(el) + '"' : ''), x: r.x + scrollX, y: r.y + scrollY, w: r.width, h: r.height, exception: inline ? 'inline' : (ua ? 'user-agent' : null),
             native: ['A', 'BUTTON', 'INPUT', 'SELECT', 'TEXTAREA', 'SUMMARY'].includes(el.tagName),
             boundary: ['borderTopWidth', 'borderBottomWidth', 'borderLeftWidth', 'borderRightWidth'].some(k => parseFloat(cs[k]) > 0 && cs[k.replace('Width', 'Style')] !== 'none') || cs.textDecorationLine.includes('underline') || (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0) };
  });
  const focus = [];
  const focusable = els.filter(e => !e.disabled && e.tabIndex >= 0).slice(0, 80);
  const active0 = document.activeElement;
  for (const el of focusable) {
    const before = snap(el); el.focus({ preventScroll: false }); const after = snap(el); const r = el.getBoundingClientRect();
    let hit = 0, tot = 0;
    for (let i = 1; i <= 5; i++) for (let j = 1; j <= 5; j++) { const px = r.left + r.width * i / 6, py = r.top + r.height * j / 6; if (px < 0 || py < 0 || px > innerWidth || py > innerHeight) continue; tot++; const top = document.elementFromPoint(px, py); if (top && !(el.contains(top) || top.contains(el))) hit++; }
    const changed = ['outline', 'shadow', 'border', 'bg', 'deco'].filter(k => before[k] !== after[k]);
    focus.push({ id: path(el) + (name(el) ? ' "' + name(el) + '"' : ''), changed, outline: after.outline, shadow: after.shadow, bg: bgOf(el), visibleMatch: el.matches(':focus-visible'), covered: tot ? hit / tot : 0, sampled: tot, offscreen: tot === 0 });
  }
  if (active0 && active0.focus) active0.focus(); else if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
  const clipped = [...document.querySelectorAll('body *')].filter(e => { const cs = getComputedStyle(e); if (!e.childNodes.length || !(e.innerText || '').trim() || (e.clientWidth <= 1 && e.clientHeight <= 1)) return false; const hidden = ['hidden', 'clip'].includes(cs.overflowX) || ['hidden', 'clip'].includes(cs.overflowY); return hidden && e.clientHeight > 0 && (e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1); }).map(e => path(e) + ' "' + (e.innerText || '').trim().slice(0, 30) + '"');
  const anims = document.getAnimations().map(a => { const t = a.effect && a.effect.getComputedTiming ? a.effect.getComputedTiming() : {}; return { kind: a.constructor.name, target: path(a.effect && a.effect.target), name: a.animationName || a.transitionProperty || '', state: a.playState, infinite: t.iterations === Infinity }; });
  const q = s => matchMedia(s).matches;
  return { viewport: [innerWidth, innerHeight], scale: devicePixelRatio, scrollWidth: document.documentElement.scrollWidth, hscroll: document.documentElement.scrollWidth > innerWidth + 1,
           targets, focus, clipped, anims, customForced: q('(forced-colors: active)') ? targets.filter(t => !t.boundary).map(t => t.id) : [],
           media: { reducedMotion: q('(prefers-reduced-motion: reduce)'), forcedColors: q('(forced-colors: active)'), dark: q('(prefers-color-scheme: dark)'), contrastMore: q('(prefers-contrast: more)'), reducedTransparency: q('(prefers-reduced-transparency: reduce)') },
           zoomLocked: !!document.querySelector('meta[name=viewport]') && /user-scalable\s*=\s*(no|0)|maximum-scale\s*=\s*1(\.0)?\b/i.test(document.querySelector('meta[name=viewport]').content) };
})()
"""

SPACING_JS = """
(() => { const s = document.createElement('style'); s.id = '__ac_spacing';
  s.textContent = '*{line-height:1.5 !important;letter-spacing:0.12em !important;word-spacing:0.16em !important} p{margin-bottom:2em !important}'; document.head.appendChild(s); })()
"""


def _rgb(text):
    import re
    nums = [float(v) for v in re.findall(r"[\d.]+", text)[:4]]
    return tuple(nums[:3]) if len(nums) >= 3 else (255, 255, 255)


def _indicator_ratio(item):
    import re
    if item["outline"].split()[:1] == ["auto"]:
        return None  # the browser draws its own two-tone ring, built to show on any surround
    if "none" not in item["outline"].split()[0:1] and re.search(r"[1-9]", item["outline"].split()[1] if len(item["outline"].split()) > 1 else "0"):
        m = re.search(r"rgba?\([^)]*\)", item["outline"])
        if m:
            return wcag_ratio(_rgb(m.group(0)), _rgb(item["bg"]))
    m = re.search(r"rgba?\([^)]*\)", item["shadow"])
    if m and item["shadow"] != "none":
        return wcag_ratio(_rgb(m.group(0)), _rgb(item["bg"]))
    return None


def run_page(path, viewports, modes, minimum, settle_ms, screenshots, force):
    exe = find_browser()
    if not exe:
        return {"tool": "rendered_state_check", "mode": "page", "status": "NOT RUN", "findings": [finding("WARN", "browser-not-found",
                "no Chrome, Edge or Chromium found; set BROWSER to a headless-capable browser. The rendered checks did not run")]}
    url = Path(path).resolve().as_uri()
    findings, runs = [], []
    version = None
    for vp in viewports:
        w, h = vp
        for mode in modes:
            browser = Browser(exe, w, h)
            try:
                version = browser.version
                browser.call("Page.enable")
                browser.call("Emulation.setFocusEmulationEnabled", enabled=True)
                browser.call("Emulation.setDeviceMetricsOverride", width=int(w), height=int(h), deviceScaleFactor=1, mobile=False)
                media = dict(BASE_MEDIA)
                media.update(MODES[mode])
                browser.call("Emulation.setEmulatedMedia", features=[{"name": n, "value": v} for n, v in media.items()])
                browser.call("Page.navigate", url=url)
                for _ in range(100):
                    if browser.evaluate("document.readyState") == "complete":
                        break
                    time.sleep(0.1)
                time.sleep(settle_ms / 1000.0)
                data = browser.evaluate(MEASURE_JS)
                # the picture shows the condition as the page draws it, before the text-spacing override goes in
                shot = browser.call("Page.captureScreenshot", format="png") if screenshots else None
                browser.evaluate(SPACING_JS)
                time.sleep(0.2)
                spaced = browser.evaluate(MEASURE_JS)
                label = f"{int(w)}x{int(h)}/{mode}"
                run = {"condition": label, "viewport": data["viewport"], "targets": len(data["targets"]), "focusable_checked": len(data["focus"]),
                       "horizontal_scroll": data["hscroll"], "animations_running": len(data["anims"]), "animations_infinite": sum(1 for a in data["anims"] if a["infinite"]),
                       "media": data["media"]}
                if screenshots:
                    out = Path(screenshots) / (Path(path).stem + "-" + label.replace("/", "-") + ".png")
                    run["screenshot"] = write_bytes(out, base64.b64decode(shot["data"]), force)
                runs.append(run)
                where = dict(condition=label)
                if mode == "default":
                    rows, tfind = check_targets(data["targets"], minimum)
                    for f in tfind:
                        f["details"].update(where)
                    findings += tfind
                    run["undersized_targets"] = sum(1 for r in rows if r["undersized"])
                    for item in data["focus"]:
                        if item["offscreen"]:
                            continue
                        if not item["changed"]:
                            findings.append(finding("FAIL", "focus-not-visible", f"focusing {item['id']} changes nothing visible (SC 2.4.7); add an outline, ring or underline", **where, element=item["id"]))
                            continue
                        ratio = _indicator_ratio(item)
                        if ratio is not None and ratio < 3.0:
                            findings.append(finding("WARN", "focus-indicator-contrast", f"{item['id']}: focus indicator is {ratio:.2f}:1 against its surround; aim for 3:1", **where, element=item["id"], ratio=round(ratio, 2)))
                        if item["covered"] >= 0.99:
                            findings.append(finding("FAIL", "focus-obscured", f"{item['id']} is entirely covered by other content when focused (SC 2.4.11); check sticky headers and overlays", **where, element=item["id"]))
                        elif item["covered"] > 0.3:
                            findings.append(finding("WARN", "focus-partly-obscured", f"{int(item['covered'] * 100)}% of {item['id']} is covered when focused", **where, element=item["id"]))
                    if data["zoomLocked"]:
                        findings.append(finding("FAIL", "zoom-locked", "the viewport meta stops pinch zoom (SC 1.4.4)", **where))
                    new_clip = [c for c in spaced["clipped"] if c not in data["clipped"]]
                    if new_clip:
                        findings.append(finding("FAIL", "text-spacing-clips", f"{len(new_clip)} element(s) clip or overflow their text when users apply line height 1.5, letter spacing 0.12em and word spacing 0.16em (SC 1.4.12)",
                                                **where, elements=new_clip[:8]))
                    if data["clipped"]:
                        findings.append(finding("WARN", "text-already-clipped", f"{len(data['clipped'])} element(s) already clip text at this size", **where, elements=data["clipped"][:6]))
                if w <= 400 and data["hscroll"]:
                    findings.append(finding("FAIL", "reflow-two-dimensional-scroll", f"the page scrolls sideways at {int(w)} CSS px (SC 1.4.10 asks for none at 320); scroll width {data['scrollWidth']}", **where))
                elif data["hscroll"] and mode == "default":
                    findings.append(finding("WARN", "horizontal-scroll", f"the page scrolls sideways at {int(w)} CSS px", **where))
                if mode == "forced-colors":
                    if not data["media"]["forcedColors"]:
                        findings.append(finding("WARN", "forced-colors-not-applied", "the browser did not apply forced colours; this condition did not run as intended", **where))
                    elif data["customForced"]:
                        findings.append(finding("WARN", "forced-colors-lost-boundary", f"{len(data['customForced'])} control(s) have no border, outline or underline to show under forced colours", **where,
                                                elements=data["customForced"][:8]))
                if mode == "reduced-motion":
                    baseline = next((r for r in runs if r["condition"].endswith("/default") and r["condition"].startswith(f"{int(w)}x{int(h)}")), None)
                    run["animations_listed"] = [f"{a['kind']} {a['name']} on {a['target']}" for a in data["anims"]][:10]
                    if not data["media"]["reducedMotion"]:
                        findings.append(finding("WARN", "reduced-motion-not-applied", "the browser did not apply prefers-reduced-motion; this condition did not run as intended", **where))
                    elif data["anims"]:
                        findings.append(finding("WARN", "motion-under-reduced-motion", f"{len(data['anims'])} animation(s) or transition(s) still run with prefers-reduced-motion: reduce "
                                                f"({sum(1 for a in data['anims'] if a['infinite'])} infinite); reduced does not have to mean none, but check each one is essential and small", **where,
                                                animations=run["animations_listed"]))
                    if baseline is not None:
                        run["animations_without_preference"] = baseline["animations_running"]
            finally:
                browser.close()
    return {"tool": "rendered_state_check", "mode": "page", "file": str(path), "browser": version, "minimum_target_px": minimum, "runs": runs,
            "findings": findings, "status": overall(findings),
            "notes": ["one browser engine at emulated settings; transitions that run only on interaction are not seen at rest",
                      "assistive technology, other engines and real devices are not covered: record them as NOT RUN unless tested"]}


# ---------------------------------------------------------------- self test

FIXTURE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font:16px/1.4 sans-serif;margin:0;background:#fff;color:#111}
.bar{position:sticky;top:0;background:#222;color:#fff;height:40px}
.tiny{display:inline-block;width:12px;height:12px;background:#09f;margin:2px}
.far{display:inline-block;width:12px;height:12px;background:#09f;margin:40px}
.spin{width:20px;height:20px;background:#c00;animation:spin 1s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion: reduce){.spin{animation:none}}
.nofocus:focus{outline:none}
.clip{width:200px;height:22px;overflow:hidden}
.sr-only{position:absolute;width:1px;height:1px;margin:-1px;padding:0;clip:rect(0,0,0,0);overflow:hidden;white-space:nowrap;border:0}
.wide{width:480px;height:10px;background:#ddd}
</style></head><body>
<div class="bar">header</div>
<a href="#a" class="tiny" aria-label="a"></a><a href="#b" class="tiny" aria-label="b"></a>
<a href="#c" class="far" aria-label="c"></a>
<button class="nofocus" style="width:80px;height:32px;outline:none">Plain</button>
<button style="width:100px;height:32px">Native focus</button>
<div class="spin"></div>
<div class="clip">Some text that fits</div>
<span class="sr-only">Screen-reader text, hidden on purpose</span>
<div class="wide"></div>
</body></html>"""


def _self_test():
    rows, f = check_targets([{"id": "a", "x": 0, "y": 0, "w": 12, "h": 12}, {"id": "b", "x": 14, "y": 0, "w": 12, "h": 12}, {"id": "c", "x": 100, "y": 0, "w": 12, "h": 12},
                             {"id": "big", "x": 200, "y": 0, "w": 24, "h": 24}, {"id": "close", "x": 200, "y": 25, "w": 20, "h": 20}])
    failing = sorted(x["details"]["target"] for x in f if x["code"] == "target-too-small-and-crowded")
    assert failing == ["a", "b", "close"], failing
    assert next(r for r in rows if r["id"] == "c")["ok"] and next(r for r in rows if r["id"] == "c")["undersized"]
    exc = check_targets([{"id": "a", "x": 0, "y": 0, "w": 12, "h": 12, "exception": "inline"}, {"id": "b", "x": 14, "y": 0, "w": 12, "h": 12}])[1]
    assert [x["details"]["target"] for x in exc] == ["b"], exc  # the inline exception frees a, not its neighbour
    # brute-force check of the circle rule on a grid of random layouts
    import random
    rng = random.Random(4)
    for _ in range(200):
        ts = [{"id": str(i), "x": rng.uniform(0, 80), "y": rng.uniform(0, 80), "w": rng.choice([10, 14, 24, 30]), "h": rng.choice([10, 14, 24, 30])} for i in range(4)]
        got = {x["details"]["target"] for x in check_targets(ts)[1] if x["code"] == "target-too-small-and-crowded"}
        want = set()
        for a in ts:
            if a["w"] >= 24 and a["h"] >= 24:
                continue
            cx, cy = a["x"] + a["w"] / 2, a["y"] + a["h"] / 2
            bad = False
            for b in ts:
                if b is a:
                    continue
                n = 48
                for i in range(n + 1):
                    for j in range(n + 1):
                        px, py = b["x"] + b["w"] * i / n, b["y"] + b["h"] * j / n
                        if math.hypot(px - cx, py - cy) < 12 - 1e-9:
                            bad = True
                if (b["w"] < 24 or b["h"] < 24) and math.hypot(cx - (b["x"] + b["w"] / 2), cy - (b["y"] + b["h"] / 2)) < 24 - 1e-9:
                    bad = True
            if bad:
                want.add(a["id"])
        assert got == want, (ts, got, want)
    result = {"status": "PASS", "checks": ["24 px circle rule: a, b, close fail, c passes by spacing, an inline target is exempt but still blocks its neighbour", "200 random layouts match a brute-force pixel test"]}
    exe = find_browser()
    if not exe:
        result["page_mode"] = "NOT RUN: no browser found"
        return result
    d = Path(tempfile.mkdtemp(prefix="rsc_"))
    try:
        page = d / "fixture.html"
        page.write_text(FIXTURE, encoding="utf-8")
        report = run_page(page, [(1000.0, 700.0), (320.0, 640.0)], ["default", "reduced-motion", "forced-colors"], 24.0, 300, None, False)
        codes = {f["code"] for f in report["findings"]}
        need = {"target-too-small-and-crowded", "focus-not-visible", "text-spacing-clips", "reflow-two-dimensional-scroll", "motion-under-reduced-motion"}
        if "motion-under-reduced-motion" in codes:
            raise AssertionError("the .spin animation should stop under reduced motion")
        need.discard("motion-under-reduced-motion")
        assert need <= codes, (need - codes, sorted(codes))
        clipped = [e for f in report["findings"] if f["code"] == "text-already-clipped" for e in f["details"]["elements"]]
        assert not any("sr-only" in e for e in clipped), clipped  # visually hidden text is not visible text
        by = {r["condition"]: r for r in report["runs"]}
        assert by["1000x700/default"]["animations_running"] >= 1 and by["1000x700/reduced-motion"]["animations_running"] == 0, by
        assert by["1000x700/forced-colors"]["media"]["forcedColors"] is True, by["1000x700/forced-colors"]["media"]
        result["page_mode"] = f"PASS in {report['browser']}: default 1 animation, reduced motion 0, forced colours applied"
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", choices=["page", "targets"])
    parser.add_argument("input", nargs="?")
    parser.add_argument("--viewports", default="1280x800,320x640")
    parser.add_argument("--modes", default="default,reduced-motion,forced-colors")
    parser.add_argument("--minimum", type=float, default=24.0, help="target size in CSS px (24 for WCAG 2.2 AA, 44 or 48 for platform guidance)")
    parser.add_argument("--settle-ms", type=int, default=600)
    parser.add_argument("--screenshots", help="folder for one PNG per condition")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            emit_json(_self_test())
            return 0
        if not (args.command and args.input):
            parser.error("give a command (page or targets) and an input, or --self-test")
        if args.command == "targets":
            data = load_json(args.input)
            states = data["states"] if isinstance(data, dict) and "states" in data else [{"name": "default", "targets": data["targets"] if isinstance(data, dict) else data}]
            report_states, findings = [], []
            for s in states:
                rows, f = check_targets(s["targets"], args.minimum)
                for x in f:
                    x["details"]["state"] = s.get("name")
                findings += f
                report_states.append({"state": s.get("name"), "targets": rows})
            report = {"tool": "rendered_state_check", "mode": "targets", "minimum_px": args.minimum, "states": report_states, "findings": findings, "status": overall(findings),
                      "notes": ["geometry only: take the rectangles from the rendered state, including mid-animation states where targets move"]}
        else:
            modes = args.modes.split(",")
            for m in modes:
                if m not in MODES:
                    raise ValueError(f"unknown mode {m!r}; use {', '.join(MODES)}")
            if "default" not in modes:
                modes.insert(0, "default")
            report = run_page(args.input, [parse_size(v, "--viewports") for v in args.viewports.split(",")], modes, args.minimum, args.settle_ms, args.screenshots, args.force)
        emit_json(report, args.output, args.force, sources=[args.input])
        if report["status"] == "NOT RUN":
            return 3
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, FileExistsError, FileNotFoundError, KeyError, RuntimeError) as exc:
        sys.stderr.write(f"rendered_state_check: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
