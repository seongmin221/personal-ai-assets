"""Register/unregister a folder as trusted in ~/.claude.json."""
import json
import os
import tempfile
from typing import Optional

from stafflib import StaffError


def claude_json_path() -> str:
    return os.path.join(os.path.expanduser("~"), ".claude.json")


def _load(cj: str) -> dict:
    try:
        with open(cj, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise StaffError("claude_json_invalid", path=cj, detail=str(e))
    if not isinstance(data, dict):
        raise StaffError("claude_json_invalid", path=cj, detail="top level is not an object")
    return data


def _projects(data: dict, cj: str) -> dict:
    projects = data.setdefault("projects", {})
    if not isinstance(projects, dict):
        raise StaffError("claude_json_invalid", path=cj, detail="projects is not an object")
    return projects


def _write(cj: str, data: dict) -> None:
    directory = os.path.dirname(cj)
    mode = None
    if os.path.exists(cj):
        mode = os.stat(cj).st_mode & 0o777
    tmp = tempfile.NamedTemporaryFile("w", dir=directory, delete=False, encoding="utf-8")
    try:
        with tmp:
            json.dump(data, tmp, indent=2, ensure_ascii=False)
        if mode is not None:
            os.chmod(tmp.name, mode)
        os.replace(tmp.name, cj)
    except BaseException:
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)
        raise


def set_trust(path: str) -> dict:
    cj = claude_json_path()
    # Read right before writing: running Claude sessions also write this file.
    data = _load(cj)
    projects = _projects(data, cj)
    entry = projects.get(path)
    created = not isinstance(entry, dict)
    previous = None  # type: Optional[bool]
    if created:
        entry = {}
        projects[path] = entry
    else:
        previous = entry.get("hasTrustDialogAccepted")
    entry["hasTrustDialogAccepted"] = True
    _write(cj, data)
    return {"created": created, "previous": previous}


def remove_trust(path: str, undo: dict) -> None:
    cj = claude_json_path()
    if not os.path.exists(cj):
        return
    data = _load(cj)
    projects = _projects(data, cj)
    if undo.get("created"):
        projects.pop(path, None)
    else:
        entry = projects.get(path)
        if not isinstance(entry, dict):
            return
        if undo.get("previous") is None:
            entry.pop("hasTrustDialogAccepted", None)
        else:
            entry["hasTrustDialogAccepted"] = undo["previous"]
    _write(cj, data)
