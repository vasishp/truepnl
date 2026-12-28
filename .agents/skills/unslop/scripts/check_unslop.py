#!/usr/bin/env python3
"""Deterministic lint check for pstack unslop rules across markdown files."""
import re
import sys
from pathlib import Path

BANNED_WORDS = [
    r"\badditionally\b",
    r"\bcrucial\b",
    r"\bdelve\b",
    r"\bdelving\b",
    r"\benhance\b",
    r"\benhancing\b",
    r"\bfoster\b",
    r"\bfostering\b",
    r"\blandscape\b",
    r"\bpivotal\b",
    r"\bshowcase\b",
    r"\bshowcasing\b",
    r"\btestament\b",
    r"\bunderscore\b",
    r"\bunderscoring\b",
    r"\bvibrant\b",
    r"\btapestry\b",
    r"\bleverage\b",
    r"\bleveraging\b",
    r"\butilize\b",
    r"\butilizing\b",
    r"\bboasts\b",
    r"\bserves as\b",
    r"\bstands as\b",
    r"\bsubstrate\b",
    r"\bparadigm\b",
    r"\bnorth star\b",
    r"\bflywheel\b",
    r"\bscaffolding\b",
    r"\bbedrock\b",
    r"\bwedge\b",
    r"\blocus\b",
    r"\bvantage\b",
    r"\bnexus\b",
    r"\bendgame\b",
]

BANNED_PHRASES = [
    r"in order to\b",
    r"it is important to note",
    r"it is worth noting",
    r"as we look to the future",
    r"let's explore",
    r"i hope this helps",
    r"let me know if",
    r"not just [^.,\n]+, but",
]

def check_file(path: Path) -> list[str]:
    issues = []
    text = path.read_text(encoding="utf-8")
    in_code_block = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        # Strip inline code and markdown URLs before scanning prose
        prose = re.sub(r"`[^`]*`", "", line)
        prose = re.sub(r"\]\([^)]*\)", "]", prose)
        if "—" in prose or "–" in prose:
            issues.append(f"{path}:{lineno}: unslop#13 violation (em/en dash found in prose)")
        for pat in BANNED_WORDS + BANNED_PHRASES:
            m = re.search(pat, prose, flags=re.IGNORECASE)
            if m:
                issues.append(f"{path}:{lineno}: unslop violation matched '{m.group(0)}'")
    return issues

def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: check_unslop.py <file_or_dir> [...]")
        return 2
    all_issues = []
    for arg in sys.argv[1:]:
        p = Path(arg)
        targets = sorted(p.rglob("*.md")) if p.is_dir() else [p]
        for t in targets:
            all_issues.extend(check_file(t))
    if all_issues:
        for issue in all_issues:
            print(issue)
        print(f"\nFAILED: {len(all_issues)} unslop issue(s) found.")
        return 1
    print("PASSED: 0 unslop issues found.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
