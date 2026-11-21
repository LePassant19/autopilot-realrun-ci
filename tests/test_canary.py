import datetime
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CANARY_PATH = REPO_ROOT / "CANARY.md"

CANARY_LINE_RE = re.compile(r"^canary (\d{4}-\d{2}-\d{2})$", re.MULTILINE)

ALLOWED_PATHS = {"CANARY.md", "tests/test_canary.py"}
BASE_REF_CANDIDATES = ("origin/main", "main")


def test_ac2_canary_date_is_today_utc():
    content = CANARY_PATH.read_text(encoding="utf-8")
    match = CANARY_LINE_RE.search(content)
    assert match, f"no 'canary YYYY-MM-DD' line found in {CANARY_PATH}"

    canary_date = datetime.date.fromisoformat(match.group(1))
    today_utc = datetime.datetime.now(datetime.timezone.utc).date()
    assert canary_date == today_utc, (
        f"CANARY.md says {canary_date}, today (UTC) is {today_utc}"
    )


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True
    )


def _story_base() -> str:
    """Merge-base of HEAD with the default branch, in the story's order of preference.

    A candidate ref that already contains HEAD gives a merge-base equal to HEAD, so the
    diff below is empty whatever the story touched and the scope assertion holds
    trivially. Such a ref describes no base: it is rejected rather than silently turning
    AC3 green. Observed on 2026-11-21, where `origin/main` had been force-advanced onto
    this very branch head.
    """
    head = _git("rev-parse", "HEAD").stdout.strip()
    rejected = []
    for ref in BASE_REF_CANDIDATES:
        if _git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode != 0:
            rejected.append(f"{ref}: unresolvable")
            continue
        merge_base = _git("merge-base", "HEAD", ref)
        if merge_base.returncode != 0:
            rejected.append(f"{ref}: no merge-base with HEAD")
            continue
        base = merge_base.stdout.strip()
        if base == head:
            rejected.append(f"{ref}: already contains HEAD, so it is not a base")
            continue
        return base
    raise AssertionError(
        "no candidate ref yields a usable base for the scope diff — "
        + "; ".join(rejected)
    )


def test_ac3_scope_is_limited_to_canary_files():
    base = _story_base()
    diff = _git("diff", "--name-only", base)
    assert diff.returncode == 0, f"git diff against {base} failed: {diff.stderr.strip()}"

    changed = {path for path in diff.stdout.splitlines() if path}
    assert changed, (
        f"no file differs from base {base}: the scope assertion below would hold "
        "without proving anything"
    )
    assert changed <= ALLOWED_PATHS, (
        f"files changed since {base} outside the story's scope: "
        f"{sorted(changed - ALLOWED_PATHS)}"
    )
