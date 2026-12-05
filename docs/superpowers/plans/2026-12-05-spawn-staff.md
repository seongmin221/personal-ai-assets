# spawn-staff Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A global Claude Code skill `spawn-staff` that writes a handoff, creates a git worktree, and starts a new Claude session in a new Herdr space — optionally as "staff" reporting to the original "manager" session over `hc send`.

**Architecture:** `SKILL.md` holds the judgment parts (target repo, branch name by project convention, handoff content, manager/staff rules). One script, `scripts/spawn.sh` → `spawn.py`, does the mechanical part deterministically: validate → `git worktree add` → trust entry in `~/.claude.json` → staff record folder → `herdr-app do space.new`, rolling back on failure. Pure helpers live in `stafflib.py`, the `~/.claude.json` edit in `trust.py`.

**Tech Stack:** Python 3.9 standard library only (`unittest` for tests), bash wrapper, git, Herdr CLIs (`herdr-app`, `hc`).

**Spec:** `docs/superpowers/specs/2026-12-05-spawn-staff-design.md` (Korean). Read it before any task.

## Global Constraints

- Repo root: `/Users/user/Desktop/work/ai/personal-ai-assets`. Skill lives in `skills/spawn-staff/`. Install = symlink `~/.claude/skills/spawn-staff` → that folder.
- Python 3.9.6 is the system python: no `match` statements, no `X | Y` type unions at runtime (use `Optional`), no third-party modules.
- Script exit codes: 0 success, 1 warning, 2 input error, 3 external command failed, 4 unexpected error. stdout is always one JSON object; code 3 includes `cmd` and `stderr`; code 4 includes `traceback`.
- Staff name: `^[a-z0-9_-]{1,32}$` (Herdr terminal name rule).
- Worktree path: `<root>/<repo name>/<slug(branch)>`, root = `worktrees.directory` from `~/.config/herdr-app/settings.json`, default `~/.herdr/worktrees`; must be absolute or start with `~/`.
- Staff record folder: `~/.claude/staff/<name>/` with `HANDOFF.md` and `staff.json` `{name, repo, worktree, branch, base_commit, manager, staff_address, created_at, status}`; `status` starts `"starting"`.
- Space launch exactly: `herdr-app do space.new --folder <worktree> --tab <name> --argv '["claude","--dangerously-skip-permissions"]' --task "<first message>" --focus false`. No `--name`.
- Trust: set `projects[<abs worktree>].hasTrustDialogAccepted = true` in `~/.claude.json`; touch no other key; atomic write (temp file in same dir + `os.replace`); re-read immediately before writing.
- Every path derived from `~` must use `os.path.expanduser("~")` at call time, so tests can set `HOME`. The `herdr-app` executable is taken from env `SPAWN_STAFF_HERDR_APP` (default `herdr-app`) so tests can substitute a fake.
- Commits are local only. Never push.

## Review Focus

