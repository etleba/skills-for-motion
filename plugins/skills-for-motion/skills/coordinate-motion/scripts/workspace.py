#!/usr/bin/env python3
"""Set up, check and track a coordinate-motion project workspace.

  doctor  --lib LIB [--self-tests] [--output doctor.md]
          The library (all 23 skills present), Python, modules, binaries, a browser, ffmpeg's encoders
          and filters, and for each missing item the routes it turns into NOT RUN. --self-tests also
          runs every coordinate-motion script's self-test.
  init    WORKSPACE --project NAME [--lib LIB]
          Create the phase folders and project.md from assets/project-card.md. Warns when the workspace
          sits inside a git repository (it does not edit .gitignore).
  status  WORKSPACE
          Two lines: the status line for the top of every message (the phase, what is done, the next stop)
          and "Read now:", the full path of the reference file for that phase.
  brief   WORKSPACE --piece PIECE --task FILE [--force]
          Write receipts/PIECE/brief.md, the exact brief for that piece's builder from the Builds table:
          the skills to load, each reference and script, the receipts to leave and the check to pass.
  run     WORKSPACE --piece PIECE --agent NAME --skill SKILL SCRIPT.py -- ARGS...
          Run a library script and log it in receipts/PIECE/runs.jsonl with its inputs, outputs and exit
          code, which is passed through. Self-tests, --help, runs on the library's own example files,
          crashes and unusable input are logged but do not count as use.
  check   WORKSPACE [--through PHASE] [--piece PIECE]
          The completeness gate, phase by phase: required files exist, are filled in (no {{...}}),
          JSON parses and images open; folders that must hold work are not empty; every user stop up
          to PHASE has a recorded answer (or an agent-chosen row); every builder in the Builds table left
          a true receipt for every skill it owed; the change list has no unexplained gap; handoff.json
          deliverables carry hashes that still match; requested accessible forms exist. A phase marked
          "done (existing)" is waived, with its evidence listed. Run it with --through the phase just
          finished before starting the next one, and with --piece when a builder hands back. A workspace
          from before the receipts existed gets a warning that says what to add.
  hash    WORKSPACE --task ID [--reaccept] | --verify
          Record sha256 for an accepted task's deliverables in 06-specialists/handoff.json (refusing to
          replace a different recorded hash unless --reaccept), or re-hash every deliverable and report
          changes.

Usage: workspace.py {doctor,init,status,brief,run,check,hash} ...;  workspace.py --self-test
Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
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
           "06-specialists", "07-rendering/source", "07-rendering/frames", "08-delivery/output", "09-review/viewers", "receipts",
           "logs"]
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
FORMAT_LINE = "<!-- coordinate-motion card format 2 -->"  # cards without it predate the receipts
OLD_DEFAULTS = {"Subagents": "allowed / not allowed for mechanical jobs (asked at the start)"}
NEW_GAP = 1.5  # seconds without anything new for the viewer before a hold needs a reason
NOT_USE = {"--self-test", "self-test", "--selftest", "--help", "-h"}


# ---------------------------------------------------------------- markdown helpers
def section(md, heading):
    m = re.search(rf"^## {re.escape(heading)}\s*$", md, re.M)
    if not m:
        return None
    rest = md[m.end():]
    n = re.search(r"^## ", rest, re.M)
    return rest[: n.start()] if n else rest


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def table(md, heading):
    body = section(md, heading)
    if body is None:
        return None
    rows = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("|")]
    if len(rows) < 2:
        return []
    head = [h.lower() for h in cells(rows[0])]
    out = []
    for ln in rows[1:]:
        c = cells(ln)
        if all(set(x) <= set("-: ") for x in c):
            continue
        out.append(dict(zip(head, c + [""] * (len(head) - len(c)))))
    return out


def card_template():
    return (HERE.parent / "assets/project-card.md").read_text(encoding="utf-8")


def phase_file(phase):
    return HERE.parent / "references" / f"phase-{PHASES.index(phase)}-{phase}.md"


def phase_state(md):
    rows = table(md, "Phases") or []
    state = {}
    for r in rows:
        name = re.sub(r"^\d+\s*", "", r.get("phase", "")).strip("` ")
        if name in PHASES:
            state[name] = r.get("status", "").lower()
            state[name + ":evidence"] = r.get("evidence", "")
    return state


# ---------------------------------------------------------------- routes, builders and receipts
def uniq(items):
    return list(dict.fromkeys(items))


def routes():
    """Every row of the phase files' route tables: phase, trigger, skill, references and scripts."""
    out = []
    for p in PHASES:
        on = False
        for ln in phase_file(p).read_text(encoding="utf-8").splitlines():
            if not ln.strip().startswith("|"):
                on = False
            elif cells(ln)[:2] == ["When", "Skill"]:
                on = True
            elif on:
                when, skill, raises, runs = (cells(ln) + [""] * 4)[:4]
                skill = skill.strip("`")
                if skill in SKILLS:
                    refs = [r for r in re.findall(r"`([a-z0-9]+(?:-[a-z0-9]+)+)`", raises) if r not in SKILLS]
                    out.append({"phase": p, "when": when, "always": when.startswith("always"), "skill": skill,
                                "refs": uniq(refs), "scripts": uniq(re.findall(r"\b([a-z0-9_]+\.py)\b", runs))})
    return out


def library(md):
    m = re.search(r"Library path:\s*`([^`]+)`", md)
    lib = Path(m.group(1)) if m else HERE.parent.parent
    return lib if all((lib / s / "SKILL.md").is_file() for s in CORE_THREE) else None


def span(text):
    """'all', 'review' or 'lookdev-delivery, review' as a list of phases; unknown names raise."""
    out = []
    for part in re.split(r"[,;]", text.lower().replace("\u2013", "-")):
        ends = [x.strip("` ") for x in part.split("-")]
        if ends == ["all"]:
            return list(PHASES)
        if not all(x in PHASES for x in ends) or len(ends) > 2:
            raise ValueError(f"phases {part.strip()!r}: use all, a phase, or a range such as lookdev-delivery")
        out += PHASES[PHASES.index(ends[0]): PHASES.index(ends[-1]) + 1]
    return [p for p in PHASES if p in out]


