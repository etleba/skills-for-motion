#!/usr/bin/env python3
"""Lint HTML, CSS and SVG for how they respond to the viewer's motion, contrast, transparency and text-size settings.

It reads the files as text and does not run them, so it finds what the code says, not what a browser paints; confirm the findings
that matter with rendered_state_check.py or in the real browser with the setting switched on. It reports, with line numbers:
- motion that no prefers-reduced-motion rule guards or overrides: CSS animation, transition and smooth scrolling, SMIL elements,
  autoplaying video, and animated image types (an img of .gif, .apng or .webp that is not inside a picture with a reduced-motion source);
- motion guarded the safe way (inside prefers-reduced-motion: no-preference) and the blunt universal reset (animation: none !important on *),
  which also removes feedback that carries meaning;
- video that autoplays without controls, and JavaScript that reads the preference once and never listens for a change;
- removed focus outlines with no replacement, hover-only reveals with no focus equivalent, backdrop blur with no reduced-transparency or opaque fallback,
  authored colours with no forced-colors handling in a file that styles state, and zoom-locking viewport meta, fixed pixel root font sizes and text-size-adjust: none.
Rules are pattern checks on parsed CSS blocks; a selector that matches through inheritance or a script that sets styles is not seen.

Usage:
  host_preference_lint.py PATH [PATH ...] [--output r.json [--force]]     files or folders (.html, .htm, .css, .svg, .js)
  host_preference_lint.py --self-test
Exit codes: 0 PASS or WARN, 1 FAIL (unguarded motion, locked zoom), 2 invalid input or refused overwrite.
"""
from __future__ import annotations

import argparse
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_io import emit_json, finding, overall  # noqa: E402

ANIMATED_IMAGE = re.compile(r"\.(gif|apng|webp)(\?|#|$)", re.I)
SMIL = {"animate", "animatetransform", "animatemotion", "animatecolor", "set"}


def line_of(text, offset):
    return text.count("\n", 0, offset) + 1


def strip_comments(css):
    return re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), css, flags=re.S)


def parse_css(css, base_offset=0, media=""):
    """Rules as dicts {selector, declarations, media, offset}; at-rules nest their rules with the media condition carried down."""
    css = strip_comments(css)
    rules, i, n = [], 0, len(css)
    while i < n:
        j = css.find("{", i)
        if j < 0:
            break
        head = css[i:j].strip()
        depth, k = 1, j + 1
        while k < n and depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        body = css[j + 1:k - 1]
        start = base_offset + i + (len(css[i:j]) - len(css[i:j].lstrip()))
        if head.startswith("@"):
            name = head.split(None, 1)[0].lower()
            if name in ("@media", "@supports", "@layer", "@container", "@document"):
                cond = head[len(name):].strip()
                inner = (media + " and " if media else "") + (cond if name == "@media" else "")
                rules += parse_css(body, base_offset + j + 1, inner.strip(" and") if name == "@media" else media)
                if name == "@supports":
                    for r in rules[-50:]:
                        r.setdefault("supports", cond)
            elif name in ("@keyframes", "@-webkit-keyframes"):
                rules.append({"selector": head, "declarations": {}, "media": media, "offset": start, "keyframes": head.split(None, 1)[1] if " " in head else ""})
        else:
            decls = {}
            for d in re.split(r";(?![^(]*\))", body):
                if ":" in d:
                    prop, _, value = d.partition(":")
                    decls[prop.strip().lower()] = value.strip()
            rules.append({"selector": re.sub(r"\s+", " ", head), "declarations": decls, "media": media, "offset": start})
        i = k
    return rules


