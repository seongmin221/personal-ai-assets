"""spawn-staff 공용 순수 함수. 표준 라이브러리만 쓴다."""
from __future__ import annotations

import json
import os
import re
import subprocess
import unicodedata
from typing import Optional

NAME_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
MANAGER_RE = re.compile(r"^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)?$")


class StaffError(Exception):
    def __init__(self, error, code=2, **extra):
        super().__init__(error)
        self.error = error
        self.code = code
        self.extra = extra


def validate_name(name: str) -> None:
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise StaffError("name_invalid", 2, name=name)


def validate_manager(addr: Optional[str]) -> None:
    if addr is None:
        return
    if not isinstance(addr, str) or not MANAGER_RE.fullmatch(addr):
        raise StaffError("manager_invalid", 2, manager=addr)


def slug(branch: str) -> str:
    """Herdr mods/worktree/main.js 의 slug() 와 같은 결과를 낸다."""
    norm = unicodedata.normalize("NFC", branch)
    out = []
    in_run = False
    for c in norm:
        if unicodedata.category(c)[0] in "LMN" or c in "._-":
            out.append(c)
            in_run = False
        elif not in_run:
            out.append("-")
            in_run = True
    name = "".join(out).strip("-")
    if name:
        return name
    h = 2166136261
    for c in norm:
        h = ((h ^ ord(c)) * 16777619) & 0xFFFFFFFF
    return "branch-%08x" % h


def worktrees_root(settings_path: str) -> str:
    default = os.path.join(os.path.expanduser("~"), ".herdr", "worktrees")
    if not os.path.isfile(settings_path):
        return default
    try:
        with open(settings_path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        raise StaffError("bad_settings", 2, path=settings_path)
    wt = data.get("worktrees") if isinstance(data, dict) else None
    if not isinstance(wt, dict) or "directory" not in wt:
        return default
    d = wt["directory"]
    if not isinstance(d, str) or not d:
        raise StaffError("bad_settings", 2, path=settings_path)
    if d == "~" or d.startswith("~/"):
        return os.path.join(os.path.expanduser("~"), d[2:]) if d != "~" else os.path.expanduser("~")
    if os.path.isabs(d):
        return d
    raise StaffError("bad_settings", 2, path=settings_path)


def _git(repo, *args):
    r = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True)
    if r.returncode != 0:
        raise StaffError("not_git_repo", 2, path=repo)
    return r.stdout.strip()


def repo_info(repo: str) -> dict:
    top = _git(repo, "rev-parse", "--show-toplevel")
    common = _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").rstrip("/")
    base = os.path.basename(common)
    if base == ".git" or base == ".bare":
        name = os.path.basename(os.path.dirname(common))
    elif base.endswith(".git"):
        name = base[:-4]
    else:
        name = base
    head = _git(repo, "rev-parse", "HEAD")
    dirty = bool(_git(repo, "status", "--porcelain"))
    return {"top": top, "name": name, "head": head, "dirty": dirty}


def first_message(name: str, handoff_path: str, manager: Optional[str]) -> str:
    msg = (
        'You are staff "%s" started by spawn-staff. Read %s and the "직원 규칙" section '
        'of the spawn-staff skill (~/.claude/skills/spawn-staff/SKILL.md), delete the HANDOFF.md, '
        'then follow "재개 시 첫 행동".' % (name, handoff_path)
    )
    if manager:
        msg += '\nManager: %s (report with: hc send %s "...").' % (manager, manager)
    return msg


def fill_handoff(text: str, fields: dict) -> str:
    def render(v):
        return "null" if v is None else str(v)

    lines = text.split("\n")
    if lines and lines[0] == "---" and "---" in lines[1:]:
        end = lines.index("---", 1)
        front, rest = lines[1:end], lines[end:]
        remaining = dict(fields)
        for i, line in enumerate(front):
            m = re.match(r"^([A-Za-z0-9_-]+):", line)
            if m and m.group(1) in remaining:
                k = m.group(1)
                front[i] = "%s: %s" % (k, render(remaining.pop(k)))
        for k, v in remaining.items():
            front.append("%s: %s" % (k, render(v)))
        return "\n".join(["---"] + front + rest)
    block = "".join("%s: %s\n" % (k, render(v)) for k, v in fields.items())
    return "---\n" + block + "---\n" + text
