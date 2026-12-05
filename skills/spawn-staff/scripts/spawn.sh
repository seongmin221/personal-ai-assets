#!/usr/bin/env bash
# worktree·신뢰·기록 폴더·Herdr 공간을 만들고 실패 시 되돌린다. 종료 코드: 0 성공 / 1 경고 / 2 입력 오류 / 3 외부 명령 실패 / 4 예기치 못한 오류
set -uo pipefail
SELF_DIR="$(python3 -c 'import os,sys;print(os.path.dirname(os.path.realpath(sys.argv[1])))' "$0")"
exec python3 "$SELF_DIR/spawn.py" "$@"