def has_motion(decls):
    out = []
    for prop in ("animation", "animation-name"):
        v = decls.get(prop, "")
        if v and not re.match(r"^\s*none\b", v, re.I) and v.lower() not in ("initial", "unset", "revert"):
            out.append(prop)
            break
    t = decls.get("transition", decls.get("transition-property", ""))
    if t and not re.match(r"^\s*(none|0s?)\b", t, re.I) and not re.search(r"\b0(\.0+)?m?s\b", t if "transition-duration" not in decls else decls["transition-duration"]):
        out.append("transition")
    if re.match(r"^\s*smooth", decls.get("scroll-behavior", ""), re.I):
        out.append("scroll-behavior")
    return out


def neutralises(decls):
    anim = decls.get("animation", decls.get("animation-name"))
    trans = decls.get("transition", decls.get("transition-property"))
    dur = decls.get("animation-duration", "") + " " + decls.get("transition-duration", "")
    return bool((anim and re.match(r"^\s*none", anim, re.I)) or (trans and re.match(r"^\s*none", trans, re.I))
                or re.search(r"\b0(\.0+)?m?s\b", dur) or re.match(r"^\s*auto", decls.get("scroll-behavior", ""), re.I)
                or decls.get("animation-iteration-count", "").strip() in ("1", "0"))


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.text = text
        self.styles, self.scripts, self.tags = [], [], []
        self._buf, self._in = None, None
        self.picture_depth, self.picture_has_reduce = 0, False
        self.items = []

    def _offset(self):
        line, col = self.getpos()
        return sum(len(l) for l in self.text.splitlines(True)[:line - 1]) + col

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v if v is not None else "") for k, v in attrs}
        offset = self._offset()
        if tag in ("style", "script"):
            self._in, self._buf = tag, []
            self._start = offset + len(self.get_starttag_text())
        if tag == "picture":
            self.picture_depth += 1
            self.picture_has_reduce = False
        if tag == "source" and self.picture_depth and "prefers-reduced-motion" in a.get("media", "").lower():
            self.picture_has_reduce = True
        self.tags.append((tag, a, offset, self.picture_depth > 0 and self.picture_has_reduce))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag == "picture":
            self.picture_depth = max(0, self.picture_depth - 1)
        if tag == self._in:
            (self.styles if tag == "style" else self.scripts).append(("".join(self._buf), self._start))
            self._in, self._buf = None, None

    def handle_data(self, data):
        if self._buf is not None:
            self._buf.append(data)