def builds(md):
    """The Builds table as rows, and what is wrong with it."""
    rows, bad = [], []
    for r in table(md, "Builds") or []:
        piece, builder = r.get("piece", "").strip("` "), r.get("builder", "").strip("` ")
        if not piece and not builder:
            continue
        skills = uniq(s.split(":")[-1] for s in re.findall(r"[a-z0-9:-]+", r.get("skills", "").lower()) if s.strip("-:"))
        if not re.fullmatch(r"\w[\w.-]*", piece or "") or not builder:
            bad.append(f"BUILDS {piece or '(no piece)'}: give a piece name without spaces and a builder")
            continue
        try:
            phases = span(r.get("phases", ""))
        except ValueError as exc:
            bad.append(f"BUILDS {piece}: {exc}")
            continue
        unknown = [s for s in skills if s not in SKILLS]
        if unknown:
            bad.append(f"BUILDS {piece}: no such skill: {', '.join(unknown)}")
        rows.append({"piece": piece, "builder": builder, "phases": phases, "skills": [s for s in skills if s in SKILLS]})
    for r in [r for r in rows if "specialists" in r["phases"]][:1]:
        r["whole"] = True  # it also accounts for the rest of the skills that every project loads
    return rows, bad


def duties(row, due, lib, ws=None):
    """What this builder owes for these phases: skill -> references it must read, others to account for, scripts."""
    here = [r for r in routes() if r["phase"] in due]
    own = row["skills"] if "specialists" in due else []  # used in full; elsewhere only the routes it takes
    owed = uniq([r["skill"] for r in here if r["always"] or r["skill"] in row["skills"]] + own)
    own = owed if row.get("whole") and "specialists" in due else own
    out = {}
    for s in owed:
        mine = [r for r in here if r["skill"] == s]
        must = uniq(x for r in mine if r["always"] for x in r["refs"])
        maybe = {x: r["when"] for r in mine if not r["always"] for x in r["refs"] if x not in must}
        done = elsewhere(ws, row, s) if ws else ()
        rest = [] if s not in own else [f.stem for f in sorted((lib / s / "references").glob("*.md"))
                                        if f.stem not in must and f.stem not in maybe and f.stem not in done]
        out[s] = {"must": must, "maybe": maybe, "rest": rest, "scripts": uniq(x for r in mine for x in r["scripts"]),
                  "core": uniq(x for r in mine if r["always"] for x in r["scripts"])}
    return out


def elsewhere(ws, row, skill):
    """References of a skill every project loads that another piece's receipt already read or skipped."""
    names = set()
    for fp in (ws / "receipts").glob(f"*/{skill}.json") if skill not in row["skills"] else ():
        if fp.parent.name != row["piece"]:
            with contextlib.suppress(ValueError, KeyError, TypeError, AttributeError):
                rec = json.loads(fp.read_text(encoding="utf-8-sig"))
                names |= {str(n).split("/")[-1].removesuffix(".md") for n in
                          [*(r["ref"] for r in rec["read"]), *(n for s in rec["skip"] if s["reason"] for n in s["names"])]}
    return names


def plain(text):
    """Text for comparing a quotation: no markup, straight quotes, single spaces, lower case."""
    text = re.sub(r"[`*_]", "", text).translate({0x2018: 39, 0x2019: 39, 0x201C: 34, 0x201D: 34, 0x2013: 45, 0x2014: 45})
    return re.sub(r"\s+", " ", text).strip().lower()


def read_runs(ws, piece):
    fp = ws / "receipts" / piece / "runs.jsonl"
    return [json.loads(ln) for ln in fp.read_text(encoding="utf-8").splitlines() if ln.strip()] if fp.is_file() else []


def receipt_problems(ws, row, skill, duty, lib):
    """What is wrong with one receipt: (failures, warnings)."""
    fp = ws / "receipts" / row["piece"] / f"{skill}.json"
    if not fp.is_file():
        return [f"no receipt at receipts/{row['piece']}/{skill}.json: nothing shows {row['builder']} used this skill"], []
    try:
        rec = json.loads(fp.read_text(encoding="utf-8-sig"))
        reads, skips, made = (rec.get(k) or [] for k in ("read", "skip", "made"))
        reads = [(str(r["ref"]).split("/")[-1].removesuffix(".md"), str(r.get("used") or ""), str(r.get("settled") or ""))
                 for r in reads]
        skips = [(str(n).split("/")[-1].removesuffix(".md"), str(s.get("reason") or "")) for s in skips for n in s["names"]]
        made = [str(m) for m in made]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return [f"the receipt can't be read ({type(exc).__name__}: {exc})"], []
    bad, notes = [], []
    if rec.get("agent") != row["builder"]:
        bad.append(f"written by {rec.get('agent') or 'nobody'}, but the builder is {row['builder']}: the agent that builds "
                   "uses the skill itself")
    if rec.get("skill", skill) != skill or rec.get("piece", row["piece"]) != row["piece"]:
        bad.append(f"it is for {rec.get('piece')}/{rec.get('skill')}")
    folder = lib / skill
    refs = {f.stem for f in (folder / "references").glob("*.md")}
    scripts = {f.name for f in (folder / "scripts").glob("*.py")}
    if not reads:
        bad.append("no reference was read")
    for name, used, settled in reads:
        if name not in refs:
            bad.append(f"{name}: no such reference")
        elif len(plain(used)) < 20 or plain(used) not in plain((folder / "references" / f"{name}.md").read_text(encoding="utf-8")):
            bad.append(f"{name}: 'used' must be at least 20 characters copied exactly from the reference")
        elif len(settled.strip()) < 10:
            bad.append(f"{name}: say what it settled in this piece")
    for name, reason in skips:
        if name not in refs | scripts:
            bad.append(f"skipped {name}: no such reference or script")
        elif len(reason.strip()) < 8:
            bad.append(f"skipped {name} without a reason")
        elif name in duty["must"]:
            bad.append(f"skipped {name}, which is routed always: read it")
    if not made:
        bad.append("it names no file where the work can be seen")
    for m in made:
        mp = Path(m) if Path(m).is_absolute() else ws / m
        if not mp.exists() or (mp.is_file() and mp.stat().st_size == 0):
            bad.append(f"made {m}: the file is missing or empty")
    ran = {r["script"] for r in read_runs(ws, row["piece"])
           if r.get("skill") == skill and r.get("agent") == row["builder"] and r.get("counts")}
    seen, left = {r[0] for r in reads}, {s[0] for s in skips}
    for what, names, have in (("not read", duty["must"], seen), ("neither read nor skipped", [*duty["maybe"], *duty["rest"]],
                              seen | left), ("neither run through workspace.py run nor skipped", duty["scripts"], ran | left)):
        gone = [n for n in names if n not in have]
        if gone:
            bad.append(f"{what}: {', '.join(gone)}")
    if not ran and duty["core"]:
        bad.append("no script was run on real inputs: run at least one of " + ", ".join(duty["core"]))
    elif not ran and duty["scripts"]:
        notes.append("no script of this skill was run on real inputs: read the reasons before accepting")
    if len(left & refs) > len(refs) / 2:
        notes.append(f"{len(left & refs)} of {len(refs)} references were skipped: read the reasons before accepting")
    return bad, notes


