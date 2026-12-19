# 자막용 웹폰트 15종 (`prototypes/junghyuk/font`)

- 브랜치: `feat/#3-sound`
- 기준 파일: `font_registry.json` (`updatedAt: 2026-12-19`)
- 목표: 자막 연출에 쓸 한국어 웹폰트 `15`종을 한곳에 모으고, 프론트가 그대로 불러 쓸 수 있게 CSS·허용 목록·크기 보정 코드를 같이 둔다.

---

## 1. 폴더 구성

| 경로 | 내용 |
| :--- | :--- |
| `font_registry.json` | 폰트 `15`종 목록(키, 별칭, 등급, 용도, 파일, CDN 주소, 라이선스, 크기)과 자막 모드별 허용 등급 |
| `files/` | 웹폰트 파일 `15`개 (`woff2` `11`개, `woff` `4`개, 합계 `13.98 MB`) |
| `css/subtitle-fonts.css` | `@font-face` `15`개 + 호환 별칭 `3`개, 자막 공통 클래스, `data-font` 선택자 |
| `scripts/font_scale_fitter.js` | 허용 폰트 검사, 미리 불러오기, 글자 높이·하단선 보정 (브라우저·Node 겸용) |
| `scripts/download_fonts.py` | 폰트 다시 받기와 파일 검사 (표준 라이브러리만 사용) |

---

## 2. 폰트 목록 (`font_registry.json` 기준)

- **Tier 1 (기본 필수 4종):** 모든 자막 모드에서 쓸 수 있다.
- **Tier 2 (1차 주력 연출 6종) · Tier 3 (상황 확장 5종):** 효과음 강조형(`sfx`) 모드에서만 쓸 수 있다.
- **가독성 등급:** `A` 본문 가능, `B` 짧은 대사·강조, `C` `1~4`글자 효과음 전용.

| # | `fontKey` | 이름 | Tier | 등급 | 주 용도 |
| :-: | :--- | :--- | :-: | :-: | :--- |
| 1 | `pretendard` | 프리텐다드 | 1 | A | 기본 본문 대사, 큰 글씨 모드 (기본값) |
| 2 | `maruburi` | 마루 부리 | 1 | A | 드라마 서사, 내레이션, 긴장 대사 |
| 3 | `nanum-square-round` | 나눔스퀘어라운드 | 1 | A | 예능·일상 대사 |
| 4 | `d2coding` | D2Coding | 1 | A | 전화 목소리, 문자, 기계·안내 방송 |
| 5 | `gmarket-sans` | G마켓 산스 | 2 | B | 강조 단어, 긴박함 |
| 6 | `paperlogy-extrabold` | 페이퍼로지 | 2 | B | 충격 효과음 (문 쾅, 폭발) |
| 7 | `nanum-barunpen` | 나눔바른펜 | 2 | B | 독백·속마음, 속삭임 |
| 8 | `hakgyo-mulgyeol` | 학교안심 물결 | 2 | C | 불·물·바람 효과음 |
| 9 | `hakgyo-dunggeunmiso` | 학교안심 둥근미소 | 2 | B | 어린아이 목소리 |
| 10 | `naver-handletter` | 손편지체 | 2 | B | 편지 낭독, 회상 내레이션 |
| 11 | `hakgyo-butpen` | 학교안심 붓펜 | 3 | C | 사극 호통, 비명 |
| 12 | `bm-kkubulim` | 꾸불림체 | 3 | C | 예능 익살, 어지러움 |
| 13 | `galmuri14` | 갈무리14 | 3 | C | 게임 효과음, 시스템 알림 |
| 14 | `hs-winter-snow` | HS겨울눈꽃체2.0 | 3 | C | 추위, 얼음·유리 깨짐 |
| 15 | `hakgyo-geurimilgi` | 학교안심 그림일기 | 3 | B | 아이 일기·편지 낭독 |

### 자막 모드별 허용 등급 (`styleModes`)

| 모드 | 이름 | 허용 Tier | 강제 폰트 |
| :--- | :--- | :-: | :--- |
| `default` | 기본형 | 1 | 없음 |
| `large` | 큰 글씨형 | 1 | `pretendard` |
| `speaker` | 화자 구분형 | 1 | 없음 |
| `sfx` | 효과음 강조형 | 1, 2, 3 | 없음 |
| `visual` | 시각장애인 해설 모드 | 1 | `pretendard` |

---

## 3. CSS 불러오기 (`css/subtitle-fonts.css`)

```html
<link rel="stylesheet" href="font/css/subtitle-fonts.css">
<span class="mimake-subtitle-cue" data-font="maruburi">거기… 누구야</span>
```

- `font-family` 이름은 `fontKey`와 같다. (예: `font-family: 'gmarket-sans'`)
- 각 폰트는 `../files/`의 로컬 파일을 먼저 쓰고, 없으면 원본 CDN에서 받는다. CSS와 `files/`의 상대 위치를 바꾸면 `src` 경로도 같이 고쳐야 한다.
- 자막 공통 클래스: `.mimake-subtitle-cue`(배경·줄 간격), `.mimake-subtitle-stroke`(외곽선), `.mimake-subtitle-word`, `.mimake-subtitle-char`(글자별 움직임용, `--foot` 변수 사용).
- `GmarketB`, `MaruB`, `PenB`는 `자막웹_할일정리.html` 시안과 맞추려고 둔 별칭이다.