def lint_text(path, text, suffix, resolve=None):
    findings, stats = [], {"css_rules": 0, "motion_rules": 0, "guarded": 0, "overridden": 0, "unguarded": 0}
    css_blocks, scripts, tags = [], [], []
    if suffix in (".html", ".htm", ".svg", ".xhtml"):
        page = Page(text)
        page.feed(text)
        css_blocks += [(c, o) for c, o in page.styles]
        scripts += page.scripts
        tags = page.tags
        for tag, a, off, picture_reduce in tags:
            if "style" in a:
                css_blocks.append(("x{" + a["style"] + "}", off))
            if tag == "link" and a.get("rel", "").lower() == "stylesheet" and resolve and a.get("href") and not re.match(r"^(https?:)?//", a["href"]):
                linked = resolve(a["href"])
                if linked:
                    css_blocks.append((linked.read_text(encoding="utf-8", errors="replace"), -1))
    elif suffix == ".css":
        css_blocks.append((text, 0))
    elif suffix == ".js":
        scripts.append((text, 0))
    rules = []
    for css, off in css_blocks:
        parsed = parse_css(css, max(off, 0))
        if off == -1:
            for r in parsed:
                r["external"] = True
        rules += parsed
    stats["css_rules"] = len(rules)
    reduce_rules = [r for r in rules if "prefers-reduced-motion" in r["media"].lower() and re.search(r"reduce", r["media"], re.I) and "no-preference" not in r["media"].lower()]
    universal = [r for r in reduce_rules if re.fullmatch(r"\*(,\s*\*(::?(before|after))?)*|\*, \*::before, \*::after|:root \*", r["selector"].replace("\n", " "))]
    for r in universal:
        if neutralises(r["declarations"]) and "!important" in " ".join(r["declarations"].values()):
            findings.append(finding("WARN", "universal-motion-reset", "a universal animation/transition reset removes feedback that carries meaning along with decoration; "
                                    "replace motion per component and keep short fades for state changes", file=str(path), line=line_of(text, r["offset"]) if not r.get("external") else None))
    for r in rules:
        if r.get("keyframes") is not None and "keyframes" in r:
            continue
        motion = has_motion(r["declarations"])
        if not motion:
            continue
        stats["motion_rules"] += 1
        media = r["media"].lower()
        where = dict(file=str(path), line=line_of(text, r["offset"]) if not r.get("external") else None, selector=r["selector"], properties=motion)
        if "prefers-reduced-motion" in media and "no-preference" in media:
            stats["guarded"] += 1
        elif "prefers-reduced-motion" in media and "reduce" in media:
            findings.append(finding("WARN", "motion-inside-reduce-block", "this rule adds motion inside a reduce block; reduce should lower motion, not add it", **where))
        else:
            sel = r["selector"]
            override = next((o for o in reduce_rules if neutralises(o["declarations"]) and (o["selector"] == sel or o in universal)), None)
            if override:
                stats["overridden"] += 1
            else:
                stats["unguarded"] += 1
                findings.append(finding("FAIL", "motion-without-reduced-motion-rule", f"{', '.join(motion)} on '{sel}' has no prefers-reduced-motion handling; put the animation inside "
                                        "@media (prefers-reduced-motion: no-preference) or add a reduce override that keeps the state change", **where))
    for r in rules:
        d = r["declarations"]
        if re.search(r":focus(?!-visible)|:focus-visible", r["selector"]) is None and False:
            pass
        if re.search(r":focus", r["selector"]) and re.match(r"^\s*(none|0)\b", d.get("outline", ""), re.I) and not any(k in d for k in ("box-shadow", "border", "border-color", "background", "background-color", "text-decoration", "outline-color")):
            findings.append(finding("WARN", "focus-outline-removed", f"'{r['selector']}' removes the focus outline with nothing in its place (SC 2.4.7)", file=str(path),
                                    line=line_of(text, r["offset"]) if not r.get("external") else None))
        if re.search(r":hover", r["selector"]) and any(k in d for k in ("display", "visibility", "opacity")) and not re.search(r":focus", r["selector"]):
            twin = r["selector"].replace(":hover", ":focus")
            alt = r["selector"].replace(":hover", ":focus-within")
            if not any(o["selector"] in (twin, alt) or ":focus" in o["selector"] and o["selector"].split(":focus")[0] == r["selector"].split(":hover")[0] for o in rules):
                findings.append(finding("WARN", "hover-only-reveal", f"'{r['selector']}' reveals content on hover with no :focus equivalent; keyboard and touch users cannot reach it (SC 1.4.13)",
                                        file=str(path), line=line_of(text, r["offset"]) if not r.get("external") else None))
        if any(k in d for k in ("backdrop-filter", "-webkit-backdrop-filter")) and not any(("prefers-reduced-transparency" in o["media"].lower() or "forced-colors" in o["media"].lower()
                                                                                             or "supports" in o.get("supports", "")) for o in rules):
            findings.append(finding("WARN", "blur-without-opaque-fallback", f"'{r['selector']}' uses backdrop blur with no prefers-reduced-transparency or forced-colors rule giving an opaque surface",
                                    file=str(path), line=line_of(text, r["offset"]) if not r.get("external") else None))
        if r["selector"].strip() in ("html", ":root") and re.search(r"\d+(\.\d+)?px", d.get("font-size", "")):
            findings.append(finding("WARN", "root-font-size-in-px", "a fixed pixel root font size can ignore the user's default text size; use a percentage or rem-based scale", file=str(path),
                                    line=line_of(text, r["offset"]) if not r.get("external") else None))
        if d.get("text-size-adjust", d.get("-webkit-text-size-adjust", "")).strip().lower() == "none":
            findings.append(finding("WARN", "text-size-adjust-none", "text-size-adjust: none stops mobile browsers scaling text", file=str(path)))
    for tag, a, off, picture_reduce in tags:
        where = dict(file=str(path), line=line_of(text, off))
        if tag == "video" and "autoplay" in a:
            if "controls" not in a:
                findings.append(finding("FAIL", "autoplay-video-without-controls", "autoplaying video with no controls; give pause, stop or hide (SC 2.2.2) and respect the reduced-motion preference", **where))
            else:
                findings.append(finding("WARN", "autoplay-video", "video autoplays; start it paused when the viewer prefers reduced motion", **where))
        if tag == "img" and ANIMATED_IMAGE.search(a.get("src", "")) and not picture_reduce:
            findings.append(finding("WARN", "animated-image-without-reduced-source", f"{a.get('src')} can animate and CSS cannot stop it; serve a still through "
                                    "<picture><source media=\"(prefers-reduced-motion: reduce)\"> or use a paused first state", **where))
        if tag == "meta" and a.get("name", "").lower() == "viewport" and re.search(r"user-scalable\s*=\s*(no|0)|maximum-scale\s*=\s*1(\.0)?\b", a.get("content", ""), re.I):
            findings.append(finding("FAIL", "zoom-locked", "the viewport meta stops pinch zoom (SC 1.4.4)", **where))
        if tag in SMIL and suffix == ".svg" and not re.search(r"prefers-reduced-motion", text):
            findings.append(finding("WARN", "smil-without-reduced-motion", f"<{tag}> animates and SMIL ignores media queries; add a style rule under prefers-reduced-motion that hides the animated "
                                    "group and shows a still, or build the motion in CSS", **where))
            break
    all_js = "\n".join(s for s, _ in scripts)
    if all_js:
        if re.search(r"matchMedia\(\s*['\"]\(prefers-reduced-motion", all_js) and not re.search(r"addEventListener\(\s*['\"]change['\"]|\.onchange|addListener\(", all_js):
            findings.append(finding("WARN", "preference-read-once", "the script reads prefers-reduced-motion once and never listens for a change; a viewer who turns it on mid-task keeps the motion", file=str(path)))
        if re.search(r"requestAnimationFrame|\.animate\(|gsap\.|anime\(", all_js) and not re.search(r"prefers-reduced-motion", all_js + text):
            findings.append(finding("WARN", "scripted-motion-without-preference", "scripted animation with no reference to prefers-reduced-motion in the scripts or markup", file=str(path)))
    if rules and not any("forced-colors" in r["media"].lower() or "forced-color-adjust" in r["declarations"] for r in rules) and any(
            re.search(r":(hover|focus|active|checked|disabled)|\[aria-(selected|current|checked|pressed)", r["selector"]) and
            (set(r["declarations"]) & {"background", "background-color", "box-shadow", "color"}) and not (set(r["declarations"]) & {"border", "border-color", "outline", "outline-color", "text-decoration"})
            for r in rules):
        findings.append(finding("WARN", "state-by-colour-only", "state styles change only colour, background or shadow, and the file has no forced-colors rule; boundaries, focus and selection "
                                "can disappear under forced colours. Add border, outline or text-decoration cues and test the mode", file=str(path)))
    return findings, stats