1. Branch names with `/` or non-ASCII (e.g. `feature/로그인-수정`) → slug keeps letters/digits of any script, turns `/` into `-`; symbol-only names get `branch-<fnv1a hex>`. Pinned in Task 1.
2. Branch already checked out in another worktree → `git worktree add` fails → exit 3, and the existing branch is NOT deleted, nothing else left behind. Pinned in Task 3.
3. `~/.claude.json` missing → created with only `projects`; invalid JSON → exit 2 `claude_json_invalid`, file untouched (never clobber the user's config). Pinned in Task 2.
4. `herdr-app` prints `{"error": ...}` or exits non-zero → exit 3; worktree removed, *newly created* branch deleted, staff folder deleted, trust entry removed. Pinned in Task 3.
5. `--repo` pointing at a subfolder or at a linked worktree → repo name resolves to the main checkout's folder name (via `git rev-parse --git-common-dir`), and the worktree branches from that path's HEAD. Pinned in Task 1/3.

---

### Task 1: Pure helpers (`stafflib.py`)

**Files:**
- Create: `skills/spawn-staff/scripts/stafflib.py`
- Test: `skills/spawn-staff/tests/test_stafflib.py`

**Interfaces:**
- Produces:
  - `class StaffError(Exception)` with `(error: str, code: int = 2, **extra)`; attrs `error`, `code`, `extra` (same shape as handoff-to's `HandoffError`).
  - `validate_name(name: str) -> None` (raises `StaffError("name_invalid")`)
  - `validate_manager(addr: str | None) -> None` — accepts `None` or `^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)?$`, else `StaffError("manager_invalid")`
  - `slug(branch: str) -> str`
  - `worktrees_root(settings_path: str) -> str` (absolute; raises `StaffError("bad_settings")`)
  - `repo_info(repo: str) -> dict` → `{"top": <abs path of the given checkout's toplevel>, "name": <main repo folder name>, "head": <sha>, "dirty": bool}`; raises `StaffError("not_git_repo")`
  - `first_message(name: str, handoff_path: str, manager: str | None) -> str`
  - `fill_handoff(text: str, fields: dict) -> str`

- [ ] **Step 1: Write failing tests** in `test_stafflib.py` (insert `../scripts` into `sys.path`):
  - `test_validate_name`: `"fix-login"`, `"a"`, `"a_b-1"` pass; `""`, `"A"`, `"x"*33`, `"a/b"`, `"한"` raise with `.error == "name_invalid"`.
  - `test_validate_manager`: `None`, `"t2"`, `"vps/t7"` pass; `"t2; rm"`, `""` raise `manager_invalid`.
  - `test_slug`: `slug("feature/ABC-1-x") == "feature-ABC-1-x"`; `slug("feature/로그인-수정") == "feature-로그인-수정"`; `slug("--a--") == "a"`; `slug("///").startswith("branch-")` and `len == 15`; `slug("///") != slug("!!!")`.
  - `test_worktrees_root`: missing settings file → `<HOME>/.herdr/worktrees`; `{"worktrees":{"directory":"~/wt"}}` → `<HOME>/wt`; `"/abs/wt"` → `"/abs/wt"`; `"rel/wt"` and `""` raise `bad_settings`; invalid JSON raises `bad_settings`. (Set `os.environ["HOME"]` to a temp dir in setUp, restore in tearDown.)
  - `test_repo_info`: temp repo `proj` with one commit → `name == "proj"`, `dirty is False`; write an untracked file → `dirty is True`; called on `proj/sub` → `top` is `proj`; on a linked worktree `other/` of `proj` → `name == "proj"`, `top` is `other`; on a non-repo temp dir → raises `not_git_repo`.
  - `test_first_message`: with manager `"t2"` contains `'You are staff "fix-login"'`, the handoff path, `"delete the HANDOFF.md"`, and `'hc send t2'`; with `None` contains no `"hc send"`.
  - `test_fill_handoff`: input with frontmatter `worktree: ?` and no `base_commit` key → output frontmatter has `worktree: /w`, `base_commit: abc`, body unchanged; input without frontmatter → output starts with `---\n` block containing all fields followed by original text.

- [ ] **Step 2: Run** `cd /Users/user/Desktop/work/ai/personal-ai-assets && python3 -m unittest discover -s skills/spawn-staff/tests -v` — Expected: FAIL (`ModuleNotFoundError: stafflib`).

- [ ] **Step 3: Implement `stafflib.py`.**
  - `slug`: Python 3.9 `re` has no `\p{L}`; NFC-normalize, then keep a char if `unicodedata.category(c)[0] in "LMN"` or `c in "._-"`, else it starts a run replaced by one `-`; strip leading/trailing `-`. Empty → FNV-1a 32-bit over code points (`h = 2166136261; h = ((h ^ cp) * 16777619) & 0xFFFFFFFF`), `f"branch-{h:08x}"` — matches Herdr's `mods/worktree/main.js` `slug()`.
  - `repo_info`: `git -C <repo> rev-parse --show-toplevel`, `--path-format=absolute --git-common-dir` (name = basename of its parent if it ends in `.git`, else basename of the common dir minus `.git`, `.bare` → parent's name), `rev-parse HEAD`, `status --porcelain` non-empty → dirty.
  - `first_message` text (English, three lines, spec "직원 세션"): `You are staff "<name>" started by spawn-staff. Read <handoff_path> and the "직원 규칙" section of the spawn-staff skill (~/.claude/skills/spawn-staff/SKILL.md), delete the HANDOFF.md, then follow "재개 시 첫 행동".` + if manager: `\nManager: <m> (report with: hc send <m> "...").`
  - `fill_handoff`: replace or append `key: value` lines inside the leading `---` block, one per field, in field order for appended keys; `None` renders as `null`.

- [ ] **Step 4: Run tests** — Expected: all `test_stafflib` PASS.

- [ ] **Step 5: Commit**
```bash
git add skills/spawn-staff/scripts/stafflib.py skills/spawn-staff/tests/test_stafflib.py
git commit -m "feat(spawn-staff): 이름·슬러그·저장소 정보 등 순수 함수"
```

### Task 2: Trust entry in `~/.claude.json` (`trust.py`)

**Files:**
- Create: `skills/spawn-staff/scripts/trust.py`
- Test: `skills/spawn-staff/tests/test_trust.py`

**Interfaces:**
- Consumes: `StaffError` from Task 1.
- Produces: `claude_json_path() -> str` (`<HOME>/.claude.json`); `set_trust(path: str) -> dict` returning the undo record `{"created": bool, "previous": Optional[bool]}`; `remove_trust(path: str, undo: dict) -> None` — deletes the entry if `created`, else restores `hasTrustDialogAccepted` to `previous` (removing the key if `previous` is None).

- [ ] **Step 1: Write failing tests** (temp `HOME`):
  - `test_creates_file_when_missing`: no file → after `set_trust("/w")` file is `{"projects": {"/w": {"hasTrustDialogAccepted": true}}}`; undo `== {"created": True, "previous": None}`.
  - `test_keeps_other_keys`: file `{"numStartups": 5, "projects": {"/x": {"a": 1}}}` → after, `numStartups == 5`, `/x` unchanged, `/w` trusted.
  - `test_existing_entry`: `/w` exists with `{"hasTrustDialogAccepted": false, "lastCost": 1}` → after, flag true, `lastCost == 1`, undo `{"created": False, "previous": False}`; `remove_trust` restores flag `False` and keeps `lastCost`.
  - `test_remove_created`: `remove_trust("/w", {"created": True, "previous": None})` deletes `/w` only.
  - `test_invalid_json_untouched`: file content `"{oops"` → raises `StaffError` with `.error == "claude_json_invalid"`; file bytes unchanged.
  - `test_atomic_no_temp_left`: after `set_trust`, the directory contains no leftover temp files.

- [ ] **Step 2: Run tests** — Expected: FAIL (`ModuleNotFoundError: trust`).

- [ ] **Step 3: Implement `trust.py`**: read → modify → `tempfile.NamedTemporaryFile(dir=<same dir>, delete=False)` write with `json.dump(..., indent=2, ensure_ascii=False)` → `os.replace`; keep the original file mode. Read the file again right before writing (the spec: running Claude sessions write it too).

- [ ] **Step 4: Run tests** — Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git add skills/spawn-staff/scripts/trust.py skills/spawn-staff/tests/test_trust.py
git commit -m "feat(spawn-staff): 새 worktree 를 Claude 신뢰 폴더로 등록·해제"
```

### Task 3: The `spawn` script (orchestration + rollback)

**Files:**
- Create: `skills/spawn-staff/scripts/spawn.py`, `skills/spawn-staff/scripts/spawn.sh` (mode 755)
- Test: `skills/spawn-staff/tests/test_spawn.py`

**Interfaces:**
- Consumes: everything from Tasks 1–2.
- Produces (CLI, used by SKILL.md):
  `spawn.sh --repo <path> --name <name> --branch <branch> --handoff-file <file> [--manager <addr>] [--dry-run]`
  stdout JSON on success: `{"name","repo","worktree","branch","base_commit","staff_dir","pane","terminal","created_branch": bool, "dirty": bool}`; with `--dry-run` the same keys minus `pane`/`terminal` plus `"argv": [<herdr-app argv list>]`, and nothing is created.
  Errors (code 2): `name_invalid`, `manager_invalid`, `not_git_repo`, `handoff_missing`, `name_taken`, `worktree_exists`, `bad_settings`, `claude_json_invalid`. Code 3: `git_failed`, `herdr_failed` (with `cmd`, `stderr`).

- [ ] **Step 1: Write failing tests** in `test_spawn.py`. Run `spawn.sh` via `subprocess` with env `HOME=<tmp>`, `SPAWN_STAFF_HERDR_APP=<tmp>/fake-herdr-app`. The fake is a bash script written in setUp that appends its argv (one per line) to `<tmp>/herdr.log` and prints `$FAKE_HERDR_OUT` (default `{"pane":"p1","terminal":"t9"}`) and exits `$FAKE_HERDR_CODE` (default 0). Temp repo `proj` with one commit. Handoff file has frontmatter `name: x` and body `## 목표\nhi`.
  - `test_dry_run_creates_nothing`: code 0; JSON `worktree == <HOME>/.herdr/worktrees/proj/feature-a`; `argv` contains `"--focus"`, `"false"`, `'["claude","--dangerously-skip-permissions"]'`, no `"--name"`; no worktree dir, no `~/.claude/staff/a`, no `~/.claude.json`, no `herdr.log`.
  - `test_success`: branch `feature/a`, manager `t2` → code 0; worktree exists on branch `feature/a`; `created_branch` True; `~/.claude/staff/a/HANDOFF.md` frontmatter has `worktree:`, `branch: feature/a`, `base_commit: <proj HEAD>`, `manager: t2`; `staff.json` has `staff_address == "t9"`, `status == "starting"`; `~/.claude.json` trusts the worktree; `herdr.log` contains `--tab`, `a`, and a `--task` value containing `hc send t2`.
  - `test_existing_branch_checked_out`: create branch `b` in `proj`, then run with `--branch b` → code 0, `created_branch` False.
  - `test_branch_in_use_rolls_back` (Review Focus 2): branch `main`/current branch of `proj` → code 3 `git_failed`; branch still exists; no staff dir; no trust entry; no `herdr.log`.
  - `test_herdr_failure_rolls_back` (Review Focus 4): `FAKE_HERDR_OUT='{"error":"boom"}'`, `FAKE_HERDR_CODE=1` → code 3 `herdr_failed`; worktree dir gone and absent from `git worktree list`; branch `feature/a` deleted; staff dir gone; `~/.claude.json` has no entry for the worktree. Repeat with exit 0 but `{"error":"boom"}` → same result.
  - `test_name_taken`: pre-create `~/.claude/staff/a` → code 2 `name_taken`, nothing created.
  - `test_worktree_exists`: pre-create the worktree path → code 2 `worktree_exists`.
  - `test_invalid_claude_json` (Review Focus 3): `~/.claude.json` = `{oops` → code 2 `claude_json_invalid`; worktree rolled back; branch deleted; file untouched.
  - `test_repo_subdir` (Review Focus 5): `--repo proj/sub` → worktree under `.../proj/...`.
  - `test_dirty_reported`: untracked file in `proj` → code 0 and `dirty` True (the skill, not the script, asks the user).
  - `test_missing_handoff`: nonexistent `--handoff-file` → code 2 `handoff_missing`.

- [ ] **Step 2: Run tests** — Expected: FAIL (script missing).

- [ ] **Step 3: Implement `spawn.sh`** — same 3-line pattern as `personal-ai/skills/handoff-to/scripts/write.sh` (`exec python3 "$SELF_DIR/spawn.py" "$@"`, header comment lists exit codes).

- [ ] **Step 4: Implement `spawn.py`** `main(argv: list[str]) -> int` with `argparse`; order and rollback exactly as the spec "스크립트" section steps 1–7:
  validate (name, manager, handoff file, `repo_info`, staff dir absent, `worktrees_root`, worktree path absent) → if `--dry-run` print and return 0 → `git worktree add` (`show-ref --verify --quiet refs/heads/<branch>` decides `add <path> <branch>` vs `add -b <branch> <path> HEAD`, run with `-C <top>`) → `set_trust` → write staff dir (`fill_handoff` with `name, created_at` (local ISO8601 with offset), `repo, worktree, branch, base_commit, manager`) and `staff.json` → run herdr-app; parse stdout JSON; failure if exit ≠ 0 or JSON has `error` or lacks `terminal` → on success write `staff_address` and print result.
  Rollback runs undo actions in reverse for whatever was done: `remove_trust`, `shutil.rmtree(staff_dir)`, `git worktree remove --force <path>`, `git branch -D <branch>` only if `created_branch`. A failing undo step is added to `warnings` in the error JSON, never masks the original error. Uncaught exceptions → code 4 with `traceback`.

- [ ] **Step 5: Run all tests** — `python3 -m unittest discover -s skills/spawn-staff/tests -v` — Expected: all PASS.

- [ ] **Step 6: Commit**
```bash
git add skills/spawn-staff/scripts/spawn.py skills/spawn-staff/scripts/spawn.sh skills/spawn-staff/tests/test_spawn.py
git commit -m "feat(spawn-staff): worktree·신뢰·기록·Herdr 공간을 만들고 실패 시 되돌리는 spawn 스크립트"
```

### Task 4: `SKILL.md`, README, install, live check

**Files:**
- Create: `skills/spawn-staff/SKILL.md`, `README.md` (repo root)
- Create (outside repo): symlink `~/.claude/skills/spawn-staff`

**Interfaces:**
- Consumes: the `spawn.sh` CLI and JSON from Task 3.

- [ ] **Step 1: Write `SKILL.md`** in Korean, matching handoff-to's style (frontmatter `name: spawn-staff`, `description:` with trigger phrases such as "직원 만들어줘", "spawn-staff", "이 작업을 새 세션/worktree 로 떼어 줘"). Sections, content taken from the spec:
  - `## 절차 (원래 세션)` — spec "원래 세션" steps 1–7, including: target resolution (path / `herdr-app ls` space name / cwd); dirty notice folded into the preview; branch name from project convention with `staff/<name>` fallback and stated reason; preview of name, branch, worktree path (from `--dry-run`), full HANDOFF.md; nothing created before "이대로 시작할까요?" approval; run `spawn.sh`; on exit 3 show `cmd`/`stderr`; report space/worktree/branch. Script path resolved via realpath of this SKILL.md, like handoff-from.
  - `## 인수인계 문서 형식` — the template and three bullets from the spec.
  - `## 직원 규칙` — spec bullets verbatim in meaning, including: read then `rm` HANDOFF.md before `started`; message formats `started`/`DECISION`/`BLOCKED`/`DONE` with `[staff <name> @ $HC_TERMINAL_ID]` prefix; commit only on the worktree branch per project convention; **no push, no PR, no edits outside the worktree, no starting agents** (stated as hard rules since permissions are bypassed); user's direct words beat the manager; if `hc send` fails, ask the user in its own session; after summarization, re-read this section and `~/.claude/staff/<name>/staff.json`. Non-manager variant.
  - `## 매니저 규칙` — spec bullets, plus: on `started` set `status: working` in staff.json; if no `started` within ~2 minutes of spawn, `hc read <staff_address>` and tell the user; on `DONE` verify `git -C <worktree> status`, `git log <base_commit>..`, and `git ls-remote --heads origin <branch>` is empty before summarizing and asking the user about merge/push/PR; staff status via `staff.json` + `hc get`.
  - `## 종료 코드` table and `## 하지 않는 것` list (no push/merge without approval, no worktree deletion, no remote machines).
- [ ] **Step 2: Write `README.md`**: one-paragraph repo purpose, skill table (`spawn-staff` — one line), install: `ln -s "$PWD/skills/spawn-staff" ~/.claude/skills/spawn-staff`, test command.
- [ ] **Step 3: Install** — `ln -s /Users/user/Desktop/work/ai/personal-ai-assets/skills/spawn-staff ~/.claude/skills/spawn-staff`; verify `ls -l ~/.claude/skills/spawn-staff/SKILL.md` resolves.
- [ ] **Step 4: Live check (needs the user's go-ahead; it opens a real Herdr space).** In a throwaway repo (`git init` in the scratchpad with one commit), run `spawn.sh` with `--manager $HC_TERMINAL_ID` and a tiny handoff ("목표: README 에 한 줄 추가 후 DONE 보고"). Expected: a new space appears without focus change; the staff appears in the Agents tab; a `started` message arrives here; HANDOFF.md is deleted; then a `DONE` message. Record what happened, especially whether any startup dialog (bypass-permissions warning) blocked the first message — if it did, report to the user and add the needed handling to SKILL.md. Afterwards, with the user's OK, close the space and remove the throwaway worktree.
- [ ] **Step 5: Commit**
```bash
git add skills/spawn-staff/SKILL.md README.md docs/
git commit -m "feat(spawn-staff): SKILL.md, README, 설계·계획 문서"
```
