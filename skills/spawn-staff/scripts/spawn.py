"""spawn-staff: worktree 를 만들고 신뢰 등록·기록 폴더 작성 후 Herdr 공간에서 Claude 를 띄운다.

stdout 은 항상 JSON 하나. 종료 코드: 0 성공, 2 입력 오류, 3 외부 명령 실패, 4 예기치 못한 오류.
"""
import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import traceback
from typing import List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stafflib  # noqa: E402
import trust  # noqa: E402
from stafflib import StaffError  # noqa: E402

CLAUDE_ARGV = '["claude","--dangerously-skip-permissions"]'


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise StaffError("bad_args", 2, detail=message)


def _parse(argv):
    p = _Parser(prog="spawn.sh", add_help=False)
    p.add_argument("--repo", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--branch", required=True)
    p.add_argument("--handoff-file", required=True)
    p.add_argument("--manager")
    p.add_argument("--dry-run", action="store_true")
    return p.parse_args(argv)


def _emit(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")


def _run(cmd, error):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise StaffError(error, 3, cmd=cmd, stderr=r.stderr.strip(), returncode=r.returncode)
    return r


def _herdr_argv(worktree, name, task):
    return [os.environ.get("SPAWN_STAFF_HERDR_APP", "herdr-app"), "do", "space.new",
            "--folder", worktree, "--tab", name, "--argv", CLAUDE_ARGV,
            "--task", task, "--focus", "false"]


def _launch(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    try:
        data = json.loads(r.stdout)
    except ValueError:
        data = None
    if (r.returncode != 0 or not isinstance(data, dict) or "error" in data
            or not data.get("terminal")):
        raise StaffError("herdr_failed", 3, cmd=cmd, stderr=r.stderr.strip(),
                         stdout=r.stdout.strip(), returncode=r.returncode)
    return data


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def spawn(args, undo):
    """Step 1–6. Appends undo callables to `undo` as each step succeeds."""
    home = os.path.expanduser("~")
    # 1. 검증
    stafflib.validate_name(args.name)
    stafflib.validate_manager(args.manager)
    if not os.path.isfile(args.handoff_file):
        raise StaffError("handoff_missing", 2, path=args.handoff_file)
    info = stafflib.repo_info(args.repo)
    top = info["top"]
    staff_dir = os.path.join(home, ".claude", "staff", args.name)
    if os.path.lexists(staff_dir):
        raise StaffError("name_taken", 2, staff_dir=staff_dir)
    # 2. worktree 경로
    settings = os.path.join(home, ".config", "herdr-app", "settings.json")
    worktree = os.path.join(stafflib.worktrees_root(settings), info["name"],
                            stafflib.slug(args.branch))
    if os.path.lexists(worktree):
        raise StaffError("worktree_exists", 2, worktree=worktree)

    handoff_path = os.path.join(staff_dir, "HANDOFF.md")
    task = stafflib.first_message(args.name, handoff_path, args.manager)
    cmd = _herdr_argv(worktree, args.name, task)
    tip = subprocess.run(
        ["git", "-C", top, "rev-parse", "--verify", "--quiet",
         "refs/heads/" + args.branch + "^{commit}"],
        capture_output=True, text=True)
    has_branch = tip.returncode == 0
    # 있는 브랜치는 그 끝 커밋에서, 새 브랜치는 저장소 HEAD 에서 시작한다.
    base_commit = tip.stdout.strip() if has_branch else info["head"]
    result = {
        "name": args.name, "repo": top, "worktree": worktree, "branch": args.branch,
        "base_commit": base_commit, "staff_dir": staff_dir,
        "created_branch": not has_branch, "dirty": info["dirty"],
    }
    if args.dry_run:
        result["argv"] = cmd
        return result

    # 3. git worktree add
    if has_branch:
        add = ["git", "-C", top, "worktree", "add", worktree, args.branch]
    else:
        add = ["git", "-C", top, "worktree", "add", "-b", args.branch, worktree, "HEAD"]
    _run(add, "git_failed")
    if not has_branch:
        undo.append(lambda: _run(["git", "-C", top, "branch", "-D", args.branch], "git_failed"))
    undo.append(lambda: _run(["git", "-C", top, "worktree", "remove", "--force", worktree],
                             "git_failed"))

    # 4. 신뢰 표시
    trust_undo = trust.set_trust(worktree)
    undo.append(lambda: trust.remove_trust(worktree, trust_undo))

    # 5. 기록 폴더
    os.makedirs(staff_dir)
    undo.append(lambda: shutil.rmtree(staff_dir))
    created_at = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    with open(args.handoff_file, encoding="utf-8") as f:
        text = f.read()
    text = stafflib.fill_handoff(text, {
        "name": args.name, "created_at": created_at, "repo": top, "worktree": worktree,
        "branch": args.branch, "base_commit": base_commit, "manager": args.manager,
    })
    with open(handoff_path, "w", encoding="utf-8") as f:
        f.write(text)
    record = {
        "name": args.name, "repo": top, "worktree": worktree, "branch": args.branch,
        "base_commit": base_commit, "manager": args.manager, "staff_address": None,
        "space": None,
        "created_at": created_at, "status": "starting",
    }
    staff_json = os.path.join(staff_dir, "staff.json")
    _write_json(staff_json, record)

    # 6. Herdr 공간
    out = _launch(cmd)
    record["staff_address"] = out["terminal"]
    record["space"] = out.get("space")
    _write_json(staff_json, record)
    result["space"] = out.get("space")
    result["tab"] = out.get("tab")
    result["terminal"] = out["terminal"]
    return result


def _rollback(undo):
    """7. 한 일만 거꾸로 되돌린다. 실패는 경고로 모으고 원래 오류를 가리지 않는다."""
    warnings = []
    for step in reversed(undo):
        try:
            step()
        except StaffError as e:
            w = {"error": e.error}
            w.update(e.extra)
            warnings.append(w)
        except Exception as e:  # noqa: BLE001
            warnings.append({"error": "rollback_failed", "detail": repr(e)})
    return warnings


def main(argv: List[str]) -> int:
    undo = []
    try:
        _emit(spawn(_parse(argv), undo))
        return 0
    except StaffError as e:
        out = {"error": e.error}
        out.update(e.extra)
        code = e.code
    except Exception:  # noqa: BLE001
        out = {"error": "unexpected", "traceback": traceback.format_exc()}
        code = 4
    warnings = _rollback(undo)
    if warnings:
        out["warnings"] = warnings
    _emit(out)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
