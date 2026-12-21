---
type: Guide
title: 대시보드
description: build-dashboard.py 실행법, 옵션, 읽어 가는 파일, 링크가 열리는 방식과 문제 해결.
generated: { by: claude-code/claude-fable-5-1, at: 2026-09-08T00:30:00Z }
updated: { by: claude, at: 2026-12-21T05:00:00Z }
---

# 대시보드

`build-dashboard.py`는 이 폴더를 훑어 `dashboard.html` 한 파일을 만들고, `applications/index.md`의 보드도 함께 갱신합니다.
Python 표준 라이브러리만 쓰므로 설치할 것이 없습니다. **Python 3.8 이상**이면 됩니다.

## 실행

폴더 안에서 터미널을 열고:

```bash
python3 build-dashboard.py
```

Windows에서는 `py build-dashboard.py` 또는 `python build-dashboard.py`.

`dashboard.html`을 브라우저로 엽니다. 정적 HTML이라 브라우저가 폴더를 스스로 읽지 못합니다.
**만든 시점의 스냅샷**이므로 문서를 바꾼 뒤에는 다시 실행해야 합니다.
`dashboard.html`은 생성물이라 `.gitignore`에 들어 있습니다. 각자 만들어서 씁니다.
저장소에는 가상의 샘플(`me/experiences/_sample-*.md` 4개, `applications/_sample-*/` 5건)이 들어 있어, 처음 실행해도 지원 현황과 경험 원자 카드가 채워집니다.
샘플은 "샘플" 표시가 붙고, 결과 깔때기와 `applications/index.md` 보드에는 들어가지 않습니다. 그래서 처음에는 깔때기가 0으로 보입니다. 지우는 법은 [시작 가이드](/docs/getting-started.md) 「샘플 지우기」에 있습니다.

사용법만 보려면 `python3 build-dashboard.py --help`(또는 `-h`). 이때는 빌드하지 않습니다.

## 보여주는 것

- **요약** — 진행 중인 지원, 가장 가까운 일정, 결과 깔때기(지원 → 서류 → 필기·과제 → 면접), 경험 원자 수, 미완성 문서 수. 미완성 문서는 `me/` 안에서 프론트매터에 `status: draft`가 남은 문서입니다. 템플릿에는 처음부터 이 표시가 있으니, 문서를 다 채우면 이 줄을 지우세요
- **지원 현황** — 회사별 단계 · 다음 일정(D-day) · 다음 할 일. 제출 전에는 서류 마감, 제출 뒤에는 다음 전형 일정을 보여줍니다. 단계 칩, 일정 프리셋, 회사명 검색으로 거를 수 있습니다
- **경험 원자** — 쓰인 지원 건 수 순. 태그 필터(OR)와 페이지네이션. 카드의 "사용" 숫자는 아래 두 경로의 지원 건을 합친 수입니다
  - **매핑** — `strategy.md` 매핑표의 `대응 경험` 칸에 링크가 걸린 지원 건
  - **문서 사용** — 그 밖의 문서(자소서 · 면접 등) 본문에 링크가 걸린 지원 건
- **경험 × 지원 건 표** — 경험을 행, 지원 건을 열로 놓고 칸마다 매핑 / 사용 / 둘 다 / 없음을 색으로 보여줍니다. 열 머리에는 서류 결과(통과 · 탈락 · 진행·미정)가 붙습니다. 어느 경험이 어느 지원 건에서 통했는지, 한 번도 안 쓰인 경험이 무엇인지 봅니다
- **지원 건별 요구사항과 빈칸** — 지원 건마다 `strategy.md`에서 읽은 요구사항 수와 대응 경험이 없는 빈칸 수. 매핑표를 못 읽은 지원 건은 "표를 못 읽음"으로 표시합니다
- **기술별 증명 경험 수** — `me/skills.md`의 기술마다 증명하는 경험이 몇 개인지. 0~1개인 기술은 강조해 보여줍니다
- **바로가기** — 자주 여는 문서

### `applications/index.md` 자동 블록

`applications/index.md`에서 `<!-- AUTO:키 -->`와 `<!-- /AUTO:키 -->` 사이만 다시 씁니다. 그 밖의 내용(「지원별 상세 메모」 등)은 건드리지 않습니다.

