#!/usr/bin/env python3
"""qingying_audit.py — Zero-dependency health check & before/after audit for long-running AI projects and Skills.

Subcommands:
  scan     Measure directory bloat and list top heavy subdirectories / rule files.
  audit    Inspect a single SKILL.md / rule file for size, dead script/path refs, stale terms, and core coverage.
  compare  Run audit on OLD vs NEW versions and print exact measurable deltas.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote

IGNORE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".DS_Store"}
RULE_FILENAMES = {"SKILL.md", "GEMINI.md", "CLAUDE.md", "AGENTS.md", "README.md"}

SCRIPT_REF_RE = re.compile(r"\bscripts/([A-Za-z0-9_.\-/]+\.(?:py|sh|js|ts))\b")
FILE_URL_RE = re.compile(r"file://(/[^\s\)\"'\`>]+)")
MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)#\s]+)\)")


def human_bytes(num: int) -> str:
    n = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{num} B"


def dir_stats(path: Path) -> tuple[int, int]:
    total_bytes = 0
    total_files = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for fname in files:
            if fname == ".DS_Store":
                continue
            fp = Path(root) / fname
            try:
                if not fp.is_symlink():
                    total_bytes += fp.stat().st_size
                    total_files += 1
            except OSError:
                pass
    return total_bytes, total_files


def split_csv_terms(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [t.strip() for t in raw.split(",") if t.strip()]


def load_config_terms(config_path: str | None) -> tuple[list[str], list[str]]:
    if not config_path:
        return [], []
    data = json.loads(Path(config_path).read_text(encoding="utf-8"))
    return list(data.get("stale_terms", [])), list(data.get("core_terms", []))


def is_negated_line(line: str, term: str) -> bool:
    """Best-effort check: ignore stale term hits in explicit prohibition lines."""
    lower = line.lower()
    if term.lower() not in lower:
        return False
    neg_markers = ("禁止", "严禁", "停用", "不再", "废弃", "已暂停", "不许", "不要", "禁用", "do not", "never", "deprecated")
    return any(m in lower for m in neg_markers)


def audit_file(
    file_path: Path,
    root: Path | None,
    stale_terms: list[str],
    core_terms: list[str],
) -> dict:
    text = file_path.read_text(encoding="utf-8", errors="replace")
    lines_list = text.splitlines()
    line_count = len(lines_list)
    byte_count = file_path.stat().st_size

    # 1. Script references (scripts/foo.py)
    script_refs = sorted(set(SCRIPT_REF_RE.findall(text)))
    dead_scripts: list[str] = []
    if root and root.is_dir():
        for rel in script_refs:
            if not (root / "scripts" / rel).exists():
                dead_scripts.append(f"scripts/{rel}")

    # 2. file:// links & relative markdown links
    dead_links: list[str] = []
    for raw_url in sorted(set(FILE_URL_RE.findall(text))):
        decoded = unquote(raw_url).rstrip(".,:;")
        if "<" in decoded or "*" in decoded:
            continue
        if not Path(decoded).exists():
            dead_links.append(decoded)

    for raw_link in sorted(set(MD_LINK_RE.findall(text))):
        if raw_link.startswith(("http://", "https://", "mailto:", "file://", "#")):
            continue
        if "<" in raw_link or "*" in raw_link:
            continue
        candidate = (file_path.parent / unquote(raw_link)).resolve()
        if not candidate.exists():
            dead_links.append(raw_link)

    # 3. Stale terms (distinguish active hit vs negated prohibition note)
    stale_active: list[str] = []
    stale_negated: list[str] = []
    for term in stale_terms:
        matching_lines = [ln for ln in lines_list if term.lower() in ln.lower()]
        if not matching_lines:
            continue
        if all(is_negated_line(ln, term) for ln in matching_lines):
            stale_negated.append(term)
        else:
            stale_active.append(term)

    # 4. Core coverage
    core_present = [t for t in core_terms if t in text]
    core_missing = [t for t in core_terms if t not in text]

    return {
        "file": str(file_path),
        "lines": line_count,
        "bytes": byte_count,
        "script_refs": script_refs,
        "dead_scripts": dead_scripts,
        "dead_links": sorted(set(dead_links)),
        "stale_active": stale_active,
        "stale_negated": stale_negated,
        "core_present": core_present,
        "core_missing": core_missing,
        "core_total": len(core_terms),
    }


def print_audit(res: dict, title: str | None = None) -> None:
    if title:
        print(f"=== {title} ===")
    print(f"File: {res['file']}")
    print(f"  Size: {res['bytes']} B ({human_bytes(res['bytes'])}) | Lines: {res['lines']}")
    print(f"  Scripts referenced: {len(res['script_refs'])} | Dead scripts: {len(res['dead_scripts'])}")
    if res["dead_scripts"]:
        print(f"    DEAD SCRIPTS: {', '.join(res['dead_scripts'])}")
    print(f"  Dead links: {len(res['dead_links'])}")
    if res["dead_links"]:
        print(f"    DEAD LINKS: {', '.join(res['dead_links'])}")
    if res["stale_active"] or res["stale_negated"]:
        print(f"  Stale conflicts (active): {len(res['stale_active'])}")
        if res["stale_active"]:
            print(f"    ACTIVE: {', '.join(res['stale_active'])}")
        if res["stale_negated"]:
            print(f"    (Ignored prohibition notes: {', '.join(res['stale_negated'])})")
    else:
        print("  Stale conflicts (active): 0")
    if res["core_total"] > 0:
        print(f"  Core coverage: {len(res['core_present'])}/{res['core_total']}")
        if res["core_missing"]:
            print(f"    MISSING CORE: {', '.join(res['core_missing'])}")


def cmd_scan(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f"ERROR: root directory not found: {root}", file=sys.stderr)
        return 1

    entries: list[tuple[int, int, str, str]] = []
    for child in sorted(root.iterdir()):
        if child.name in IGNORE_DIRS:
            continue
        if child.is_dir():
            b, fc = dir_stats(child)
            entries.append((b, fc, "DIR ", child.name))
        elif child.is_file():
            try:
                entries.append((child.stat().st_size, 1, "FILE", child.name))
            except OSError:
                pass

    entries.sort(key=lambda x: x[0], reverse=True)
    total_b = sum(e[0] for e in entries)
    total_f = sum(e[1] for e in entries)

    print(f"=== Qingying Scan: {root} ===")
    print(f"Total: {human_bytes(total_b)} | {total_f} files\n")
    print(f"Top {min(args.top, len(entries))} heaviest items:")
    for b, fc, kind, name in entries[: args.top]:
        pct = (b / total_b * 100) if total_b else 0
        print(f"  [{kind}] {human_bytes(b):>9s} ({pct:4.1f}%) | {fc:5d} files | {name}")

    # Rule / Skill files inventory
    rule_hits: list[tuple[int, int, str]] = []
    for r, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS and not d.startswith("_archive")]
        for fn in files:
            if fn in RULE_FILENAMES:
                fp = Path(r) / fn
                try:
                    lines = len(fp.read_text(encoding="utf-8", errors="replace").splitlines())
                    rule_hits.append((fp.stat().st_size, lines, fp.relative_to(root).as_posix()))
                except OSError:
                    pass
    if rule_hits:
        rule_hits.sort(reverse=True)
        print("\nActive rule/doc files (excluding _archive*):")
        for b, lines, rel in rule_hits[:15]:
            flag = "  [HEAVY]" if lines > 120 or b > 10240 else ""
            print(f"  {human_bytes(b):>9s} | {lines:4d} lines | {rel}{flag}")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    fp = Path(args.file).expanduser().resolve()
    if not fp.is_file():
        print(f"ERROR: file not found: {fp}", file=sys.stderr)
        return 1
    root = Path(args.root).expanduser().resolve() if args.root else None
    cfg_stale, cfg_core = load_config_terms(args.config)
    stale = cfg_stale + split_csv_terms(args.stale)
    core = cfg_core + split_csv_terms(args.core)
    res = audit_file(fp, root, stale, core)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print_audit(res, title="Qingying Audit")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    old_p = Path(args.old).expanduser().resolve()
    new_p = Path(args.new).expanduser().resolve()
    for p in (old_p, new_p):
        if not p.is_file():
            print(f"ERROR: file not found: {p}", file=sys.stderr)
            return 1
    root = Path(args.root).expanduser().resolve() if args.root else None
    cfg_stale, cfg_core = load_config_terms(args.config)
    stale = cfg_stale + split_csv_terms(args.stale)
    core = cfg_core + split_csv_terms(args.core)

    old_res = audit_file(old_p, root, stale, core)
    new_res = audit_file(new_p, root, stale, core)

    if args.json:
        print(json.dumps({"before": old_res, "after": new_res}, ensure_ascii=False, indent=2))
        return 0

    print_audit(old_res, title="BEFORE")
    print()
    print_audit(new_res, title="AFTER")
    print("\n=== QINGYING DELTA ===")
    byte_diff_pct = ((new_res["bytes"] - old_res["bytes"]) / old_res["bytes"] * 100) if old_res["bytes"] else 0.0
    print(f"  Bytes:           {old_res['bytes']} -> {new_res['bytes']} ({byte_diff_pct:+.1f}%)")
    print(f"  Lines:           {old_res['lines']} -> {new_res['lines']} ({new_res['lines'] - old_res['lines']:+d})")
    print(f"  Dead scripts:    {len(old_res['dead_scripts'])} -> {len(new_res['dead_scripts'])}")
    print(f"  Dead links:      {len(old_res['dead_links'])} -> {len(new_res['dead_links'])}")
    print(f"  Stale conflicts: {len(old_res['stale_active'])} -> {len(new_res['stale_active'])}")
    if new_res["core_total"] > 0:
        print(
            f"  Core coverage:   {len(old_res['core_present'])}/{old_res['core_total']} "
            f"-> {len(new_res['core_present'])}/{new_res['core_total']}"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Qingying Skill — project & SKILL.md slimming auditor.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="Scan directory bloat and active rule files.")
    p_scan.add_argument("--root", required=True, help="Project root directory")
    p_scan.add_argument("--top", type=int, default=10, help="Number of top heavy items to show")
    p_scan.set_defaults(func=cmd_scan)

    for name, fn, help_txt in (
        ("audit", cmd_audit, "Audit one SKILL.md / rule file."),
        ("compare", cmd_compare, "Compare OLD vs NEW SKILL.md / rule file."),
    ):
        p = sub.add_parser(name, help=help_txt)
        if name == "audit":
            p.add_argument("--file", required=True, help="Target markdown file")
        else:
            p.add_argument("--old", required=True, help="Backed-up old file")
            p.add_argument("--new", required=True, help="Iterated new file")
        p.add_argument("--root", help="Project root used to verify scripts/* paths")
        p.add_argument("--stale", help="Comma-separated stale/deprecated terms")
        p.add_argument("--core", help="Comma-separated core required terms")
        p.add_argument("--config", help="Optional JSON file with stale_terms and core_terms")
        p.add_argument("--json", action="store_true", help="Output JSON")
        p.set_defaults(func=fn)

    return ap


def main() -> int:
    ap = build_parser()
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
