#!/usr/bin/env bash
# 이 저장소의 스킬을 Claude Code 전역 스킬 폴더(~/.claude/skills)에 심링크로 설치·갱신한다.
#
#   ./install.sh                     모든 스킬 (skills/ 아래 SKILL.md 가 있는 폴더)
#   ./install.sh --skills a,b        목록의 스킬만 (-s a -s b 처럼 반복해도 된다)
#   ./install.sh --list              설치할 수 있는 스킬 이름만 출력
#   ./install.sh --dry-run           바꿀 내용만 출력
#   ./install.sh --target <dir>      설치 위치 (기본: ~/.claude/skills)
#
# 이미 설치돼 있으면 갱신한다:
#   이 저장소를 가리키는 링크  → 그대로 (git pull 만으로 내용이 바뀐다)
#   다른 곳·끊긴 링크          → 이 저장소로 다시 건다
#   실제 폴더(복사본)          → <대상>.backup/<이름>-<시각> 으로 옮겨 두고 링크를 건다 (지우지 않는다.
#                                 스킬 폴더 밖에 두어 옛 복사본이 스킬로 다시 읽히지 않게 한다)
#
# 종료 코드: 0 성공 / 1 설치 중 실패 / 2 잘못된 인자·없는 스킬
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
SKILLS_DIR="$ROOT/skills"
TARGET="$HOME/.claude/skills"
REQUESTED=""
DRY_RUN=0
LIST=0

usage() {
  echo "usage: $0 [--skills a,b | -s a ...] [--dry-run] [--list] [--target <dir>]" >&2
}

while [ $# -gt 0 ]; do
  case "$1" in
    -s|--skills)
      [ $# -ge 2 ] || { usage; exit 2; }
      REQUESTED="$REQUESTED,$2"; shift 2 ;;
    --skills=*) REQUESTED="$REQUESTED,${1#--skills=}"; shift ;;
    --target)
      [ $# -ge 2 ] || { usage; exit 2; }
      TARGET="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --list) LIST=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

available() {
  local d
  for d in "$SKILLS_DIR"/*/; do
    [ -f "$d/SKILL.md" ] && basename "$d"
  done
}

ALL="$(available)"
if [ "$LIST" = 1 ]; then
  [ -n "$ALL" ] && echo "$ALL"
  exit 0
fi

# 설치할 목록: 기본은 전부. 지정하면 그 목록 (없는 이름이 하나라도 있으면 아무것도 설치하지 않는다).
if [ -z "$REQUESTED" ]; then
  SELECTED="$ALL"
else
  SELECTED=""
  missing=""
  names=()
  IFS=',' read -r -a names <<< "${REQUESTED#,}"
  # bash 3.2 는 set -u 에서 빈 배열을 "${names[@]}" 로 펼치면 unbound variable 로 죽는다.
  for n in ${names[@]+"${names[@]}"}; do
    n="${n#"${n%%[![:space:]]*}"}"; n="${n%"${n##*[![:space:]]}"}"   # 앞뒤 공백 제거
    [ -n "$n" ] || continue
    if printf '%s\n' "$ALL" | grep -qxF -- "$n"; then
      printf '%s\n' "$SELECTED" | grep -qxF -- "$n" || SELECTED="$SELECTED"$'\n'"$n"
    else
      missing="$missing $n"
    fi
  done
  if [ -n "$missing" ]; then
    echo "no such skill:$missing (available: $(echo $ALL))" >&2
    exit 2
  fi
  SELECTED="${SELECTED#$'\n'}"
  if [ -z "$SELECTED" ]; then
    echo "no skill names given to --skills" >&2
    usage
    exit 2
  fi
fi

if [ -z "$SELECTED" ]; then
  echo "no skills found in $SKILLS_DIR" >&2
  exit 2
fi

run() {
  if [ "$DRY_RUN" = 1 ]; then echo "  would run: $*"; else "$@"; fi
}

# 대상 폴더가 이 저장소의 skills 폴더 자체면(심링크 포함) 스킬 폴더를 백업으로 옮기고 자기 자신을 가리키는 링크를 만들게 된다.
if [ -d "$TARGET" ] && [ "$(cd "$TARGET" && pwd -P)" = "$SKILLS_DIR" ]; then
  echo "target $TARGET is this repo's skills folder; nothing to install" >&2
  exit 2
fi

[ -d "$TARGET" ] || run mkdir -p "$TARGET" || exit 1
BACKUP_DIR="${TARGET%/}.backup"

status=0
while IFS= read -r name; do
  src="$SKILLS_DIR/$name"
  dest="$TARGET/$name"
  if [ -L "$dest" ]; then
    if [ "$(readlink "$dest")" = "$src" ]; then
      echo "up to date: $name"
      continue
    fi
    old="$(readlink "$dest")"
    if run ln -sfn "$src" "$dest"; then
      echo "updated: $name (was -> $old)"
    else
      echo "failed: $name" >&2; status=1
    fi
  elif [ -e "$dest" ]; then
    backup="$BACKUP_DIR/$name-$(date +%Y%m%d%H%M%S)"
    if { [ -d "$BACKUP_DIR" ] || run mkdir -p "$BACKUP_DIR"; } \
        && [ ! -e "$backup" ] && run mv "$dest" "$backup" && run ln -s "$src" "$dest"; then
      echo "updated: $name (existing copy moved to backup $backup)"
    else
      echo "failed: $name" >&2; status=1
    fi
  else
    if run ln -s "$src" "$dest"; then
      echo "installed: $name"
    else
      echo "failed: $name" >&2; status=1
    fi
  fi
done <<< "$SELECTED"

exit $status