def check_receipts(ws, md, due_phases, only=None):
    findings, lib = [], library(md)
    rows, bad = builds(md)
    if only:
        rows = [r for r in rows if r["piece"] == only]
        if not rows:
            raise ValueError(f"no piece {only!r} in the Builds table of project.md")
    findings += [core.finding("FAIL", "builds", b) for b in bad]
    if not lib:
        findings.append(core.finding("FAIL", "library-not-found", "receipts can't be checked: project.md's Library path does "
                                     "not hold the motion skills"))
        return findings
    for row in rows:
        due = [p for p in row["phases"] if p in due_phases]
        for skill, duty in duties(row, due, lib, ws).items():
            fails, notes = receipt_problems(ws, row, skill, duty, lib)
            findings += [core.finding("FAIL", "receipt", f"{row['piece']} / {skill}: {b}", piece=row["piece"], skill=skill)
                         for b in fails]
            findings += [core.finding("WARN", "receipt-thin", f"{row['piece']} / {skill}: {n}", piece=row["piece"], skill=skill)
                         for n in notes]
    return findings


def brief(ws, piece, task, force=False):
    ws = Path(ws).resolve()
    md = (ws / "project.md").read_text(encoding="utf-8-sig")
    rows, bad = builds(md)
    row = next((r for r in rows if r["piece"] == piece), None)
    if not row or bad:
        raise ValueError("; ".join(bad) or f"no piece {piece!r} in the Builds table of project.md: name its builder first")
    lib = library(md)
    if not lib:
        raise ValueError("project.md's Library path does not hold the motion skills")
    words = Path(task).read_text(encoding="utf-8-sig").strip()
    if len(words) < 40:
        raise ValueError(f"{task} doesn't say what to build")
    state = phase_state(md)
    due = [p for p in row["phases"] if "existing" not in state.get(p, "")]
    parts = []
    for i, (s, d) in enumerate(duties(row, due, lib, ws).items(), 1):
        base = (lib / s).as_posix()
        lines = [f"### {i}. `{s}`", "", f"Load it: `{base}/SKILL.md`", ""]
        if d["must"]:
            lines += ["Read in full:", ""] + [f"- `{base}/references/{r}.md`" for r in d["must"]] + [""]
        if d["maybe"]:
            lines += [f"In `{base}/references/`, read in full when it applies, otherwise skip with a reason:", ""]
            lines += [f"- `{r}.md`: {w}" for r, w in d["maybe"].items()] + [""]
        if d["rest"]:
            lines += ["Its other references. Read in full those its own routing table asks for in this piece, and skip the rest "
                      "with a reason: " + ", ".join(f"`{r}.md`" for r in d["rest"]) + ".", ""]
        if d["scripts"]:
            lines += ["Run on this piece's inputs, or skip with a reason: " + ", ".join(f"`{x}`" for x in d["scripts"])
                      + ". Its SKILL.md lists more.", ""]
        parts.append("\n".join(lines))
    text = (HERE.parent / "assets/builder-brief.md").read_text(encoding="utf-8")
    for k, v in {"PIECE": piece, "AGENT": row["builder"], "WS": ws.as_posix(), "CM": HERE.parent.as_posix(),
                 "PY": Path(sys.executable).as_posix(), "PHASES": ", ".join(f"`{p}`" for p in due),
                 "PHASE_FILES": ", ".join(f"`{phase_file(p).as_posix()}`" for p in due),
                 "SKILLS": "\n".join(parts).strip(), "TASK": words}.items():
        text = text.replace("{{" + k + "}}", v)
    out = ws / "receipts" / piece / "brief.md"
    core.write_text(out, text, force=force)
    return {"tool": TOOL, "command": "brief", "brief": out.as_posix(), "send": f"You are `{row['builder']}`. Read "
            f"`{out.as_posix()}` in full and follow it.", "status": "PASS"}