| 블록 | 내용 |
|---|---|
| `pipeline` | 진행 중 → 종료 순의 지원 건 표 |
| `week` | 7일 안의 일정, 그다음 주, 날짜 미정, 날짜가 지났는데 `meta.md`가 그대로인 건 |
| `skipped` | `stage: 지원안함`인 건, 결정일(`result_at`), `reason` |
| `results` | 누적 결과 깔때기 (`passed` · `skip` · `exit_stage`로 계산) |

표시가 없는 블록은 건너뛰고 경고만 냅니다. 블록 안을 손으로 고치면 다음 빌드 때 사라집니다. `_sample` 지원 건은 보드에 넣지 않습니다.

문서 제목을 누르면 원본 마크다운이 열립니다. 어디서 열리는지는 아래 "링크가 열리는 방식"을 보세요.

## 읽어 가는 파일

| 읽는 파일 | 쓰이는 곳 |
|---|---|
| `me/experiences/*.md`의 프론트매터 | 경험 원자 카드 (`title`, `description`, `tags`) |
| `applications/*/meta.md`의 프론트매터 | 지원 현황 표와 보드 (`company`, `role`, `track`, `stage`, `stage_note`, `priority`, `deadline`, `applied_at`, `next_event`, `next_event_at`, `next_action`, `passed`, `skip`, `exit_stage`, `result_at`, `reason`). 칸 설명은 `applications/_template/meta.md` |
| `applications/*/strategy.md`의 매핑표, `applications/*/**.md` 본문의 `[[링크]]`, `me/skills.md`의 표 | 경험 × 지원 건 표, 요구사항 · 빈칸 수, 기술별 증명 경험 수, 경험 카드의 "사용" 숫자. 내부에서 `build-graph.py`가 읽어 메모리로 넘기며 `graph.json`을 쓰지는 않습니다. 읽는 규칙은 [폴더 구조](/docs/structure.md) 「문서가 그래프로 읽히는 방식」 |

- `_template`으로 시작하는 파일 · 폴더는 세지 않습니다. 복제해서 생긴 `_template copy`, `_template 복사본`도 마찬가지이니, 복사한 뒤 이름을 회사 폴더 규칙대로 바꾸세요. `_sample`로 시작하면 "샘플" 표시가 붙습니다.
- 날짜 칸은 `YYYY-MM-DD` 또는 `YYYY-MM-DD HH:MM` 형식이어야 D-day가 계산됩니다. 읽지 못하면 경고가 납니다.
- `stage`는 `관심 / 서류작성 / 지원완료 / 필기·과제 / 면접 / 결과대기 / 합격 / 불합격 / 지원안함` 중 하나여야 합니다. 예전 이름이나 다른 표기(`코테·과제`, `서류제출`, `최종대기` 등)도 경고 없이 받습니다. 목록에 없는 값은 `관심`으로 표시하고 빌드 시 경고가 납니다. 세부 단계는 `stage_note`에 적으면 단계 옆에 표시됩니다.
- `passed` · `skip`은 `[서류, 코딩테스트]`처럼 적습니다. 이름에 "서류"가 들어가면 서류, "면접"이 들어가면 면접, 그 밖(코딩테스트 · 인적성 · 과제 · PT …)은 필기·과제로 묶어 셉니다.
- 빌드할 때 이런 것도 경고합니다: 불합격인데 `exit_stage`가 없음, 지원안함인데 `reason`이 없음, 제출 이후 단계인데 `applied_at`이 없음. 경고는 대시보드 위쪽에도 뜹니다.
- 지원안함인 건은 `result_at`을 결정일로 보여줍니다. 비워 두면 결정일이 `—`로 나옵니다.
- `track`은 자유 텍스트입니다. 표시와 검색에만 쓰입니다.
- `tags`는 한 줄(`tags: [백엔드, 협업]`)과 여러 줄(Obsidian 속성 편집기가 저장하는 형식) 둘 다 읽습니다.
- 경험 사용은 파일 이름이 아니라 `[[/me/experiences/파일명]]` 링크로 셉니다. 코드 블록 · 인라인 코드 안의 링크와 `[[확인필요: …]]` 같은 자리표시는 세지 않습니다.
- 새 구역이 채워지려면 `strategy.md` 매핑표에 `대응 경험` 열과 경험 링크가 있어야 하고, 기술 구역은 `me/skills.md` 표에 `증명 경험` 열이 있어야 합니다. 비어 있으면 각 구역이 채우는 방법을 안내하는 빈 상태로 나옵니다. 처음 받은 `me/skills.md`는 빈 표라서 기술 구역이 빈 상태로 보이는 것이 정상입니다.

