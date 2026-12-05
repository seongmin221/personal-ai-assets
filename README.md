# personal-ai-assets

개인용 Claude Code 스킬을 모아 두는 저장소. 설치기가 없으므로 스킬 폴더를 `~/.claude/skills/` 에 심링크로 건다.

## 스킬

| 스킬 | 설명 |
|--|--|
| `spawn-staff` | Herdr 에서 현재 세션의 작업 하나를 새 git worktree 와 새 Claude 세션(직원)으로 떼어 내고, 원래 세션이 선택적으로 매니저가 되어 `hc send` 로 보고를 받는다 |

## 설치

저장소 루트에서:

```bash
ln -s "$PWD/skills/spawn-staff" ~/.claude/skills/spawn-staff
```

## 테스트

```bash
python3 -m unittest discover -s skills/spawn-staff/tests
```
