"""Private-term matching, shared by the app, run_evals.py and the pre-commit scan. The terms themselves live only
in PRIVATE_TERMS in the git-ignored .env and are never printed.

    .venv/bin/python privacy.py      # scan every file git would commit; prints file names and counts, never the terms
"""

import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).parent


def fold(text: str) -> str:
    """Undo cosmetic disguises: accents, full-width letters and zero-width characters."""
    return "".join(c for c in unicodedata.normalize("NFKD", text or "")
                   if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")


def load_terms() -> list[str]:
    raw = os.getenv("PRIVATE_TERMS") or dotenv_values(ROOT / ".env").get("PRIVATE_TERMS") or ""
    return [t.strip() for t in raw.split(",") if t.strip()]


def pattern(terms: list[str]) -> re.Pattern | None:
    """Matches folded text. Words of a term may be joined, or separated by any spaces or punctuation."""
    words = [re.findall(r"[^\W_]+", fold(t)) for t in terms]
    alternatives = [r"[\W_]*".join(map(re.escape, w)) for w in words if w]
    if not alternatives:
        return None
    return re.compile(r"(?<![^\W_])(?:" + "|".join(alternatives) + r")(?![^\W_])", re.IGNORECASE)


def scan_repo() -> int:
    terms = load_terms()
    rx = pattern(terms)
    if not rx:
        print("PRIVATE_TERMS is empty: nothing was checked")
        return 2
    names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True,
                           text=True, check=True).stdout.splitlines()
    hits = 0
    for name in names:
        path = ROOT / name
        if not path.is_file():
            continue  # deleted in the working tree
        n = len(rx.findall(fold(name + "\n" + path.read_text(encoding="utf-8", errors="ignore"))))
        if n:
            hits += 1
            print(f"PRIVATE TERM in {name} ({n}x)")
    print(f"{len(names)} files checked against {len(terms)} terms: {hits} with hits")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(scan_repo())
