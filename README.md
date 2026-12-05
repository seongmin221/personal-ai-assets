# personal-ai-assets

개인용 Claude Code 스킬을 모아 두는 저장소. `install.sh` 가 스킬 폴더를 `~/.claude/skills/` 에 심링크로 건다.

## 스킬

| 스킬 | 설명 |
|--|--|
| `spawn-staff` | Herdr 에서 현재 세션의 작업 하나를 새 git worktree 와 새 Claude 세션(직원)으로 떼어 내고, 원래 세션이 선택적으로 매니저가 되어 `hc send` 로 보고를 받는다 |

## 설치

```bash
./install.sh                    # 모든 스킬 설치·갱신
./install.sh --skills a,b       # 목록의 스킬만 (-s a -s b 도 된다)
./install.sh --list             # 설치할 수 있는 스킬
./install.sh --dry-run          # 바꿀 내용만 출력
```

- 이미 이 저장소를 가리키는 링크면 그대로 둔다. 스킬 내용은 `git pull` 만으로 바뀐다.
- 다른 곳을 가리키거나 끊긴 링크는 이 저장소로 다시 건다.
- 같은 이름의 실제 폴더(복사본)가 있으면 `~/.claude/skills.backup/<이름>-<시각>` 으로 옮겨 두고 링크를 건다. 지우지 않는다. 스킬 폴더 밖에 두므로 옛 복사본이 스킬로 다시 읽히지 않는다.
- 저장소 폴더를 옮겼으면 다시 실행하면 된다.

## 테스트

```bash
python3 -m unittest discover -s skills/spawn-staff/tests
python3 -m unittest tests.test_install
```
