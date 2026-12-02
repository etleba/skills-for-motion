#!/usr/bin/env python3
"""Set up, check and track a coordinate-motion project workspace.

  doctor  --lib LIB [--self-tests] [--output doctor.md]
          The library (all 23 skills present), Python, modules, binaries, a browser, ffmpeg's encoders
          and filters, and for each missing item the routes it turns into NOT RUN. --self-tests also
          runs every coordinate-motion script's self-test.
  init    WORKSPACE --project NAME [--lib LIB]
          Create the phase folders and project.md from the card template in this skill's SKILL.md.
          Warns when the workspace sits inside a git repository (it does not edit .gitignore).
  status  WORKSPACE
          One status line for the top of every message: the phase, what is done and the next stop.
  check   WORKSPACE [--through PHASE]
          The completeness gate, phase by phase: required files exist, are filled in (no {{...}}),
          JSON parses and images open; folders that must hold work are not empty; every user stop up
          to PHASE has a recorded answer (or an agent-chosen row); the core three are recorded under
          Skills loaded; handoff.json deliverables carry hashes that still match; requested accessible
          forms exist. A phase marked "done (existing)" is waived, with its evidence listed. Run it
          with --through the phase just finished before starting the next one.
  hash    WORKSPACE --task ID [--reaccept] | --verify
          Record sha256 for an accepted task's deliverables in 06-specialists/handoff.json (refusing to
          replace a different recorded hash unless --reaccept), or re-hash every deliverable and report
          changes.

Usage: workspace.py {doctor,init,status,check,hash} ...;  workspace.py --self-test
Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _cm_core as core  # noqa: E402

TOOL = "workspace"
HERE = Path(__file__).resolve().parent
SKILLS = ["animating-characters", "animating-data", "animating-frame-by-frame", "animating-icons-and-badges",
          "animating-in-3d", "animating-logos", "animating-procedurally", "animating-text", "compositing-and-encoding",
          "designing-motion-graphics", "developing-looks", "developing-visuals", "directing-cameras", "directing-motion",
          "experimenting-with-motion", "generating-with-ai", "grading-colour-and-light", "making-motion-accessible",
          "making-motion-interactive", "simulating-physics", "structuring-and-editing", "syncing-to-sound",
          "timing-and-easing"]
CORE_THREE = ("directing-motion", "developing-visuals", "developing-looks")
CORE_LOADS = {"directing-motion": ["brief", "arc", "storyboard", "specialists", "review"],
              "developing-visuals": ["storyboard", "lookdev", "specialists", "review"],
              "developing-looks": ["lookdev", "experiment", "rendering", "delivery", "review"]}
PHASES = ["coordinate", "brief", "arc", "storyboard", "lookdev", "experiment", "specialists", "rendering", "delivery",
          "review"]
FOLDERS = ["00-coordinate", "01-brief", "02-arc", "03-storyboard/roughs", "04-lookdev/frames", "05-experiment/motion",
           "06-specialists", "07-rendering/source", "07-rendering/frames", "08-delivery/output", "09-review", "logs"]
REQUIRED = {
    "coordinate": {"files": ["project.md", "00-coordinate/doctor.md", "00-coordinate/route.md"], "dirs": [], "images": []},
    "brief": {"files": ["01-brief/brief.md", "01-brief/ingredients.md", "01-brief/interpretation-check.md"], "dirs": [],
              "images": []},
    "arc": {"files": ["02-arc/directions.md", "02-arc/selected.md"], "dirs": [], "images": []},
    "storyboard": {"files": ["03-storyboard/comparison.md"], "dirs": ["03-storyboard/roughs"],
                   "images": ["03-storyboard/contact-sheet.png"]},
    "lookdev": {"files": ["04-lookdev/review.md"], "dirs": ["04-lookdev/frames"], "images": []},
    "experiment": {"files": ["05-experiment/experiment.md", "05-experiment/lock.md"], "dirs": ["05-experiment/motion"],
                   "images": ["05-experiment/temporal-sheet.png"]},
    "specialists": {"files": ["06-specialists/handoff.json"], "dirs": [], "images": []},
    "rendering": {"files": [], "dirs": ["07-rendering/source"], "images": []},
    "delivery": {"files": ["08-delivery/delivery-note.md"], "dirs": ["08-delivery/output"], "images": []},
    "review": {"files": ["09-review/review.md"], "dirs": [], "images": []},
}
STOP_AFTER = {"coordinate": "start", "brief": "brief", "arc": "arc", "storyboard": "storyboard", "lookdev": "lookdev",
              "experiment": "experiment", "review": "review"}
STOP_SHOW = {"start": "how you read the request and the opening decisions",
             "brief": "interpretation-check.md", "arc": "the three directions",
             "storyboard": "the contact sheet and the plan lock", "lookdev": "the style frames at delivery size",
             "experiment": "the prototype and the timing lock", "review": "the delivered files and the delivery note"}
MODULES = {"numpy": "nearly every frame, sheet and image check", "PIL": "nearly every frame, sheet and image check",
           "scipy": "developing-visuals and compositing-and-encoding image tools",
           "fontTools": "font_probe.py, symbol_axes.py (real font inspection)",
           "jsonschema": "schema validation in scripts that offer it",
           "imageio_ffmpeg": "an ffmpeg fallback when none is on PATH", "bm3d": "the BM3D denoise route",
           "torch": "learned-metric routes (LPIPS, DISTS)", "lpips": "LPIPS comparison"}
BINARIES = {"ffmpeg": "video input, encodes, delivery tests, loudness, and every coordinate-motion media script",
            "ffprobe": "file facts, delivery checks and every coordinate-motion media script",
            "node": "Node-based renderers and checks", "blender": "Blender renders in animating-in-3d"}
ENCODERS = ["libx264", "libx265", "libsvtav1", "libvpx-vp9", "prores_ks", "qtrle", "png", "apng", "gif", "libwebp_anim"]
FILTERS = ["ebur128", "silencedetect", "xfade", "zscale"]


# ---------------------------------------------------------------- markdown helpers
def section(md, heading):
    m = re.search(rf"^## {re.escape(heading)}\s*$", md, re.M)
    if not m:
        return None
    rest = md[m.end():]
    n = re.search(r"^## ", rest, re.M)
    return rest[: n.start()] if n else rest


def table(md, heading):
    body = section(md, heading)
    if body is None:
        return None
    rows = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("|")]
    if len(rows) < 2:
        return []
    cells = lambda ln: [c.strip() for c in ln.strip("|").split("|")]  # noqa: E731
    head = [h.lower() for h in cells(rows[0])]
    out = []
    for ln in rows[1:]:
        c = cells(ln)
        if all(set(x) <= set("-: ") for x in c):
            continue
        out.append(dict(zip(head, c + [""] * (len(head) - len(c)))))
    return out


def card_template():
    text = (HERE.parent / "SKILL.md").read_text(encoding="utf-8")
    m = re.search(r"```markdown\n(# Project: \{\{PROJECT\}\}.*?)```", text, re.S)
    if not m:
        raise RuntimeError("the project card template was not found in SKILL.md")
    return m.group(1)


def phase_state(md):
    rows = table(md, "Phases") or []
    state = {}
    for r in rows:
        name = re.sub(r"^\d+\s*", "", r.get("phase", "")).strip("` ")
        if name in PHASES:
            state[name] = r.get("status", "").lower()
            state[name + ":evidence"] = r.get("evidence", "")
    return state


# ---------------------------------------------------------------- doctor
def doctor(lib=None, self_tests=False):
    findings, rows = [], []
    if lib:
        lp = Path(lib)
        present = [s for s in SKILLS if (lp / s / "SKILL.md").is_file()]
        missing = [s for s in SKILLS if s not in present]
        rows.append(("library", str(lp), f"{len(present)}/23 skills"))
        if missing:
            findings.append(core.finding("FAIL", "library-incomplete", f"missing skills: {', '.join(missing)}"))
    else:
        findings.append(core.finding("WARN", "no-library", "no --lib given: the library was not checked"))
    py_ok = sys.version_info >= (3, 10)
    rows.append(("python", sys.version.split()[0], "ok" if py_ok else "too old"))
    if not py_ok:
        findings.append(core.finding("FAIL", "python", "the skills need Python 3.10 or newer"))
    for m, routes in MODULES.items():
        ok = importlib.util.find_spec(m) is not None
        rows.append((m, "present" if ok else "missing", "" if ok else f"NOT RUN: {routes}"))
        if not ok and m in ("numpy", "PIL"):
            findings.append(core.finding("FAIL", "module-missing", f"{m} is missing: {routes}"))
        elif not ok:
            findings.append(core.finding("WARN", "module-missing", f"{m} is missing: {routes}"))
    for b, routes in BINARIES.items():
        p = core.tool_path(b)
        rows.append((b, p or "missing", "" if p else f"NOT RUN: {routes}"))
        if not p:
            findings.append(core.finding("FAIL" if b in ("ffmpeg", "ffprobe") else "WARN", "binary-missing",
                                         f"{b} is missing: {routes}"))
    mac = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    browser = next((shutil.which(b) for b in ("google-chrome", "chrome", "chromium", "chromium-browser", "msedge",
                                               "microsoft-edge") if shutil.which(b)), None) or \
        (mac if pathlib.Path(mac).exists() else None)
    rows.append(("browser", browser or "missing", "" if browser else
                 "NOT RUN: browser_frame_capture.py (BROWSER_EXE), rendered_state_check.py (BROWSER)"))
    if not browser:
        findings.append(core.finding("WARN", "browser-missing", "no Chromium-family browser: page capture and rendered "
                                     "page checks are NOT RUN"))
    ff = core.tool_path("ffmpeg")
    if ff:
        enc = core.run([ff, "-hide_banner", "-encoders"], check=False).stdout
        fil = core.run([ff, "-hide_banner", "-filters"], check=False).stdout
        for e in ENCODERS:
            ok = re.search(rf"\s{re.escape(e)}\s", enc) is not None
            rows.append((f"encoder {e}", "present" if ok else "missing", ""))
            if not ok:
                findings.append(core.finding("WARN", "encoder-missing", f"ffmpeg has no {e} encoder"))
        for f in FILTERS:
            ok = re.search(rf"\s{re.escape(f)}\s", fil) is not None
            rows.append((f"filter {f}", "present" if ok else "missing", ""))
            if not ok:
                findings.append(core.finding("WARN", "filter-missing", f"ffmpeg has no {f} filter"))
    tests = []
    if self_tests:
        for script in sorted(HERE.glob("*.py")):
            if script.name.startswith("_") or script.name == Path(__file__).name:
                continue
            r = subprocess.run([sys.executable, str(script), "--self-test"], capture_output=True, text=True, timeout=900)
            try:
                st = json.loads(r.stdout).get("self_test", "FAIL")
            except ValueError:
                st = "FAIL"
            tests.append({"script": script.name, "self_test": st})
            if st != "PASS":
                findings.append(core.finding("FAIL" if st == "FAIL" else "WARN", "self-test", f"{script.name}: {st}"))
    if not findings:
        findings.append(core.finding("PASS", "ready", "library, tools and encoders all present"))
    return {"tool": TOOL, "command": "doctor", "rows": [{"item": a, "value": b, "note": c} for a, b, c in rows],
            "self_tests": tests, "findings": findings, "status": core.overall(findings)}


def doctor_md(rep):
    lines = ["# Doctor", "", f"Overall: **{rep['status']}**", "", "| Item | Value | Note |", "|---|---|---|"]
    lines += [f"| {r['item']} | {r['value']} | {r['note']} |" for r in rep["rows"]]
    if rep["self_tests"]:
        lines += ["", "| Script | Self-test |", "|---|---|"] + [f"| {t['script']} | {t['self_test']} |" for t in rep["self_tests"]]
    bad = [f for f in rep["findings"] if f["status"] != "PASS"]
    if bad:
        lines += ["", "## Findings", ""] + [f"- {f['status']} {f['code']}: {f['message']}" for f in bad]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- init / status
def git_root(path):
    for p in [path, *path.parents]:
        if (p / ".git").exists():
            return p
    return None


def init(ws, project, lib=None, force=False):
    ws = Path(ws).resolve()
    findings = []
    if (ws / "SKILL.md").exists() or any((p / "SKILL.md").exists() for p in ws.parents if p != p.parent):
        raise ValueError(f"{ws} is inside a skill folder; put the workspace elsewhere")
    pm = ws / "project.md"
    if pm.exists() and not force:
        raise ValueError(f"{pm} exists: resume from it, or pass --force to replace it")
    for d in FOLDERS:
        (ws / d).mkdir(parents=True, exist_ok=True)
    text = card_template().replace("{{PROJECT}}", project)
    if lib:
        text = text.replace("## Route\n", f"## Route\nLibrary path: `{Path(lib).resolve()}`\n\n", 1)
    core.write_text(pm, text, force=True)
    repo = git_root(ws)
    if repo:
        findings.append(core.finding("WARN", "inside-repository", f"the workspace is inside the git repository {repo}: "
                                     "add it to that repository's .gitignore, or move it", repo=str(repo)))
    findings.append(core.finding("PASS", "created", f"workspace and project.md at {ws}"))
    return {"tool": TOOL, "command": "init", "workspace": str(ws), "findings": findings, "status": core.overall(findings)}


def status(ws):
    ws = Path(ws)
    md = (ws / "project.md").read_text(encoding="utf-8")
    st = phase_state(md)
    done = [p for p in PHASES if st.get(p, "").startswith("done")]
    active = next((p for p in PHASES if st.get(p, "").startswith("active")), None)
    current = active or next((p for p in PHASES if p not in done), "review")
    idx = PHASES.index(current)
    stops = {r.get("stop", "").strip("` "): r.get("answer", "") for r in (table(md, "Stops") or [])}
    pending = next((s for p, s in STOP_AFTER.items() if PHASES.index(p) >= idx and not stops.get(s)), None)
    if not stops.get("start"):
        pending = "start"
    line = (f"Phase {idx}/9 {current} · done: {', '.join(done) or 'none'} · next stop: "
            f"{pending + ' (' + STOP_SHOW[pending] + ')' if pending else 'none left'}")
    return {"tool": TOOL, "command": "status", "line": line, "phase": current, "index": idx, "done": done,
            "next_stop": pending, "status": "PASS"}


# ---------------------------------------------------------------- check
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check(ws, through="review"):
    ws = Path(ws).resolve()
    if through not in PHASES:
        raise ValueError(f"--through must be one of {', '.join(PHASES)}")
    pm = ws / "project.md"
    if not pm.is_file():
        raise ValueError(f"{pm} not found: run init first")
    md = pm.read_text(encoding="utf-8", errors="replace")
    st = phase_state(md)
    t_idx = PHASES.index(through)
    wanted = PHASES[: t_idx + 1]
    if through == "lookdev":
        wanted = [p for p in wanted if p != "experiment"]
    if through == "experiment" and not st.get("lookdev", "").startswith("done"):
        wanted = [p for p in wanted if p != "lookdev"]  # experiment ran first
    findings, phases = [], []
    stops = {r.get("stop", "").strip("` "): r for r in (table(md, "Stops") or [])}
    chosen = {r.get("stop", "").strip("` ") for r in (table(md, "Agent-chosen") or []) if r.get("choice")}
    for p in wanted:
        row = {"phase": p, "problems": []}
        status_cell = st.get(p, "")
        if "existing" in status_cell:
            row["waived"] = st.get(p + ":evidence") or "no evidence named"
            if not st.get(p + ":evidence"):
                row["problems"].append("done (existing) without evidence")
            phases.append(row)
            continue
        req = REQUIRED[p]
        for f in req["files"]:
            fp = ws / f
            if not fp.is_file() or fp.stat().st_size == 0:
                row["problems"].append(f"MISSING {f}")
                continue
            text = fp.read_text(encoding="utf-8", errors="replace")
            if "{{" in text and not (f == "project.md" and p == "coordinate"):
                row["problems"].append(f"PLACEHOLDER {f}")
            if fp.suffix == ".json":
                try:
                    json.loads(text)
                except ValueError as e:
                    row["problems"].append(f"BAD JSON {f}: {e}")
        for f in req["images"]:
            try:
                from PIL import Image
                with Image.open(ws / f) as im:
                    im.verify()
            except ImportError:
                row["problems"].append("NOT RUN image check (Pillow missing)")
            except Exception as e:
                row["problems"].append(f"BAD IMAGE {f}: {type(e).__name__}")
        for d in req["dirs"]:
            dp = ws / d
            if not dp.is_dir() or not any(dp.iterdir()):
                row["problems"].append(f"EMPTY {d}")
        stop = STOP_AFTER.get(p)
        if stop:
            ans = (stops.get(stop) or {}).get("answer", "")
            if not ans:
                row["problems"].append(f"STOP {stop}: no recorded answer (show {STOP_SHOW[stop]} and wait)")
            elif "agent-chosen" in ans.lower() and stop not in chosen:
                row["problems"].append(f"STOP {stop}: marked agent-chosen without an Agent-chosen row")
        if p == "brief" and "{{" in md:
            row["problems"].append("PLACEHOLDER project.md (the card is filled in brief)")
        if p == "brief":
            card = {r.get("field", ""): r for r in (table(md, "Card") or [])}
            blank = {r.get("field", ""): r.get("value", "") for r in (table(card_template(), "Card") or [])}
            for fld, default in blank.items():
                got = card.get(fld, {})
                value = got.get("value", "")
                if not value or "{{" in value or value == default:
                    row["problems"].append(f"CARD {fld} not recorded")
                elif not got.get("status (stated / inferred / missing)", got.get("status", "")):
                    row["problems"].append(f"CARD {fld}: mark it stated, inferred or missing")
        if p == "storyboard":
            for sec in ("Specialists", "Ledger"):
                if not (table(md, sec) or []):
                    row["problems"].append(f"PLAN LOCK: {sec} table empty in project.md")
        if p == "specialists" and (ws / "06-specialists/handoff.json").is_file():
            try:
                h = json.loads((ws / "06-specialists/handoff.json").read_text())
                base = Path(h.get("base_dir", ws))
                if not base.is_absolute():
                    row["problems"].append("handoff.json base_dir is relative: handoff_matrix.py resolves it against "
                                           "the current directory")
                for t in h.get("tasks", []):
                    for d in t.get("deliverables", []):
                        fp = (base / d["path"]) if not Path(d["path"]).is_absolute() else Path(d["path"])
                        if not fp.is_file():
                            row["problems"].append(f"DELIVERABLE missing {t['id']}: {d['path']}")
                        elif not d.get("sha256"):
                            row["problems"].append(f"UNHASHED {t['id']}: {d['path']} (workspace.py hash --task {t['id']})")
                        elif sha256(fp) != d["sha256"]:
                            row["problems"].append(f"CHANGED {t['id']}: {d['path']} differs from its accepted hash")
            except (ValueError, KeyError, TypeError) as e:
                row["problems"].append(f"handoff.json unreadable: {e}")
        if p == "rendering":
            frames = ws / "07-rendering/frames"
            if frames.is_dir() and any(frames.iterdir()) and not (ws / "07-rendering/manifest.json").is_file():
                row["problems"].append("MISSING 07-rendering/manifest.json (raster frames need their manifest)")
        if p == "delivery":
            card = {r.get("field", ""): r for r in (table(md, "Card") or [])}
            acc = card.get("Accessibility", {}).get("value", "").lower()
            if "requested" in acc and "not requested" not in acc:
                ad = ws / "08-delivery/accessible"
                if not ad.is_dir() or not any(ad.iterdir()):
                    row["problems"].append("EMPTY 08-delivery/accessible (accessibility was requested)")
        phases.append(row)
    loaded = section(md, "Skills loaded") or ""
    ran = [r["phase"] for r in phases if "waived" not in r]
    for s, at in CORE_LOADS.items():
        due = [p for p in at if p in ran]
        if due and s not in loaded:
            findings.append(core.finding("FAIL", "core-not-loaded", f"{s} is not recorded under Skills loaded (it loads "
                                         f"at {', '.join(due)})"))
    decisions = table(md, "Route decisions") or []
    if t_idx >= PHASES.index("brief") and not decisions:
        findings.append(core.finding("FAIL", "no-route-decisions", "Route decisions is empty: record every conditional "
                                     "route as loaded or skipped, with a reason"))
    for row in phases:
        for prob in row["problems"]:
            findings.append(core.finding("FAIL", "gate", f"{row['phase']}: {prob}", phase=row["phase"]))
        if "waived" in row:
            findings.append(core.finding("WARN", "existing-result", f"{row['phase']}: waived as an existing result "
                                         f"({row['waived']})", phase=row["phase"]))
    if not any(f["status"] == "FAIL" for f in findings):
        findings.append(core.finding("PASS", "gate", f"every routed artefact through {through} exists, is filled in "
                                     "and its stops are answered"))
    return {"tool": TOOL, "command": "check", "workspace": str(ws), "through": through, "phases": phases,
            "findings": findings, "status": core.overall(findings)}


# ---------------------------------------------------------------- hash
def hash_cmd(ws, task=None, reaccept=False, verify=False):
    ws = Path(ws).resolve()
    hp = ws / "06-specialists/handoff.json"
    h = json.loads(hp.read_text())
    base = Path(h.get("base_dir", ws))
    findings, changed = [], False
    tasks = h.get("tasks", [])
    if task and not any(t.get("id") == task for t in tasks):
        raise ValueError(f"no task {task!r} in handoff.json")
    for t in tasks:
        if not verify and t.get("id") != task:
            continue
        for d in t.get("deliverables", []):
            fp = (base / d["path"]) if not Path(d["path"]).is_absolute() else Path(d["path"])
            if not fp.is_file():
                findings.append(core.finding("FAIL", "missing", f"{t['id']}: {d['path']} not found"))
                continue
            now = sha256(fp)
            old = d.get("sha256")
            if verify:
                if not old:
                    findings.append(core.finding("WARN", "unhashed", f"{t['id']}: {d['path']} has no accepted hash"))
                elif old != now:
                    findings.append(core.finding("FAIL", "changed", f"{t['id']}: {d['path']} changed since acceptance"))
            elif old and old != now and not reaccept:
                findings.append(core.finding("FAIL", "hash-differs", f"{t['id']}: {d['path']} differs from its accepted "
                                             "hash; pass --reaccept after reviewing the change"))
            elif old != now:
                d["sha256"] = now
                changed = True
                findings.append(core.finding("PASS", "recorded", f"{t['id']}: {d['path']} {now[:12]}…"))
    if changed:
        core.write_text(hp, json.dumps(h, indent=2) + "\n", force=True)
    if not findings:
        findings.append(core.finding("PASS", "unchanged", "every hash matches"))
    return {"tool": TOOL, "command": "hash", "findings": findings, "status": core.overall(findings)}


# ---------------------------------------------------------------- self-test
def _fill(ws, through):
    """Write minimal real artefacts for every phase up to `through` (for the self-test)."""
    from PIL import Image
    for p in PHASES[: PHASES.index(through) + 1]:
        for f in REQUIRED[p]["files"]:
            fp = ws / f
            if f == "project.md":
                continue
            fp.parent.mkdir(parents=True, exist_ok=True)
            if fp.suffix == ".json":
                fp.write_text(json.dumps({"base_dir": str(ws), "tasks": [{"id": "lock", "owner": "timing-and-easing",
                              "depends_on": [], "deliverables": [{"path": "05-experiment/lock.md"}]}]}))
            else:
                fp.write_text(f"# {fp.stem}\n\nreal content\n")
        for f in REQUIRED[p]["images"]:
            Image.new("RGB", (64, 36), (90, 90, 90)).save(ws / f)
        for d in REQUIRED[p]["dirs"]:
            (ws / d).mkdir(parents=True, exist_ok=True)
            (ws / d / "item.txt").write_text("x")


def _answer(md, stop, answer):
    return re.sub(rf"^\| {stop} \| \| \|$", f"| {stop} | shown | {answer} |", md, count=1, flags=re.M)


def self_test():
    checks = []
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        lib = t / "lib"
        for s in SKILLS:
            (lib / s).mkdir(parents=True)
            (lib / s / "SKILL.md").write_text("---\nname: x\n---\n")
        d = doctor(lib)
        assert not any(f["code"] == "library-incomplete" for f in d["findings"]), d["findings"]
        (lib / "animating-data" / "SKILL.md").unlink()
        assert any(f["code"] == "library-incomplete" for f in doctor(lib)["findings"])
        assert "| Item | Value | Note |" in doctor_md(d)
        checks.append("doctor: library count, tools, encoders, markdown report")
        ws = t / "ws"
        init(ws, "Test sting", lib)
        md0 = (ws / "project.md").read_text()
        assert "# Project: Test sting" in md0 and f"Library path: `{lib.resolve()}`" in md0 and "## Stops" in md0
        assert all((ws / f).is_dir() for f in FOLDERS)
        try:
            init(ws, "again")
            raise AssertionError("init over an existing project.md must be refused")
        except ValueError:
            pass
        checks.append("init: tree and card from SKILL.md's template; refuses to overwrite")
        s0 = status(ws)
        assert s0["index"] == 0 and s0["next_stop"] == "start", s0
        r = check(ws, "coordinate")
        assert r["status"] == "FAIL" and any("STOP start" in f["message"] for f in r["findings"]), r["findings"]
        _fill(ws, "coordinate")
        (ws / "project.md").write_text(_answer(md0, "start", "subagents yes; 6 s, 25 fps, ProRes 4444; no a11y"))
        assert check(ws, "coordinate")["status"] == "PASS", check(ws, "coordinate")["findings"]
        checks.append("check through coordinate: fails until the start stop is answered")
        _fill(ws, "brief")
        r = check(ws, "brief")
        msgs = " ".join(f["message"] for f in r["findings"])
        assert "STOP brief" in msgs and "PLACEHOLDER project.md" in msgs and "directing-motion" in msgs, msgs
        md = (ws / "project.md").read_text()
        assert "CARD Accessibility not recorded" in msgs and "CARD Sound not recorded" in msgs, msgs
        md = re.sub(r"^\| (Project|Goal|Context / surface|Creative direction|References / existing material|Required output|"
                    r"Constraints) \| [^|]*\| \|$", lambda m: f"| {m.group(1)} | filled | stated |", md, flags=re.M)
        md = md.replace("| Accessibility | requested / not requested (silence = not requested); forms asked for | |",
                        "| Accessibility | not requested | stated |")
        md = md.replace("| Subagents | allowed / not allowed for mechanical jobs (asked at the start) | |",
                        "| Subagents | allowed | stated |")
        md = md.replace("| Sound | none / supplied track / to be made; whether it is the clock | |", "| Sound | none | stated |")
        md = md.replace("| Directions carried | how many go forward to roughs (asked at the start) | |",
                        "| Directions carried | one | stated |")
        md = _answer(md, "brief", "agent-chosen")
        md = md.replace("## Skills loaded\n| Skill | Phase | Decision raised |\n|---|---|---|\n",
                        "## Skills loaded\n| Skill | Phase | Decision raised |\n|---|---|---|\n| directing-motion | brief | thesis |\n")
        md = md.replace("## Route decisions\n| Phase | Route | Loaded / skipped | Reason |\n|---|---|---|---|\n",
                        "## Route decisions\n| Phase | Route | Loaded / skipped | Reason |\n|---|---|---|---|\n"
                        "| brief | animating-logos | loaded | a mark is supplied |\n")
        (ws / "project.md").write_text(md)
        r = check(ws, "brief")
        assert any("without an Agent-chosen row" in f["message"] for f in r["findings"]), r["findings"]
        md = md.replace("## Agent-chosen\n| Stop | Choice | Reason | Alternatives shown at delivery |\n|---|---|---|---|\n",
                        "## Agent-chosen\n| Stop | Choice | Reason | Alternatives shown at delivery |\n|---|---|---|---|\n"
                        "| brief | read as a sting | unattended | 02-arc |\n")
        (ws / "project.md").write_text(md)
        assert check(ws, "brief")["status"] == "PASS", check(ws, "brief")["findings"]
        checks.append("check through brief: card placeholders, core skill, route decisions, agent-chosen stop")
        md = md.replace("| 3 storyboard | todo | |", "| 3 storyboard | done (existing) | client-boards.pdf |")
        md = md.replace("| 2 arc | todo | |", "| 2 arc | done (existing) | approved-direction.pdf |")
        md = md.replace("| 0 coordinate | active | |", "| 0 coordinate | done | 00-coordinate |")
        md = md.replace("| 1 brief | todo | |", "| 1 brief | done | 01-brief |")
        md = md.replace("| 4 lookdev | todo | |", "| 4 lookdev | active | |")
        (ws / "project.md").write_text(md)
        r = check(ws, "storyboard")
        assert r["status"] == "WARN" and sum(f["code"] == "existing-result" for f in r["findings"]) == 2, r["findings"]
        assert status(ws)["phase"] == "lookdev" and status(ws)["next_stop"] == "lookdev"
        checks.append("existing results waived with evidence; status line follows the Phases table")
        _fill(ws, "specialists")
        h = hash_cmd(ws, "lock")
        assert h["status"] == "PASS" and json.loads((ws / "06-specialists/handoff.json").read_text())["tasks"][0]["deliverables"][0]["sha256"]
        (ws / "05-experiment/lock.md").write_text("# lock\n\nchanged after acceptance\n")
        assert hash_cmd(ws, verify=True)["status"] == "FAIL"
        assert hash_cmd(ws, "lock")["status"] == "FAIL" and hash_cmd(ws, "lock", reaccept=True)["status"] == "PASS"
        checks.append("hash: records on acceptance, catches a later change, re-accepts only on request")
        _fill(ws, "review")  # rewrites handoff.json and lock.md, so the lock is accepted again
        assert hash_cmd(ws, "lock", reaccept=True)["status"] == "PASS"
        for sp in ("lookdev", "experiment", "review"):
            md = _answer(md, sp, "approved")
        md = md.replace("| directing-motion | brief | thesis |\n",
                        "| directing-motion | brief | thesis |\n| developing-visuals | storyboard | frame set |\n"
                        "| developing-looks | lookdev | look thesis |\n")
        md = md.replace("## Specialists\n| Skill | Selected | What it adds here | Owns |\n|---|---|---|---|\n",
                        "## Specialists\n| Skill | Selected | What it adds here | Owns |\n|---|---|---|---|\n"
                        "| animating-logos | yes | geometry | mark |\n")
        (ws / "project.md").write_text(md)
        (ws / "07-rendering/frames/f_0001.png").write_text("x")
        r = check(ws)
        assert any("manifest.json" in f["message"] for f in r["findings"]), r["findings"]
        (ws / "07-rendering/manifest.json").write_text("{}")
        r = check(ws)
        assert r["status"] == "WARN", r["findings"]
        (ws / "project.md").write_text(md.replace("| Accessibility | not requested | stated |",
                                                  "| Accessibility | requested: captions | stated |"))
        assert any("accessible" in f["message"] for f in check(ws)["findings"])
        checks.append("full gate: raster manifest, requested accessible forms")
    return {"tool": TOOL, "self_test": "PASS", "checks": checks}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    d = sub.add_parser("doctor")
    d.add_argument("--lib")
    d.add_argument("--self-tests", action="store_true")
    d.add_argument("--output")
    d.add_argument("--force", action="store_true")
    i = sub.add_parser("init")
    i.add_argument("workspace")
    i.add_argument("--project", required=True)
    i.add_argument("--lib")
    i.add_argument("--force", action="store_true")
    s = sub.add_parser("status")
    s.add_argument("workspace")
    c = sub.add_parser("check")
    c.add_argument("workspace")
    c.add_argument("--through", default="review")
    h = sub.add_parser("hash")
    h.add_argument("workspace")
    h.add_argument("--task")
    h.add_argument("--reaccept", action="store_true")
    h.add_argument("--verify", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        core.emit(self_test())
        return 0
    try:
        if a.cmd == "doctor":
            rep = doctor(a.lib, a.self_tests)
            if a.output:
                core.write_text(a.output, doctor_md(rep), force=a.force)
        elif a.cmd == "init":
            rep = init(a.workspace, a.project, a.lib, a.force)
        elif a.cmd == "status":
            rep = status(a.workspace)
            print(rep["line"])
            return 0
        elif a.cmd == "check":
            rep = check(a.workspace, a.through)
        elif a.cmd == "hash":
            if not (a.task or a.verify):
                ap.error("hash needs --task ID or --verify")
            rep = hash_cmd(a.workspace, a.task, a.reaccept, a.verify)
        else:
            ap.print_help()
            return 2
        core.emit(rep)
    except Exception as exc:
        core.emit(core.fail_report(TOOL, exc))
        return 2
    return 1 if rep["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
