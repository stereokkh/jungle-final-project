# Git 사용 가이드

Git을 처음 써도 이 문서만 따라 하면 돼요. **명령어는 그대로 복사해서 쓰세요.**

규칙을 어기면 Git과 GitHub이 **자동으로 막고 이유를 알려줘요.** 그러니 겁먹지 말고, 막히면 메시지를 읽고 [4. 막혔을 때](#4-막혔을-때)를 보세요.

---

## 1. 처음 한 번만

### ① 초대 수락
메일로 온 GitHub 초대를 수락해요. 메일이 안 보이면 여기서 수락해요:
https://github.com/stereokkh/jungle-final-project/invitations

### ② Git에 내 이름 등록 (이미 했으면 건너뛰기)
```powershell
git config --global user.name "홍길동"
git config --global user.email "GitHub에 등록한 이메일"
```

### ③ 레포 내려받기
원하는 폴더에서 실행해요.
```powershell
git clone https://github.com/stereokkh/jungle-final-project.git
cd jungle-final-project
```

### ④ 팀 규칙 검사 켜기 (꼭 해야 해요)
Windows:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```
Mac:
```sh
sh scripts/setup.sh
```
`✅ Git 규칙 검사를 켰어요` 가 나오면 끝이에요.

---

## 2. 작업 하나 하는 순서

작업 하나 = 이슈 하나 = 브랜치 하나 = PR 하나예요. 매번 이 순서를 따라요.

### ① 이슈 만들기
GitHub 레포 → **Issues** → **New issue** → `기능 작업` 또는 `버그` 선택 → 내용 채우고 저장.
이슈 번호를 확인해요. (예: `#12`)

### ② 최신 dev 받기
```powershell
git switch dev
git pull
```

### ③ 내 브랜치 만들기
```powershell
git switch -c feat/#12-login
```
- 형식: `종류/#이슈번호-설명`
- 설명은 **영어 소문자, 숫자, `-`** 만 써요.

| 종류 | 언제 |
|---|---|
| `feat` | 새 기능 |
| `fix` | 버그 수정 |
| `refactor` | 동작은 같고 구조만 개선 |
| `docs` | 문서 |
| `chore` | 설정, 패키지 설치 |
| `test` | 테스트 |
| `style` | 포맷, 공백 |

### ④ 작업하고 커밋하기
```powershell
git add .
git commit -m "feat: 로그인 화면 추가 (#12)"
```
- 형식: `종류: 한 일 (#이슈번호)`
- 한 커밋에는 한 가지 일만 담아요. 커밋은 여러 번 해도 돼요.

### ⑤ GitHub에 올리기
```powershell
git push -u origin feat/#12-login
```
두 번째부터는 `git push` 만 하면 돼요.

### ⑥ PR 만들기
GitHub 레포에 들어가면 노란 띠에 **Compare & pull request** 버튼이 떠요. 눌러요.

1. **base: `dev`** 인지 확인해요. (기본값이 dev예요)
2. **제목**: `feat: 로그인 화면 추가 (#12)` 형식으로 써요.
3. **본문**: 자동으로 나오는 칸(무엇을 / 왜 / 확인 방법)을 채워요. 맨 아래 `closes #` 뒤에 이슈 번호를 써요. → `closes #12`
4. **Create pull request**

PR은 **300줄 이하**가 좋아요. 넘으면 경고가 떠요. 나눌 수 있으면 나눠요.

### ⑦ 자동 검사와 리뷰 기다리기
- PR 아래에 **pr-rules** 검사가 돌아요. ❌ 가 뜨면 **Details**를 눌러 빨간 메시지를 읽고 고쳐요. 제목·본문은 PR 화면에서 바로 고치면 자동으로 다시 검사해요.
- 리뷰어는 **자동으로 지정**돼요.

| 내 PR | 승인하는 사람 |
|---|---|
| 백엔드 | 다른 백엔드 1명 |
| 프론트 | 백엔드 1명 |
| 인프라 | 백엔드 1명 |
| 문서 | 아무나 1명 |

백엔드 한 명이 자리를 비울 때를 위해, 지금은 상균(@Kal-Moon)도 모든 PR을 승인할 수 있어요. (임시)

- 수정 요청이 오면 **같은 브랜치에서** 고치고 커밋 → `git push` 하면 PR에 자동으로 반영돼요.
- 새로 push하면 이전 승인은 풀려요. 다시 승인받아야 해요.
- 리뷰 댓글은 모두 **Resolve**해야 합칠 수 있어요.

### ⑧ 합치기
승인 1개 + 검사 ✅ 가 되면 **Squash and merge** 버튼을 눌러요. (다른 방식은 막혀 있어요)
합치면 브랜치는 GitHub에서 자동으로 지워져요.

### ⑨ 내 컴퓨터 정리
```powershell
git switch dev
git pull
git branch -d feat/#12-login
```
다음 작업은 다시 ①부터 시작해요.

---

## 3. 규칙 한눈에 보기

| 규칙 | 내용 | 누가 막나요 |
|---|---|---|
| 브랜치 | `main`(배포) / `dev`(통합) / 각자 작업 브랜치 | GitHub |
| main·dev 직접 수정 | 금지. 반드시 PR로 | 내 컴퓨터 + GitHub |
| 브랜치 이름 | `종류/#이슈번호-설명` | 내 컴퓨터 + GitHub |
| 커밋 메시지 | `종류: 한 일 (#이슈번호)` | 내 컴퓨터 |
| PR 제목 | 커밋 메시지와 같은 형식 (합치면 이게 dev에 남아요) | GitHub |
| PR 본문 | `closes #이슈번호` 필수 | GitHub |
| 리뷰 | 1명 승인, 담당자 자동 지정 | GitHub |
| 합치기 | dev에는 Squash merge만 | GitHub |
| PR 크기 | 300줄 이하 권장 | GitHub (경고만) |
| AI 코드 | 올린 사람이 설명할 수 있어야 함 | 리뷰어 |

---

## 4. 막혔을 때

### "'dev' 브랜치에서는 커밋할 수 없어요"
dev에서 작업을 시작해 버린 거예요. 고친 내용은 그대로 두고 브랜치만 만들면 돼요.
```powershell
git switch -c feat/#12-login
git commit -m "feat: 로그인 화면 추가 (#12)"
```

### "커밋 메시지 형식이 규칙과 달라요"
메시지만 고쳐서 다시 커밋해요.
```powershell
git commit -m "feat: 로그인 화면 추가 (#12)"
```

### "브랜치 이름이 규칙과 달라요"
브랜치 이름을 바꾸고 다시 push해요.
```powershell
git branch -m feat/#12-login
git push -u origin feat/#12-login
```

### 이미 dev에 커밋해 버렸어요
지금 상태로 브랜치를 만들고, dev는 GitHub 상태로 되돌려요.
```powershell
git switch -c feat/#12-login
git switch dev
git reset --hard origin/dev
git switch feat/#12-login
```
⚠️ `reset --hard` 는 dev에서만 쓰세요. 작업 브랜치에서 쓰면 작업이 사라져요.

### PR에 "This branch has conflicts" (충돌)
다른 사람이 같은 곳을 먼저 고친 거예요.
```powershell
git switch feat/#12-login
git pull origin dev
```
충돌난 파일을 열면 `<<<<<<<` 와 `>>>>>>>` 사이에 두 사람의 코드가 있어요. 남길 코드만 남기고 표시는 지운 뒤:
```powershell
git add .
git commit -m "fix: dev와 충돌 해결 (#12)"
git push
```
모르겠으면 그 부분을 고친 사람과 같이 보세요. 혼자 30분 넘게 막히면 팀 채널에 공유해요.

### pr-rules 검사가 ❌ 예요
PR 아래 **Details** → 빨간 줄을 읽어요. 대부분 셋 중 하나예요.
- 제목 형식이 틀림 → PR 제목 옆 **Edit**으로 고치기
- `closes #번호` 가 없음 → 본문 수정
- 브랜치 이름이 틀림 → 위 "브랜치 이름이 규칙과 달라요"처럼 새 이름으로 push하고 PR을 다시 만들기

### "Merge" 버튼이 회색이에요
아래 중 빠진 게 있어요: 승인 1개 / pr-rules ✅ / 리뷰 댓글 모두 Resolve.

---

## 5. 배포 (dev → main)

**매주 화요일 저녁**에 인프라 담당(@sikhesung)이 해요. 수요일 발표 당일에는 main을 건드리지 않아요. 급한 버그가 있으면 그때그때 해요.

1. GitHub → **Pull requests** → **New pull request**
2. **base: `main`** ← **compare: `dev`**
3. 제목: `release: 2주차 배포 (12/29)` 형식
4. 승인 1명 받고 **Create a merge commit** 으로 합쳐요. (main에는 이 방식만 열려 있어요)
5. 합치면 AWS 배포가 자동으로 시작돼요. **Actions** 탭에서 확인해요.
6. PM(@Kal-Moon)이 배포된 화면에서 핵심 기능이 되는지 확인해요.