---

## 4. `font_scale_fitter.js` 사용법

브라우저에서는 `window.MiMakeFonts`, Node에서는 `require()`로 쓴다.

```js
const MiMakeFonts = require('./font/scripts/font_scale_fitter.js');
```

| 함수 | 하는 일 |
| :--- | :--- |
| `resolveAllowedFontKey(key, { styleMode, isLongDialogue, allowTier3 })` | 별칭을 `fontKey`로 바꾸고, 허용 목록 밖이거나 모드에서 막힌 폰트는 `pretendard`로 돌린다. `styleMode`를 안 주면 `sfx`로 본다. `isLongDialogue: true`면 등급 `C`를 막는다. |
| `buildFontStack(key)` | `'키', 대체 폰트들` 형태의 `font-family` 문자열을 만든다. |
| `extractUsedFonts(trackJson)` | 자막 JSON의 `styles`, `cues[].fontKey`, `cues[].styleOverride.fontKey`, `cues[].words[].fontKey`에서 실제 쓰는 폰트만 뽑는다. `pretendard`는 항상 포함한다. |
| `preloadUsedFonts(keys)` | `document.fonts.load()`로 해당 폰트만 미리 받는다. Node에서는 키 목록만 돌려준다. |
| `fitFontToBase(el, key, baseKey)` | 대상 폰트의 실제 글자 높이를 기준 폰트(기본 `pretendard`)에 맞춰 `font-size`(배율)와 `top`(하단선)을 요소에 적용하고, 값을 객체로 돌려준다. 네 번째 인자에 `false`를 주면 보정을 끈다. |
| `measureFontInk(stack)` · `clearInkCache()` | 캔버스로 글자 높이를 재고 캐시한다. 캔버스가 없는 Node에서는 고정 기본값을 쓴다. |

```js
const keys = MiMakeFonts.extractUsedFonts(subtitleJson);
await MiMakeFonts.preloadUsedFonts(keys);
MiMakeFonts.fitFontToBase(span, 'gmarket-sans');   // 기준: pretendard
```

- 글자 높이는 `당 장 문 쾅 온 말 를` `7`자의 평균으로 잰다.
- 보정은 폰트가 실제로 불러와진 뒤에 해야 맞는 값이 나온다. (`preloadUsedFonts` 다음에 호출)

---

## 5. 폰트 다시 받기와 검사 (`scripts/download_fonts.py`)

```powershell
cd prototypes/junghyuk/font
python scripts/download_fonts.py --list          # 15종 목록과 크기 출력
python scripts/download_fonts.py --verify-only   # files/ 파일 존재와 형식(wOFF·wOF2) 검사
python scripts/download_fonts.py                 # CDN에서 15종 전부 다시 받아 files/에 덮어쓰기
```

- 옵션 없이 실행하면 `files/`의 기존 파일을 덮어쓴다. 다른 폴더로 받으려면 `--out 폴더명`을 준다(`font/` 기준 경로).
- 파일 크기는 출력만 하고, `font_registry.json`의 `sizeBytes`와 비교하지는 않는다.

---

## 6. 라이선스

- `font_registry.json`에는 `15`종 모두 `OFL`로 적혀 있다. 출처는 각 항목의 `sourceUrl`(대부분 눈누 페이지)이다.
- **미확인:** 원본 라이선스 문서는 아직 직접 대조하지 않았다. 특히 G마켓 산스, 꾸불림체(우아한형제들), HS겨울눈꽃체(토끼네활자공장), 학교안심 `4`종(Keris)은 제작사 자체 라이선스일 수 있어(추정) 배포 전에 원본 페이지 확인이 필요하다.

---

## 7. 알아 둘 점

- **`agent_style_mapper.py`와 폰트 키가 다르다:** 매퍼의 `ALLOWED_FONTS`는 `pretendard-regular`, `gmarket-bold`, `schoolsafety-wave`, `galmuri11-regular`, `bm-euljiro` 같은 예전 키를 쓴다. 이 중 `pretendard-regular`, `gmarket-bold`, `paperlogy-extrabold`, `maruburi-regular` `4`개만 `resolveAllowedFontKey`에서 제대로 바뀌고, 나머지 `11`개는 `pretendard`로 떨어진다. `bm-euljiro`(을지로체)와 `galmuri11`은 이 폴더에 파일이 없다.
- **대체 폰트 목록이 조금 다르다:** `font_scale_fitter.js`의 `FONT_TABLE.fallback`과 `font_registry.json`의 `fallbackStack`이 일부 폰트에서 다르다. (예: `maruburi`의 `AppleMyungjo`가 JS에는 없음)
- `subtitle-fonts.css`와 `font_scale_fitter.js` 주석의 `docs/폰트_선별정리.md`, `자막웹_할일정리.html`은 저장소에 없는 로컬 문서다.