def run_script(ws, piece, agent, skill, script, args):
    """Run a library script, pass its output and exit code through, and log the run."""
    ws = Path(ws).resolve()
    md = (ws / "project.md").read_text(encoding="utf-8-sig")
    row = next((r for r in builds(md)[0] if r["piece"] == piece), None)
    if not row:
        raise ValueError(f"no piece {piece!r} in the Builds table of project.md")
    if skill != "coordinate-motion" and skill not in SKILLS:
        raise ValueError(f"no skill {skill!r}: use coordinate-motion or one of {', '.join(SKILLS)}")
    if re.search(r"[/\\:]", script):
        raise ValueError(f"give the script's name only, not a path: {script!r}. It is run from {skill}'s own scripts folder")
    lib = library(md)
    folder = HERE if skill == "coordinate-motion" else (lib or Path("missing")) / skill / "scripts"
    if not (folder / script).is_file() or script.startswith("_"):
        have = ", ".join(sorted(f.name for f in folder.glob("*.py") if not f.name.startswith("_"))) or "no scripts found"
        raise ValueError(f"{skill} has no script {script!r}: {have}")
    paths = {a: Path(a.split("=", 1)[-1]) for a in args if len(a) < 1000}

    def stamp(p):
        try:
            s = p.stat()
            return s.st_mtime_ns, s.st_size
        except (OSError, ValueError):
            return None
    before = {a: stamp(p) for a, p in paths.items()}
    t0 = time.time()
    r = subprocess.run([sys.executable, str(folder / script), *args], capture_output=True)
    for pipe, data in ((sys.stdout, r.stdout), (sys.stderr, r.stderr)):
        pipe.flush()
        getattr(pipe, "buffer", pipe).write(data if hasattr(pipe, "buffer") else data.decode("utf-8", "replace"))
        pipe.flush()
    after = {a: stamp(p) for a, p in paths.items()}
    outputs = [p.as_posix() for a, p in paths.items() if after[a] and after[a] != before[a]]
    inputs = [p.as_posix() for a, p in paths.items() if before[a] and before[a] == after[a]]
    why = None
    if NOT_USE & set(args):
        why = "a self-test or --help"
    elif r.returncode not in (0, 1):
        why = f"exit {r.returncode}"
    elif r.returncode == 1 and b"Traceback (most recent call last)" in r.stderr:
        why = "it crashed"
    elif re.search(rb'"(?:status|self_test)": *"NOT RUN"', r.stdout[-4000:]):
        why = "it reported NOT RUN"
    elif inputs and all(lib and lib.resolve() in Path(i).resolve().parents for i in inputs):
        why = "its only input is one of the library's example files"
    entry = {"skill": skill, "script": script, "agent": agent, "counts": why is None, "why_not": why, "exit": r.returncode,
             "args": args, "inputs": inputs, "outputs": outputs, "seconds": round(time.time() - t0, 1),
             "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    log = ws / "receipts" / piece / "runs.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    if agent != row["builder"]:
        why = why or f"{agent} is not the builder of {piece} ({row['builder']})"
    print(f"[workspace] logged {skill}/{script}: " + (f"does not count as use ({why})" if why else "counts"), file=sys.stderr)
    return r.returncode


# ---------------------------------------------------------------- the change list
def change_problems(text, name):
    rows, out, last = table(text, "Changes") or [], [], None
    for r in rows:
        try:
            at = float(r.get("at (s)", ""))
        except ValueError:
            out.append(f"{name}: '{r.get('at (s)', '')}' is not a time in seconds")
            continue
        if last is None and at > 0.1:
            out.append(f"{name}: the first change is at {at:g} s, so nothing is happening on the first frame")
        if last and at < last[0]:
            out.append(f"{name}: {at:g} s comes after {last[0]:g} s")
        if last and at - last[0] > NEW_GAP + 0.05 and not last[1]:
            out.append(f"{name}: nothing new for the viewer from {last[0]:g} to {at:g} s and no hold reason")
        last = (at, r.get("hold reason", ""))
    if rows and rows[-1].get("new for the viewer", "").strip().lower() != "end":
        out.append(f"{name}: the last row must be the time the piece ends, with 'end' under New for the viewer")
    return out if rows else [f"{name}: no rows under ## Changes"]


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
        text = text.replace("## Route\n", f"## Route\nLibrary path: `{Path(lib).resolve()}`\nPython: `{sys.executable}`\n\n", 1)
    core.write_text(pm, text, force=True)
    repo = git_root(ws)
    if repo:
        findings.append(core.finding("WARN", "inside-repository", f"the workspace is inside the git repository {repo}: "
                                     "add it to that repository's .gitignore, or move it", repo=str(repo)))
    findings.append(core.finding("PASS", "created", f"workspace and project.md at {ws}"))
    return {"tool": TOOL, "command": "init", "workspace": str(ws), "findings": findings, "status": core.overall(findings)}


def status(ws):
    ws = Path(ws)
    md = (ws / "project.md").read_text(encoding="utf-8-sig")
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
    return {"tool": TOOL, "command": "status", "line": line, "read": phase_file(current).as_posix(), "phase": current, "index": idx, "done": done,
            "next_stop": pending, "status": "PASS"}


# ---------------------------------------------------------------- check
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check(ws, through="review", piece=None):
    ws = Path(ws).resolve()
    if through not in PHASES:
        raise ValueError(f"--through must be one of {', '.join(PHASES)}")
    pm = ws / "project.md"
    if not pm.is_file():
        raise ValueError(f"{pm} not found: run init first")
    md = pm.read_text(encoding="utf-8-sig", errors="replace")
    st = phase_state(md)
    if piece:  # a builder's handback: its own receipts, over every phase it covers
        due = [p for p in PHASES if "existing" not in st.get(p, "")]
        findings = check_receipts(ws, md, due, piece) or [
            core.finding("PASS", "receipts", f"{piece}: every skill it owed has a true receipt; now look at the work")]
        findings.sort(key=lambda f: f["status"] != "FAIL")
        return {"tool": TOOL, "command": "check", "workspace": str(ws), "piece": piece, "findings": findings,
                "status": core.overall(findings)}
    current = FORMAT_LINE in md
    card = {r.get("field", ""): r for r in (table(md, "Card") or [])}
    showcase = current and not card.get("Level", {}).get("value", "").lower().startswith("plain")
    decisions = table(md, "Route decisions") or []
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
            text = fp.read_text(encoding="utf-8-sig", errors="replace")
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
                row["not_run"] = "the images were not opened, because Pillow is missing"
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
            blank = {r.get("field", ""): r.get("value", "") for r in (table(card_template(), "Card") or [])}
            for fld, default in blank.items():
                if not current and fld not in card:
                    continue  # a row this version added
                got = card.get(fld, {})
                value = got.get("value", "")
                if not value or "{{" in value or value in (default, OLD_DEFAULTS.get(fld)):
                    row["problems"].append(f"CARD {fld} not recorded")
                elif not got.get("status (stated / inferred / missing)", got.get("status", "")):
                    row["problems"].append(f"CARD {fld}: mark it stated, inferred or missing")
        if p == "storyboard":
            for sec in ("Specialists", "Ledger"):
                if not (table(md, sec) or []):
                    row["problems"].append(f"PLAN LOCK: {sec} table empty in project.md")
        if p == "experiment" and showcase:
            lists = sorted((ws / "05-experiment").rglob("changes*.md"))
            for f in lists:
                name = f.relative_to(ws).as_posix()
                row["problems"] += [f"CHANGES {x}" for x in change_problems(f.read_text(encoding="utf-8-sig"), name)]
            if not lists:
                findings.append(core.finding("WARN", "no-change-list", "05-experiment/changes.md is missing: anything with a "
                                             "timeline needs it; interactive and ambient work does not"))
        if p == "review" and showcase:
            notes = [f for f in (ws / "09-review/viewers").rglob("*") if f.is_file() and f.stat().st_size]
            if len(notes) < 2 and not any("viewer" in " ".join(r.values()).lower() for r in (table(md, "Not run") or [])):
                row["problems"].append(f"VIEWERS {len(notes)} of 2 first-time viewers' notes in 09-review/viewers (or a "
                                       "'first-time viewers' row under Not run)")
        if current and p != "coordinate" and any(r["phase"] == p and not r["always"] for r in routes()) \
                and not any(p in r.get("phase", "").lower() for r in decisions):
            row["problems"].append(f"ROUTES no conditional route is recorded for {p} under Route decisions")
        if p == "specialists" and (ws / "06-specialists/handoff.json").is_file():
            try:
                h = json.loads((ws / "06-specialists/handoff.json").read_text(encoding="utf-8-sig"))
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
            acc = card.get("Accessibility", {}).get("value", "").lower()
            if "requested" in acc and "not requested" not in acc:
                ad = ws / "08-delivery/accessible"
                if not ad.is_dir() or not any(ad.iterdir()):
                    row["problems"].append("EMPTY 08-delivery/accessible (accessibility was requested)")
        phases.append(row)
    ran = [r["phase"] for r in phases if "waived" not in r]
    if current:
        findings += check_receipts(ws, md, ran)
        rows = builds(md)[0]
        for d in decisions:
            for s in (x for x in SKILLS if x in d.get("route", "") and d.get("loaded / skipped", "").lower().startswith("loaded")):
                for p in (p for p in ran if p in d.get("phase", "").lower()):
                    if not any(p in r["phases"] and s in r["skills"] for r in rows) and not any(
                            r["phase"] == p and r["skill"] == s and r["always"] for r in routes()):
                        findings.append(core.finding("FAIL", "loaded-by-nobody", f"Route decisions say {s} was loaded for {p}, but "
                                                     "no Builds row covering that phase has it, so nobody owes its receipt"))
        if t_idx >= PHASES.index("storyboard"):
            open_phases = [p for p in PHASES if "existing" not in st.get(p, "")]
            missing = [p for p in open_phases if not any(p in r["phases"] for r in rows)]
            if missing:
                findings.append(core.finding("FAIL", "no-builder", "the Builds table names nobody for: " + ", ".join(missing)))
            always = {r["skill"] for r in routes() if r["always"]}
            for r in table(md, "Specialists") or []:
                s = r.get("skill", "").strip("` ")
                if r.get("selected", "").lower().startswith(("yes", "selected")) and s not in always \
                        and not any(s in x["skills"] for x in rows):
                    findings.append(core.finding("FAIL", "selected-not-built", f"{s} is selected, but no builder in the Builds "
                                                 "table has it"))
    else:
        loaded = section(md, "Skills loaded") or ""
        for s, at in CORE_LOADS.items():
            due = [p for p in at if p in ran]
            if due and s not in loaded:
                findings.append(core.finding("FAIL", "core-not-loaded", f"{s} is not recorded under Skills loaded (it loads "
                                             f"at {', '.join(due)})"))
        findings.append(core.finding("WARN", "earlier-format", "this workspace was made before receipts existed, so nothing here "
                                     "shows the skills were used. To bring it up to date, in project.md add the line "
                                     f"{FORMAT_LINE} under the title, a Level row in the card and a Builds table (see "
                                     "assets/project-card.md), then have each builder write its receipts "
                                     "(references/builders.md)"))
    if t_idx >= PHASES.index("brief") and not decisions:
        findings.append(core.finding("FAIL", "no-route-decisions", "Route decisions is empty: record every conditional "
                                     "route as loaded or skipped, with a reason"))
    for row in phases:
        for prob in row["problems"]:
            findings.append(core.finding("FAIL", "gate", f"{row['phase']}: {prob}", phase=row["phase"]))
        if "not_run" in row:
            findings.append(core.finding("WARN", "image-check", f"{row['phase']}: NOT RUN: {row['not_run']}", phase=row["phase"]))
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
    h = json.loads(hp.read_text(encoding="utf-8-sig"))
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


def _add(md, heading, row):
    """Append a row to the table under a heading."""
    body = section(md, heading)
    assert body is not None, heading
    return md.replace(body, body.rstrip("\n") + "\n" + row + "\n\n", 1)


def _library(lib):
    """A stand-in library that holds every reference and script the route tables name."""
    for s in SKILLS:
        for d in ("references", "scripts"):
            (lib / s / d).mkdir(parents=True)
        (lib / s / "SKILL.md").write_text("---\nname: x\n---\n")
        (lib / s / "references/never-routed.md").write_text("A rule that the skill's own table routes to.\n")
    for r in routes():
        for x in r["refs"]:
            (lib / r["skill"] / "references" / f"{x}.md").write_text(f"# {x}\n\nHold `{x}` until the viewer\nhas read it.\n")
        for x in r["scripts"]:
            (lib / r["skill"] / "scripts" / x).write_text(
                "import sys, pathlib\nif sys.argv[1:2] == ['crash']: raise RuntimeError\n"
                "if len(sys.argv) > 2: pathlib.Path(sys.argv[2]).write_text('out')\n")


def _run(*a):
    with contextlib.redirect_stderr(io.StringIO()):
        return run_script(*a)


def _receipts(ws, piece, due):
    """True receipts for everything a piece owes over these phases."""
    md = (ws / "project.md").read_text(encoding="utf-8")
    lib, row = library(md), next(r for r in builds(md)[0] if r["piece"] == piece)
    for s, d in duties(row, due, lib).items():
        made = ws / "logs" / f"{piece}-{s}.txt"
        made.write_text("work")
        for x in d["scripts"][:1]:
            assert _run(ws, piece, row["builder"], s, x, [str(ws / "project.md"), str(made)]) == 0
        quote = {"never-routed": "a rule that the skill's own table"}
        core.write_text(ws / "receipts" / piece / f"{s}.json", json.dumps({
            "skill": s, "piece": piece, "agent": row["builder"],
            "read": [{"ref": r, "used": quote.get(r, f"Hold {r} until the viewer has read it"), "settled": "the hold before the name"}
                     for r in [*d["must"], *d["maybe"], *d["rest"]]],
            "skip": [{"names": d["scripts"][1:], "reason": "one script settles it here"}] if d["scripts"][1:] else [],
            "made": [made.relative_to(ws).as_posix()]}), force=True)


def _test_documents(checks):
    """Every phase file, reference, asset, link, reference name and script name in this skill resolves."""
    root = HERE.parent
    main = (root / "SKILL.md").read_text(encoding="utf-8")
    docs = {root / "SKILL.md": main, **{f: f.read_text(encoding="utf-8") for f in sorted((root / "references").glob("*.md"))}}
    for p in PHASES:
        assert phase_file(p).is_file() and f"references/{phase_file(p).name}" in main, p
        assert any(r["phase"] == p for r in routes()), f"{p} has no route table"
    for f in [*(root / "references").glob("*"), *(root / "assets").glob("*")]:
        assert f"{f.parent.name}/{f.name}" in main, f"{f.name} is not named in SKILL.md"
    for f, text in docs.items():
        for link in re.findall(r"\]\(([^)#:]+\.md)\)", text):
            assert (f.parent / link).is_file(), f"{f.name} links to {link}"
    shown = change_problems(docs[phase_file("experiment")], "the change list shown in phase 5")
    assert not shown, shown
    spec = json.loads((root / "assets/delivery-spec.example.json").read_text(encoding="utf-8"))
    assert all(d["path"].startswith("08-delivery/output/") for d in spec["deliverables"]), "example spec paths"
    checks.append("examples: the change list and delivery spec shown to builders pass the checks they teach")
    lib = root.parent
    if not all((lib / s / "SKILL.md").is_file() for s in SKILLS):
        checks.append("names against the library NOT RUN (the motion skills are not beside this one)")
        return
    for r in routes():
        for kind, names in (("references", [x + ".md" for x in r["refs"]]), ("scripts", r["scripts"])):
            for x in names:
                assert (lib / r["skill"] / kind / x).is_file(), f"{r['phase']}: {r['skill']} has no {kind}/{x}"
    known = {f.name for f in lib.glob("*/scripts/*.py")}
    for f, text in docs.items():
        for x in re.findall(r"\b([a-z0-9_]+\.py)\b", text):
            assert x in known or x == "script.py", f"{f.name} names {x}"
    checks.append("documents: every phase file, link, reference and script named in this skill exists")


def _test_receipts(ws, checks):
    """A skipped skill, and each way a receipt can be untrue, is caught."""
    md0 = (ws / "project.md").read_text(encoding="utf-8")
    lib = library(md0)
    fp = ws / "receipts/film/developing-looks.json"
    good = json.loads(fp.read_text(encoding="utf-8"))
    log = ws / "receipts/film/runs.jsonl"
    runs = log.read_text(encoding="utf-8")
    assert check(ws, piece="film")["status"] == "PASS", check(ws, piece="film")["findings"]

    def caught(words, **change):
        fp.write_text(json.dumps({**good, **change}), encoding="utf-8")
        found = " ".join(f["message"] for f in check(ws, piece="film")["findings"] if f["status"] == "FAIL")
        assert words in found, (words, found)
        fp.write_text(json.dumps(good), encoding="utf-8")

    one = good["read"][0]
    fp.unlink()
    assert "no receipt at" in check(ws, piece="film")["findings"][0]["message"]
    assert check(ws, "delivery")["status"] == "FAIL"
    caught("no reference was read", read=[], skip=[], made=[])
    caught("names no file", made=[])
    caught("the file is missing or empty", made=["07-rendering/source/never-made.js"])
    caught("no such reference", read=[*good["read"], {**one, "ref": "a-reference-nobody-wrote"}])
    caught("copied exactly from the reference", read=[{**one, "used": "a sentence the reference does not contain"}, *good["read"][1:]])
    caught("say what it settled", read=[{**one, "settled": ""}, *good["read"][1:]])
    caught(f"not read: {one['ref']}", read=good["read"][1:])
    caught("neither read nor skipped: never-routed", read=[r for r in good["read"] if r["ref"] != "never-routed"])
    lead, unread = ws / "receipts/direction/developing-looks.json", [r for r in good["read"] if r["ref"] != "never-routed"]
    before = lead.read_text(encoding="utf-8")
    lead.write_text(json.dumps({**json.loads(before), "skip": [{"names": ["never-routed"], "reason": "settled at the plan lock"}]}))
    fp.write_text(json.dumps({**good, "read": unread}), encoding="utf-8")
    assert check(ws, piece="film")["status"] == "PASS", "a reference the lead accounted for is asked of the builder again"
    lead.write_text(before, encoding="utf-8")
    caught("routed always: read it", read=good["read"][1:], skip=[*good["skip"], {"names": [one["ref"]], "reason": "not needed here"}])
    caught("without a reason", skip=[{"names": good["skip"][0]["names"], "reason": ""}])
    caught("no such reference or script", skip=[*good["skip"], {"names": ["magic.py"], "reason": "not needed here"}])
    caught("written by lead, but the builder is builder-1", agent="lead")
    fp.write_text(json.dumps(good), encoding="utf-8")
    checks.append("receipts: catches a skipped skill, an empty receipt, a missing file, unknown names, an invented quotation, "
                  "an unread reference (routed here or not), a skip without a reason and a receipt from another agent")
    script = duties({"skills": [], "piece": "film"}, ["lookdev"], lib)["developing-looks"]["scripts"][0]
    example = lib / "developing-looks/references/never-routed.md"
    log.write_text("", encoding="utf-8")
    for args, code in ((["--self-test"], 0), (["crash"], 1), ([str(example)], 0)):
        assert _run(ws, "film", "builder-1", "developing-looks", script, args) == code
    assert _run(ws, "film", "helper", "developing-looks", script, [str(ws / "project.md")]) == 0
    caught(f"neither run through workspace.py run nor skipped: {script}")
    caught("run at least one of", skip=[*good["skip"], {"names": [script], "reason": "not needed here"}])
    entries = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert [x["counts"] for x in entries] == [False, False, False, True], entries
    log.write_text(runs, encoding="utf-8")
    checks.append("run: logs and passes the exit code through; self-tests, crashes, example files and other agents don't count")
    for change, words in ((("review | animating-logos |\n| film | builder-1 | lookdev-delivery | animating-logos |",
                            "review | |\n| film | builder-1 | lookdev-delivery | |"), "animating-logos is selected, but no builder"),
                          (("| lookdev-delivery |", "| lookdev-rendering |"), "names nobody for: delivery"),
                          (("| lookdev-delivery |", "| lookdev-shipping |"), "use all, a phase, or a range"),
                          (("storyboard, review | animating-logos |", "storyboard, review | |"), "say animating-logos was loaded for brief, but no Builds row")):
        assert md0.count(change[0]) == 1, change
        (ws / "project.md").write_text(md0.replace(*change), encoding="utf-8")
        found = " ".join(f["message"] for f in check(ws)["findings"])
        assert words in found, (words, found)
    (ws / "project.md").write_text(md0, encoding="utf-8")
    checks.append("builds: a selected skill, a route recorded as loaded or a phase that nobody has is caught")


def self_test():
    checks = []
    _test_documents(checks)
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp).resolve()
        lib = t / "lib"
        _library(lib)
        d = doctor(lib)
        assert not any(f["code"] == "library-incomplete" for f in d["findings"]), d["findings"]
        (lib / "animating-data" / "SKILL.md").unlink()
        assert any(f["code"] == "library-incomplete" for f in doctor(lib)["findings"])
        assert "| Item | Value | Note |" in doctor_md(d)
        checks.append("doctor: library count, tools, encoders, markdown report")
        ws = t / "ws"
        init(ws, "Test sting", lib)
        md0 = (ws / "project.md").read_text(encoding="utf-8")
        assert "# Project: Test sting" in md0 and f"Library path: `{lib}`" in md0 and "## Stops" in md0 and FORMAT_LINE in md0
        assert all((ws / f).is_dir() for f in FOLDERS)
        try:
            init(ws, "again")
            raise AssertionError("init over an existing project.md must be refused")
        except ValueError:
            pass
        checks.append("init: tree and card from assets/project-card.md; refuses to overwrite")
        s0 = status(ws)
        assert s0["index"] == 0 and s0["next_stop"] == "start" and s0["read"] == phase_file("coordinate").as_posix(), s0
        r = check(ws, "coordinate")
        assert r["status"] == "FAIL" and any("STOP start" in f["message"] for f in r["findings"]), r["findings"]
        _fill(ws, "coordinate")
        (ws / "project.md").write_text(_answer(md0, "start", "builders yes; 6 s, 25 fps, ProRes 4444; no a11y"), encoding="utf-8")
        assert check(ws, "coordinate")["status"] == "PASS", check(ws, "coordinate")["findings"]
        checks.append("check through coordinate: fails until the start stop is answered")
        _fill(ws, "brief")
        msgs = " ".join(f["message"] for f in check(ws, "brief")["findings"])
        for words in ("STOP brief", "PLACEHOLDER project.md", "direction / directing-motion: no receipt", "CARD Sound not recorded",
                      "CARD Accessibility not recorded", "CARD Level not recorded", "ROUTES no conditional route is recorded for brief"):
            assert words in msgs, (words, msgs)
        md = (ws / "project.md").read_text(encoding="utf-8")
        for r in table(md, "Card"):
            value = {"Accessibility": "not requested", "Level": "showcase", "Subagents": "builders"}.get(r["field"], "filled")
            md = re.sub(rf"^\| {re.escape(r['field'])} \| .*$", f"| {r['field']} | {value} | stated |", md, count=1, flags=re.M)
        md = _answer(md, "brief", "agent-chosen").replace("coordinate-storyboard, review | |", "coordinate-storyboard, review | animating-logos |")
        for p in PHASES[1:]:
            md = _add(md, "Route decisions", f"| {p} | animating-logos | loaded | a mark is supplied |")
        (ws / "project.md").write_text(md, encoding="utf-8")
        _receipts(ws, "direction", ["coordinate", "brief"])
        r = check(ws, "brief")
        assert any("without an Agent-chosen row" in f["message"] for f in r["findings"]), r["findings"]
        md = _add(md, "Agent-chosen", "| brief | read as a sting | unattended | 02-arc |")
        (ws / "project.md").write_text(md, encoding="utf-8")
        assert check(ws, "brief")["status"] == "PASS", check(ws, "brief")["findings"]
        checks.append("check through brief: card, receipts, route decisions, agent-chosen stop")
        for a, b in (("| 3 storyboard | todo | |", "| 3 storyboard | done (existing) | client-boards.pdf |"),
                     ("| 2 arc | todo | |", "| 2 arc | done (existing) | approved-direction.pdf |"),
                     ("| 0 coordinate | active | |", "| 0 coordinate | done | 00-coordinate |"),
                     ("| 1 brief | todo | |", "| 1 brief | done | 01-brief |"), ("| 4 lookdev | todo | |", "| 4 lookdev | active | |")):
            assert a in md, a
            md = md.replace(a, b)
        md = _add(md, "Builds", "| film | builder-1 | lookdev-delivery | animating-logos |")
        md = _add(md, "Specialists", "| animating-logos | yes | geometry | mark |")
        (ws / "project.md").write_text(md, encoding="utf-8")
        r = check(ws, "storyboard")
        assert r["status"] == "WARN" and sum(f["code"] == "existing-result" for f in r["findings"]) == 2, r["findings"]
        assert status(ws)["phase"] == "lookdev" and status(ws)["next_stop"] == "lookdev"
        assert status(ws)["read"].endswith("phase-4-lookdev.md")
        checks.append("existing results waived with evidence; status names the phase's own file")
        for f in (ws / "receipts/direction").glob("*.json"):  # saved with a byte-order mark, as Windows PowerShell 5.1 does
            f.write_text(f.read_text(encoding="utf-8"), encoding="utf-8-sig")
        (t / "task.md").write_text("Build the sting from the approved boards, at 1080 by 1080, into 07-rendering/source.")
        b = Path(brief(ws, "film", t / "task.md")["brief"]).read_text(encoding="utf-8")
        for s, duty in duties(builds(md)[0][1], PHASES[4:9], lib, ws).items():
            for x in duty["must"]:
                assert (lib / s / "references" / f"{x}.md").as_posix() in b, (s, x)
            for x in [*duty["maybe"], *duty["rest"], *duty["scripts"]]:
                assert f"`{x}" in b, (s, x)
        assert "`brief-and-causal-concepting.md`" not in b, "the brief asks again for what the lead's receipt covers"
        assert "{{" not in b and "Build the sting" in b and "### 1. `developing-visuals`" in b and "animating-logos" in b
        checks.append("brief: every skill, reference and script the builder owes, by path, with the task")
        _fill(ws, "specialists")
        hp = ws / "06-specialists/handoff.json"
        hp.write_text(hp.read_text(encoding="utf-8"), encoding="utf-8-sig")
        assert hash_cmd(ws, "lock")["status"] == "PASS"
        assert json.loads((ws / "06-specialists/handoff.json").read_text())["tasks"][0]["deliverables"][0]["sha256"]
        (ws / "05-experiment/lock.md").write_text("# lock\n\nchanged after acceptance\n")
        assert hash_cmd(ws, verify=True)["status"] == "FAIL"
        assert hash_cmd(ws, "lock")["status"] == "FAIL" and hash_cmd(ws, "lock", reaccept=True)["status"] == "PASS"
        checks.append("hash: records on acceptance, catches a later change, re-accepts only on request")
        _fill(ws, "review")  # rewrites handoff.json and lock.md, so the lock is accepted again
        assert hash_cmd(ws, "lock", reaccept=True)["status"] == "PASS"
        for sp in ("lookdev", "experiment", "review"):
            md = _answer(md, sp, "approved")
        (ws / "project.md").write_text(md, encoding="utf-8")
        _receipts(ws, "direction", ["coordinate", "brief", "review"])
        _receipts(ws, "film", PHASES[4:9])
        (ws / "07-rendering/frames/f_0001.png").write_text("x")
        head = "## Changes\n| At (s) | New for the viewer | Word, beat or state it belongs to | Hold reason |\n|---|---|---|---|\n"
        cl = ws / "05-experiment/changes.md"
        cl.write_text(head + "| 0.5 | the lid lifts | one | |\n| 4 | steam | two | |\n")
        msgs = " ".join(f["message"] for f in check(ws)["findings"])
        for words in ("manifest.json", "nothing is happening on the first frame", "from 0.5 to 4 s and no hold reason",
                      "VIEWERS 0 of 2"):
            assert words in msgs, (words, msgs)
        open_end = " ".join(change_problems(head + "| 0 | the lid lifts | one | |\n| 1.5 | steam | two | |\n", "x"))
        assert "the last row must be the time the piece ends" in open_end, open_end
        stall = " ".join(change_problems(head + "| 0 | the lid lifts | one | |\n| 1.5 | steam | two | |\n| 7 | End | | |\n", "x"))
        assert "from 1.5 to 7 s and no hold reason" in stall and "last row" not in stall, stall
        cl.write_text(head + "| 0 | the lid lifts | one | |\n| 1.5 | steam | two | time to read the name |\n| 4 | end | | |\n",
                      encoding="utf-8-sig")
        (ws / "07-rendering/manifest.json").write_text("{}")
        for n in "ab":
            (ws / f"09-review/viewers/{n}.md").write_text("I would have left at 3 s")
        r = check(ws)
        assert r["status"] == "WARN" and {f["code"] for f in r["findings"] if f["status"] == "WARN"} == {"existing-result"}, r["findings"]
        checks.append("showcase: a gap without a reason, a stall at the end, a dead first frame and missing viewers are caught")
        log = ws / "receipts/film/runs.jsonl"
        logged, real = log.read_bytes(), next(iter(sorted((lib / "animating-logos/scripts").glob("*.py")))).name
        for skill, script in (("developing-looks", f"../../animating-logos/scripts/{real}"), ("developing-looks", f"..\\{real}"),
                              ("../animating-logos", real), ("not-a-skill", real)):
            try:
                _run(ws, "film", "builder-1", skill, script, [str(ws / "project.md")])
            except ValueError:
                continue
            raise AssertionError(f"ran {script} as {skill}")
        assert log.read_bytes() == logged, "a refused run was logged"
        checks.append("run: a path in place of a script name and an unknown skill are refused and not logged")
        _test_receipts(ws, checks)
        (ws / "project.md").write_text(md.replace("| Accessibility | not requested |", "| Accessibility | requested: captions |"),
                                       encoding="utf-8")
        assert any("accessible" in f["message"] for f in check(ws)["findings"])
        checks.append("full gate: raster manifest, requested accessible forms")
        old = re.sub(r"^## Builds.*?(?=^## )", "## Skills loaded\n| Skill | Phase | Decision raised |\n|---|---|---|\n| directing-motion | brief "
                     "| x |\n| developing-visuals | lookdev | x |\n| developing-looks | lookdev | x |\n\n", md, flags=re.M | re.S)
        old = re.sub(r"^\| Level .*\n", "", old.replace(FORMAT_LINE + "\n", ""), flags=re.M)
        (ws / "project.md").write_text(old, encoding="utf-8")
        r = check(ws)
        assert r["status"] == "WARN" and any(f["code"] == "earlier-format" for f in r["findings"]), r["findings"]
        assert status(ws)["phase"] == "lookdev"
        (ws / "project.md").write_text(old.replace("| developing-looks | lookdev | x |\n", ""), encoding="utf-8")
        assert any(f["code"] == "core-not-loaded" for f in check(ws)["findings"])
        checks.append("a workspace from before receipts opens, passes with a warning that says what to add, and keeps its old gate")
    return {"tool": TOOL, "self_test": "PASS", "checks": checks}


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # a Windows console may not be UTF-8, and the status line has a middle dot
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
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
    c.add_argument("--piece", help="check only this piece's receipts, at handback")
    b = sub.add_parser("brief")
    b.add_argument("workspace")
    b.add_argument("--piece", required=True)
    b.add_argument("--task", required=True, help="a file saying what to build, with its inputs and limits")
    b.add_argument("--force", action="store_true")
    r = sub.add_parser("run", epilog="Put the script's own arguments after --")
    r.add_argument("workspace")
    r.add_argument("--piece", required=True)
    r.add_argument("--agent", required=True)
    r.add_argument("--skill", required=True)
    r.add_argument("script")
    h = sub.add_parser("hash")
    h.add_argument("workspace")
    h.add_argument("--task")
    h.add_argument("--reaccept", action="store_true")
    h.add_argument("--verify", action="store_true")
    argv = list(sys.argv[1:] if argv is None else argv)
    script_args = []
    if argv[:1] == ["run"] and "--" in argv:
        script_args, argv = argv[argv.index("--") + 1:], argv[:argv.index("--")]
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
            print(f"Read now: {rep['read']}")
            return 0
        elif a.cmd == "check":
            rep = check(a.workspace, a.through, a.piece)
        elif a.cmd == "brief":
            rep = brief(a.workspace, a.piece, a.task, a.force)
        elif a.cmd == "run":
            return run_script(a.workspace, a.piece, a.agent, a.skill, a.script, script_args)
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