def lint_paths(paths):
    files = []
    for p in paths:
        p = Path(p)
        if not p.exists():
            raise FileNotFoundError(f"input does not exist: {p}")
        files += [p] if p.is_file() else sorted(q for q in p.rglob("*") if q.suffix.lower() in (".html", ".htm", ".css", ".svg", ".js", ".xhtml"))
    if not files:
        raise ValueError("no .html, .css, .svg or .js files found")
    all_findings, per_file = [], {}
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        found, stats = lint_text(f, text, f.suffix.lower(), lambda href, base=f.parent: (base / href.split("?")[0].split("#")[0]) if (base / href.split("?")[0].split("#")[0]).exists() else None)
        all_findings += found
        per_file[str(f)] = stats
    return {"tool": "host_preference_lint", "files": per_file, "findings": all_findings, "status": overall(all_findings),
            "notes": ["reads text, not rendered pages: confirm with rendered_state_check.py or the real browser with each setting on"]}


BAD = """<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">
<style>
html { font-size: 14px; }
.hero { animation: slide 1s ease-out; transition: transform .3s; }
.card { transition: opacity .2s; }
@media (prefers-reduced-motion: reduce) { .card { transition: none; } }
.fade { animation: fadein .5s; }
@media (prefers-reduced-motion: no-preference) { .safe { animation: pulse 2s infinite; } }
button:focus { outline: none; }
.tip:hover .body { display: block; }
.glass { backdrop-filter: blur(8px); }
a:hover { background: red; color: white; }
@keyframes slide { from { transform: translateX(-100px); } to { transform: none; } }
</style></head><body>
<video autoplay loop src="a.mp4"></video>
<img src="spinner.gif" alt="">
<picture><source media="(prefers-reduced-motion: reduce)" srcset="s.png"><img src="ok.gif" alt="x"></picture>
<script>const m = window.matchMedia('(prefers-reduced-motion: reduce)'); if (m.matches) {} requestAnimationFrame(tick);</script>
</body></html>"""