## 옵션

| 옵션 | 설명 |
|---|---|
| `--links obsidian` | 기본값. 문서 링크가 Obsidian 보관함에서 열립니다 |
| `--links vscode` | VS Code에서 열립니다 |
| `--links file` | `file://` 링크. 브라우저가 마크다운을 글자 그대로 보여주거나 내려받습니다 |
| `--vault NAME` | Obsidian 보관함 이름 (기본값: 이 폴더 이름) |
| `--page-size N` | 경험 원자 카드 한 페이지 개수 (기본 9) |
| `--base PATH` | 링크에 쓸 절대경로 기준. 다른 컴퓨터에서 만들어 옮길 때만 |
| `--root PATH` | 읽을 번들 폴더 (기본값: 스크립트가 있는 폴더) |
| `--out PATH` | 만들 HTML 경로 (기본값: `<root>/dashboard.html`). 주면 `applications/index.md`도 쓰지 않습니다 |
| `--no-board` | `applications/index.md`를 갱신하지 않습니다 |

예: `python3 build-dashboard.py --links vscode --page-size 12`

다른 폴더를 읽기만 하고 그 안은 건드리지 않으려면 `python3 build-dashboard.py --root 읽을폴더 --out 만들경로.html --no-board`.

## 링크가 열리는 방식

대시보드의 "문서 열기" 링크는 **기본적으로 Obsidian을 가정**합니다.
Obsidian이 설치되어 있고, 이 폴더를 보관함으로 한 번 이상 열어 두어야 링크가 동작합니다.

- 보관함 이름은 **폴더 이름과 같아야** 합니다. 다르면 `--vault 보관함이름`으로 지정하세요.
- macOS는 한글 폴더명을 내부적으로 다르게 저장하는데(자모 분리), 스크립트가 알아서 맞춥니다. Windows · Linux에서는 그대로 둡니다.
- Obsidian을 쓰지 않는다면 `--links vscode`(VS Code 사용자) 또는 `--links file`을 쓰세요.

## 문제 해결

**링크를 눌러도 아무 일이 없다**
Obsidian이 설치되어 있지 않거나, 이 폴더를 보관함으로 연 적이 없는 경우입니다. Obsidian에서 폴더를 한 번 열거나 `--links vscode`로 다시 만드세요.

**Obsidian이 "Unable to find a vault"라고 한다**
보관함 이름이 폴더 이름과 다릅니다. Obsidian 왼쪽 아래 보관함 이름을 확인하고 `--vault 그이름`을 붙이세요.

**태그가 카드에 안 보인다**
경험 파일 맨 위 프론트매터의 `tags`를 확인하세요. `tags: [a, b]` 또는 아래 형식 둘 다 됩니다.
```yaml
tags:
  - 백엔드
  - 협업
```

**경험 원자가 전부 "0개 지원 건"이다**
회사 폴더의 `strategy.md`나 `cover-letter.md`에 경험으로 가는 링크가 없어서입니다. 파일 이름만 적으면 세지 않습니다. 매핑표에 `[[/me/experiences/파일이름]]`처럼 링크를 거세요. 오타 난 링크는 `python3 check-repo.py`가 끊긴 링크로 알려 줍니다.

**새 구역이 "표를 못 읽음" 또는 빈 상태로 나온다**
`strategy.md` 표 헤더에 `대응 경험`이 들어 있는지 확인하세요. 기술 구역은 `me/skills.md` 표의 `증명 경험`(또는 `근거 경험`) 열을 봅니다.

**빌드할 때 ⚠ 경고가 뜬다**
경고 문장이 고칠 칸을 알려줍니다. 단계 이름이 목록에 없으면 위 9개 중 하나로 고치고, 세부 단계는 `stage_note`에 옮기세요.

**마감이나 일정이 D-day로 안 나온다**
날짜 칸이 `YYYY-MM-DD` 형식인지 확인하세요. 제출 뒤에는 `deadline`이 아니라 `next_event_at`이 보입니다.

**`applications/index.md`가 바뀌지 않는다**
`<!-- AUTO:pipeline -->` 같은 표시가 지워졌을 수 있습니다. 템플릿 저장소의 `applications/index.md`에서 표시 줄을 다시 가져오세요.

**`python3: command not found` / `'py'은(는) 내부 또는 외부 명령이 아닙니다`**
Python이 없거나 PATH에 없습니다. [시작 가이드](/docs/getting-started.md)의 "Python 확인"을 보세요.
