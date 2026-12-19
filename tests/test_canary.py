import datetime
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CANARY_PATH = REPO_ROOT / "CANARY.md"

CANARY_LINE_RE = re.compile(r"^canary (\d{4}-\d{2}-\d{2})$", re.MULTILINE)

STORY_PATHS = {"CANARY.md", "tests/test_canary.py"}
BASE_REF_CANDIDATES = ("origin/main", "main")


def test_ac1_canary_file_has_today_date():
    content = CANARY_PATH.read_text(encoding="utf-8")
    today_utc = datetime.datetime.now(datetime.timezone.utc).date()
    assert f"canary {today_utc.isoformat()}" in content, (
        f"{CANARY_PATH} has no 'canary {today_utc.isoformat()}' line"
    )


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
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True)


def _story_base() -> str:
    for ref in BASE_REF_CANDIDATES:
        if _git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode != 0:
            continue
        merge_base = _git("merge-base", "HEAD", ref)
        if merge_base.returncode == 0:
            return merge_base.stdout.strip()
    raise AssertionError(
        f"none of {', '.join(BASE_REF_CANDIDATES)} yields a merge-base with HEAD"
    )


def test_ac3_scope_is_limited_to_canary_files():
    base = _story_base()
    diff = _git("diff", "--name-only", base)
    assert diff.returncode == 0, f"git diff against {base} failed: {diff.stderr.strip()}"

    changed = {path for path in diff.stdout.splitlines() if path}

    # An upper bound alone is vacuous: a branch that changed nothing — or only this
    # proof file, without CANARY.md — satisfies `changed <= STORY_PATHS` while proving
    # nothing. Anchoring on the story's artifact makes the assertion falsifiable, and
    # also covers the degenerate base (a candidate ref sitting on HEAD gives an empty
    # diff) that no equality guard on `base` can rule out.
    assert "CANARY.md" in changed, (
        f"CANARY.md is unchanged since base {base} (changed: {sorted(changed)}) — "
        "the story's artifact is absent from this branch's diff"
    )
    assert changed <= STORY_PATHS, (
        f"files changed since {base} outside the story's scope: "
        f"{sorted(changed - STORY_PATHS)}"
    )
