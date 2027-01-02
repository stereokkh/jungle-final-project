# E2E 테스트

이 폴더는 오디비아 화면을 실제 브라우저(Chromium)로 열어 사용자의 흐름을 처음부터 끝까지 확인하는 E2E 테스트를 담습니다. 도구는 팀 기술 스택 초안 3.5절에서 정한 Playwright입니다.

## 1. 무엇을 확인합니까

| 파일 | 흐름 | 관련 이슈 |
| --- | --- | --- |
| `watch.spec.ts` | 홈 → 영상 선택 → 재생 (마우스로 한 번, 키보드만으로 한 번) | #84 |
| `resume.spec.ts` | 이어보기: 서버의 시청 기록이 영상보다 늦게 올 때의 시작 위치와 저장 | #83 |
| `support.spec.ts` | ① 시각 지원: 시각 지원 켜기 → 마이크 창으로 검색 → 말로 재생 → 해설<br>② 청각 지원: 대사와 소리 자막 켜기 → 영상 선택 → 자막 종류(대사와 소리, 대사만) 바꾸기 | #89 |
| `live.spec.ts` | 라이브: 채팅 보내기 → 후원 창에서 금액 고르고 후원 → 채팅 목록에 후원 표시, 후원 창 Esc로 닫기 | #103 |
| `a11y.spec.ts` | 접근성 1차 점검: 9개 화면(홈·검색·시청·라이브·구독·내 페이지·채널·설정·알림 설정)과 열린 메뉴·창 6개를 기본·시각 지원 화면에서 WCAG 2.2 AA 자동 검사(axe), Tab·Enter·Esc 키보드 확인 | #98 |
| `errors.spec.ts` | AI 실패: 해설을 만들지 못한 영상에서 다시 만들기<br>오류 화면: 없는 영상, 없는 주소 | #103 |
| `failures.spec.ts` | 화면이 멈췄을 때의 안내와 [다시 시도], 오프라인 안내, 서버 오류와 연결 끊김의 문구 구분 (API 답은 가짜) | #100 |
| `admin.spec.ts` | 관리자 화면을 키보드만으로: 로그인 실패와 성공, 새로 고침 실패, 그래프, 쪽 이동, 로그아웃 (API 답은 가짜) | #108 |

## 2. 어떻게 돌아갑니까

- 테스트를 시작하면 `frontend`의 개발 서버(`npm run dev`)를 5188번 포트로 띄우고, 끝나면 닫습니다.
- 화면은 **예시 모드**로 돌아갑니다. 예시 모드는 서버 주소(`VITE_API_URL`)가 없을 때 켜지며, 서버 없이 예시 영상으로 재생합니다.
- `resume.spec.ts`, `failures.spec.ts`는 테스트 안에서 서버 주소를 넣어 예시 모드를 끕니다. API의 답도 테스트가 만들고 실제 서버에는 요청하지 않습니다.
- 로그인한 시청자로 시작하도록 예시 계정을 브라우저에 미리 넣어 둡니다(`fixtures.ts`).
- 테스트 중에 소리가 나지 않도록 브라우저 음성을 없는 것으로 둡니다. 이때 화면은 읽을 말을 스크린 리더 알림 영역에 글로 쓰므로, 테스트는 그 글로 해설과 안내를 확인합니다.
- 음성 인식(#78)은 아직 붙지 않았으므로, 마이크 창에 할 말을 글로 넣어 말한 것과 같은 동작을 확인합니다.

## 3. 실행 방법 (Windows PowerShell)

처음 한 번만 설치합니다.

```powershell
cd jungle-final-project\frontend
npm install
cd ..\tests\e2e
npm install
npx playwright install chromium
```

테스트를 실행합니다.

```powershell
cd jungle-final-project\tests\e2e
npx playwright test
```

브라우저 화면을 보면서 한 단계씩 확인하려면 다음 명령을 씁니다.

```powershell
npx playwright test --headed
npx playwright test --ui
```

접근성 점검만 따로 돌리려면 다음 명령을 씁니다. 오류가 있으면 실행 끝에 `[a11y]`로 시작하는 줄에 화면, 규칙, 개수가 나옵니다.

```powershell
npx playwright test a11y.spec.ts
```

실패하면 `npx playwright show-report`로 실패한 순간의 화면과 기록을 볼 수 있습니다.

## 4. 주의할 점

- `frontend\.env.local`에 `VITE_API_URL`이 적혀 있으면 예시 모드가 꺼져 테스트가 실패할 수 있습니다. 테스트할 때는 그 줄을 잠시 지우거나 주석으로 막아 주십시오.
- 이미 5188번 포트에서 개발 서버를 띄워 두었다면 그 서버를 그대로 씁니다.
- 사람이 직접 확인할 항목은 `docs/test-checklist.md`에 파트별로 모읍니다.
- CI에 연결하는 일은 #101에서 다룹니다.