GOOD = """<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
.card { background: #fff; border: 1px solid #333; }
.card:hover, .card:focus-visible { outline: 2px solid currentColor; }
@media (prefers-reduced-motion: no-preference) { .card { transition: transform .2s; } }
@media (forced-colors: active) { .card { border-color: CanvasText; } }
</style></head><body><video controls src="a.mp4"></video>
<script>const m = matchMedia('(prefers-reduced-motion: reduce)'); m.addEventListener('change', e => stop(e.matches));</script></body></html>"""


def _self_test():
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="hpl_"))
    try:
        (d / "bad.html").write_text(BAD, encoding="utf-8")
        (d / "good.html").write_text(GOOD, encoding="utf-8")
        svg = d / "spin.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><circle r="5"><animateTransform attributeName="transform" type="rotate" dur="1s" repeatCount="indefinite"/></circle></svg>', encoding="utf-8")
        bad = lint_paths([d / "bad.html"])
        codes = {f["code"] for f in bad["findings"]}
        want = {"motion-without-reduced-motion-rule", "zoom-locked", "autoplay-video-without-controls", "animated-image-without-reduced-source", "preference-read-once",
                "focus-outline-removed", "hover-only-reveal", "blur-without-opaque-fallback", "root-font-size-in-px", "state-by-colour-only"}
        assert want <= codes, want - codes
        unguarded = sorted(f["details"]["selector"] for f in bad["findings"] if f["code"] == "motion-without-reduced-motion-rule")
        assert unguarded == [".fade", ".hero"], unguarded
        st = bad["files"][str(d / "bad.html")]
        assert st["guarded"] == 1 and st["overridden"] == 1, st
        good = lint_paths([d / "good.html"])
        assert good["status"] == "PASS", good["findings"]
        assert any(f["code"] == "smil-without-reduced-motion" for f in lint_paths([svg])["findings"])
    finally:
        for p in d.glob("*"):
            p.unlink()
        d.rmdir()
    return {"status": "PASS", "checks": ["unguarded .hero and .fade found, .card overridden, .safe guarded", "zoom lock, autoplay video, bare gif, read-once script",
                                          "focus outline, hover reveal, blur, px root, colour-only state", "clean page passes", "SMIL in SVG"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            emit_json(_self_test())
            return 0
        if not args.paths:
            parser.error("give at least one file or folder, or --self-test")
        report = lint_paths(args.paths)
        emit_json(report, args.output, args.force, sources=args.paths)
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, FileExistsError, FileNotFoundError) as exc:
        sys.stderr.write(f"host_preference_lint: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
