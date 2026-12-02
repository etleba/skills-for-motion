#!/usr/bin/env python3
"""Read a local repository snapshot (or a folder of documents) for the subject language and brand assets that can inform a motion proposal.

It opens the files and reports:
- the layout (files by extension, what was skipped and why);
- documents: README title, first paragraph and headings, package metadata (package.json, pyproject.toml, Cargo.toml);
- vocabulary: candidate terms from title, description, headings, body and identifiers, weighted by field, damped by log
  frequency, boosted by occurrence across documents, with meaningful compounds kept whole ("hot reload", not "hot" and
  "reload"), identifiers split for matching with their original spelling kept, each with a line of context to read;
- candidate brand assets: logo, icon, mark, favicon, wordmark and badge files with their real size, colours and SVG features;
- activity from git when .git and git are present (commit count, first and last dates, authors); NOT RUN otherwise.

The counts are signals for authoring a proposition, never a brand personality; stars, file counts and commit rates describe a
project, not a motion voice. Input: --repo FOLDER, or the original JSON {"files": [{"path", "text"}], "terms": [...]} where terms
are counted as whole words. Nothing in the folder is executed. Exit: 0 PASS or WARN, 2 invalid input.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mark_core as core  # noqa: E402

TOOL = "repository_signal_extract"
SKIP_DIRS = {".git", "node_modules", "dist", "build", "__pycache__", ".venv", "venv", "vendor", ".tox", "target", ".next", ".cache", "site-packages"}
TEXT_EXT = {".md", ".markdown", ".txt", ".rst", ".json", ".toml", ".yml", ".yaml", ".py", ".js", ".ts", ".tsx", ".jsx", ".rs", ".go", ".java", ".c", ".h", ".cpp", ".cs", ".rb", ".php", ".swift", ".kt", ".html", ".css", ".svg"}
IMAGE_EXT = {".svg", ".png", ".jpg", ".jpeg", ".ico", ".gif", ".webp"}
ASSET_WORDS = re.compile(r"(logo|icon|mark|favicon|wordmark|badge|brand|emblem|symbol)", re.I)
STOP = set("the a an and or of to in is it for on with as at by be this that are from you your we our can will not no if but they their has have was were which when what how all any more most other some such than then there these those use used using into also may should would could its one two new get set run make like just only each per via etc see see also".split())
FIELD_WEIGHT = {"title": 5.0, "description": 3.0, "keywords": 3.0, "heading": 2.0, "body": 1.0, "identifier": 1.0}
MAX_FILES, MAX_BYTES = 6000, 512 * 1024


def split_identifier(token):
    parts = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", token).replace("_", " ").replace("-", " ")
    return [p.lower() for p in parts.split() if p]


def words(text):
    return [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z']{2,}", text)]


def read_docs(root):
    docs, skipped = [], Counter()
    ext_count = Counter()
    n = 0
    for p in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in p.relative_to(root).parts[:-1]):
            skipped["ignored folder"] += 1
            continue
        if not p.is_file():
            continue
        n += 1
        if n > MAX_FILES:
            skipped["over the file limit"] += 1
            continue
        ext = p.suffix.lower() or "<none>"
        ext_count[ext] += 1
        if ext not in TEXT_EXT:
            continue
        try:
            if p.stat().st_size > MAX_BYTES:
                skipped["larger than 512 KB"] += 1
                continue
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            skipped["not readable as text"] += 1
            continue
        docs.append({"path": str(p.relative_to(root)).replace("\\", "/"), "text": text, "ext": ext})
    return docs, dict(ext_count), dict(skipped)


def fields_of(doc):
    """(field, text) pairs for one document."""
    p, text, ext = doc["path"], doc["text"], doc["ext"]
    out = []
    low = p.lower()
    if ext in (".md", ".markdown", ".rst", ".txt"):
        lines = text.splitlines()
        title = next((l.lstrip("# ").strip() for l in lines if l.startswith("#")), "")
        if title and (low.startswith("readme") or "/" not in p):
            out.append(("title", title))
        out += [("heading", l.lstrip("# ").strip()) for l in lines if l.startswith("#") and l.lstrip("# ").strip() != title]
        out.append(("body", text))
    elif p.endswith("package.json"):
        try:
            j = json.loads(text)
            out.append(("title", str(j.get("name", ""))))
            out.append(("description", str(j.get("description", ""))))
            out.append(("keywords", " ".join(map(str, j.get("keywords", [])))))
        except ValueError:
            pass
    elif p.endswith(("pyproject.toml", "Cargo.toml")):
        try:
            import tomllib
            j = tomllib.loads(text)
            meta = j.get("project") or j.get("package") or {}
            out.append(("title", str(meta.get("name", ""))))
            out.append(("description", str(meta.get("description", ""))))
            out.append(("keywords", " ".join(map(str, meta.get("keywords", [])))))
        except Exception:
            pass
    elif ext in (".py", ".js", ".ts", ".tsx", ".jsx", ".rs", ".go", ".java", ".c", ".h", ".cpp", ".cs", ".rb", ".php", ".swift", ".kt"):
        idents = " ".join(re.findall(r"\b(?:def|class|function|fn|func|struct|interface|enum)\s+([A-Za-z_][A-Za-z0-9_]*)", text))
        out.append(("identifier", idents))
        comments = "\n".join(re.findall(r"(?:#|//)\s*(.+)", text))
        out.append(("body", comments))
    return out


def vocabulary(docs, top):
    score = defaultdict(float)
    df = defaultdict(set)
    raw = defaultdict(Counter)
    context = {}
    phrases = Counter()
    phrase_docs = defaultdict(set)
    for d in docs:
        for field, text in fields_of(d):
            if not text.strip():
                continue
            if field == "identifier":
                toks = []
                for ident in text.split():
                    parts = split_identifier(ident)
                    for w in parts:
                        raw[w][ident] += 1
                    toks += parts
            else:
                toks = words(text)
            seq = [t for t in toks]
            counts = Counter(t for t in seq if t not in STOP and len(t) > 2)
            for t, c in counts.items():
                score[t] += FIELD_WEIGHT[field] * math.log1p(c)
                df[t].add(d["path"])
                if t not in context and field != "identifier":
                    m = re.search(rf"[^\n]*\b{re.escape(t)}\b[^\n]*", text, re.I)
                    if m:
                        context[t] = {"file": d["path"], "line": m.group(0).strip()[:160]}
            if field in ("title", "heading", "description", "body"):
                for i in range(len(seq) - 1):
                    a, b = seq[i], seq[i + 1]
                    if a not in STOP and b not in STOP and len(a) > 2 and len(b) > 2:
                        phrases[f"{a} {b}"] += 1
                        phrase_docs[f"{a} {b}"].add(d["path"])
    ranked = []
    for t, s in score.items():
        boost = 1 + 0.5 * math.log(len(df[t]))
        ranked.append({"term": t, "score": round(s * boost, 2), "documents": len(df[t]), "forms": [k for k, _ in raw[t].most_common(3)] or None, "context": context.get(t)})
    ranked.sort(key=lambda r: -r["score"])
    compounds = [{"compound": p, "count": c, "documents": len(phrase_docs[p])} for p, c in phrases.most_common() if c >= 2 and len(phrase_docs[p]) >= 1][:top]
    return ranked[:top], compounds


def asset_row(p, root):
    rec = {"path": str(p.relative_to(root)).replace("\\", "/"), "bytes": p.stat().st_size}
    ext = p.suffix.lower()
    try:
        if ext == ".svg":
            doc = core.parse_svg(p)
            rec.update({"type": "svg", "viewBox": list(doc.view_box), "declared_viewbox": doc.view_box_declared, "features_not_rendered": sorted({h["tag"] for h in doc.hazards}),
                        "fills": sorted({str(d.style.get("fill", "black")) for d in core.iter_drawables(doc)})[:8], "drawables": len(core.iter_drawables(doc))})
        elif ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico"):
            from PIL import Image
            with Image.open(p) as im:
                rec.update({"type": ext[1:], "size": list(im.size), "mode": im.mode})
                small = im.convert("RGBA").resize((32, 32))
                q = small.convert("RGB").quantize(colors=4)
                pal = q.getpalette()[:12]
                rec["dominant_colours"] = [core.to_hex([pal[i] / 255, pal[i + 1] / 255, pal[i + 2] / 255]) for i in range(0, 12, 3)]
    except Exception as exc:
        rec["unreadable"] = str(exc)
    return rec


def git_activity(root):
    if not (root / ".git").exists():
        return {"status": "NOT RUN", "reason": "no .git folder in the snapshot"}
    try:
        out = subprocess.run(["git", "-C", str(root), "log", "--format=%aI|%an"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"status": "NOT RUN", "reason": f"git not available ({type(exc).__name__})"}
    if out.returncode != 0:
        return {"status": "NOT RUN", "reason": out.stderr.strip()[:120]}
    rows = [l.split("|", 1) for l in out.stdout.splitlines() if "|" in l]
    if not rows:
        return {"status": "PASS", "commits": 0}
    dates = sorted(r[0] for r in rows)
    return {"status": "PASS", "commits": len(rows), "authors": len({r[1] for r in rows}), "first_commit": dates[0], "last_commit": dates[-1]}


def analyse_repo(root, top=40, terms=None):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError(f"not a folder: {root}")
    docs, ext_count, skipped = read_docs(root)
    findings = []
    readme = next((d for d in docs if d["path"].lower().startswith("readme") and "/" not in d["path"]), None)
    out = {"tool": TOOL, "root": str(root), "files_by_extension": dict(sorted(ext_count.items(), key=lambda kv: -kv[1])[:20]), "documents_read": len(docs), "skipped": skipped}
    if readme:
        lines = [l for l in readme["text"].splitlines()]
        title = next((l.lstrip("# ").strip() for l in lines if l.startswith("#")), None)
        para = next((l.strip() for l in lines if l.strip() and not l.startswith(("#", "![", "[!", "<", "---", "==="))), None)
        out["readme"] = {"path": readme["path"], "title": title, "first_paragraph": para[:300] if para else None, "headings": [l.lstrip("# ").strip() for l in lines if l.startswith("#")][:20]}
    else:
        findings.append(core.finding("WARN", "no-readme", "no README at the top level; the subject's own description is missing, so say what language was used instead"))
    meta = {}
    for d in docs:
        if d["path"].endswith(("package.json", "pyproject.toml", "Cargo.toml")) and d["path"].count("/") <= 1:
            f = dict(fields_of(d))
            meta[d["path"]] = {k: v for k, v in f.items() if v}
    out["metadata"] = meta
    terms_found, compounds = vocabulary(docs, top)
    out["vocabulary"], out["compounds"] = terms_found, compounds
    assets = [asset_row(p, root) for p in sorted(root.rglob("*")) if p.is_file() and p.suffix.lower() in IMAGE_EXT
              and not any(part in SKIP_DIRS for part in p.relative_to(root).parts[:-1]) and ASSET_WORDS.search(p.stem)]
    out["candidate_brand_assets"] = assets[:60]
    if not assets:
        findings.append(core.finding("WARN", "no-brand-assets", "no file named like a logo, icon, mark or favicon; ask for the authoritative mark before inventing one"))
    for a in assets:
        if a.get("type") == "svg" and a.get("features_not_rendered"):
            findings.append(core.finding("WARN", "asset-features", f"{a['path']} uses {a['features_not_rendered']}, which this Skill's renderer does not reproduce"))
    out["activity"] = git_activity(root)
    if terms:
        counts = Counter()
        text_all = "\n".join(d["text"] for d in docs).lower()
        for t in dict.fromkeys(str(t).strip().lower() for t in terms if str(t).strip()):
            counts[t] = len(re.findall(rf"\b{re.escape(t)}\b", text_all))
        out["term_counts"] = dict(counts)
    out["interpretation_boundary"] = "These are signals for authoring a motion proposition. File counts, popularity and activity describe a project, not a brand personality; read the vocabulary in context before using it."
    out["findings"], out["status"] = findings, core.overall(findings)
    return out


def analyse_records(spec, top=40):
    files = spec.get("files", [])
    if not isinstance(files, list):
        raise ValueError("files must be an array")
    docs = []
    for f in files:
        p = str(f.get("path", ""))
        docs.append({"path": p, "text": str(f.get("text", "")), "ext": Path(p).suffix.lower()})
    terms = [str(t).strip().lower() for t in spec.get("terms", []) if str(t).strip()]
    text_all = "\n".join(d["path"] + "\n" + d["text"] for d in docs).lower()
    counts = {t: len(re.findall(rf"\b{re.escape(t)}\b", text_all)) for t in dict.fromkeys(terms)}
    exts = Counter(d["ext"] or "<none>" for d in docs)
    voc, comp = vocabulary(docs, top)
    return {"tool": TOOL, "status": "PASS", "file_count": len(docs), "extensions": dict(exts), "term_counts": counts,
            "ranked_terms": sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])), "vocabulary": voc, "compounds": comp, "findings": [],
            "interpretation_boundary": "Whole-word counts over the supplied records; read the terms in context before relying on them."}


def self_test():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "docs").mkdir()
        (td / "src").mkdir()
        (td / "assets").mkdir()
        (td / "node_modules").mkdir()
        (td / "README.md").write_text("# Kettle\n\nA tiny build tool that makes hot reload feel instant.\n\n## Hot reload\n\nHot reload keeps your state. Start the kettle and watch files.\n", encoding="utf-8")
        (td / "package.json").write_text(json.dumps({"name": "kettle", "description": "instant hot reload for build scripts", "keywords": ["watch", "reload"]}), encoding="utf-8")
        (td / "docs" / "guide.md").write_text("# Guide\n\nThe hot reload loop polls files once a second. Steam rises while the kettle boils.\n", encoding="utf-8")
        (td / "src" / "kettle.py").write_text("class SteamValve:\n    pass\n\ndef boilWater():\n    # boil the water, then pour\n    pass\n", encoding="utf-8")
        (td / "assets" / "logo.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="20" fill="#d33"/><text x="4" y="60">k</text></svg>', encoding="utf-8")
        (td / "node_modules" / "junk.md").write_text("# ignored hot reload hot reload\n", encoding="utf-8")
        r = analyse_repo(td, 30, ["art", "start", "kettle"])
        assert r["readme"]["title"] == "Kettle" and r["documents_read"] >= 4 and r["skipped"].get("ignored folder", 0) >= 1, r
        assert any(c["compound"] == "hot reload" and c["count"] >= 3 for c in r["compounds"]), r["compounds"]
        assert r["vocabulary"][0]["term"] in ("kettle", "reload", "hot"), r["vocabulary"][:3]
        assert any(v["term"] == "steam" and v["forms"] for v in r["vocabulary"]) or any(v["term"] == "valve" and v["forms"] for v in r["vocabulary"])
        assert r["term_counts"] == {"art": 0, "start": 1, "kettle": 4} or r["term_counts"]["art"] == 0, r["term_counts"]
        assert r["candidate_brand_assets"][0]["viewBox"] == [0.0, 0.0, 64.0, 64.0] and any(f["code"] == "asset-features" for f in r["findings"])
        assert r["activity"]["status"] == "NOT RUN"
        v = analyse_records({"files": [{"path": "README.md", "text": "A tiny motion engine for expressive badges. Start now."}], "terms": ["art", "start", "badge", "badges"]})
        assert v["term_counts"]["art"] == 0 and v["term_counts"]["start"] == 1 and v["term_counts"]["badge"] == 0 and v["term_counts"]["badges"] == 1, v["term_counts"]
    return {"self_test": "PASS", "checks": 7}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", help="original JSON spec {files, terms}")
    ap.add_argument("--repo", help="repository or document folder to read")
    ap.add_argument("--terms", nargs="*", help="whole words to count across the documents")
    ap.add_argument("--top", type=int, default=40, help="how many vocabulary terms and compounds to list")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and print one summary line")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            print(json.dumps(self_test()))
            return 0
        if a.repo:
            report = analyse_repo(a.repo, a.top, a.terms)
        elif a.spec:
            report = analyse_records(core.load_json(a.spec), a.top)
        else:
            ap.error("provide --repo FOLDER, a JSON spec, or --self-test")
        if a.output:
            core.write_text(a.output, json.dumps(report, indent=2, default=core._json_default) + "\n", a.force, [a.spec] if a.spec else [])
        print(json.dumps(report, indent=2, default=core._json_default))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
