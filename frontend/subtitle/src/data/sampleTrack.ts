import type { DescribeLine, LiveCue, ReviewItem, SampleTrack } from '../types';

// 가짜 데이터. 모양은 docs/interfaces/sound-caption.md(I3)의 JSON 트랙 응답을 따른다.
// [AI 연결] 이 파일의 값은 전부 AI 결과가 들어올 자리다. 'AI 연결'로 검색하면 연결 지점이 모두 나온다.
// 나중에 GET /api/v1/videos/{video_id}/captions 응답으로 바꿔 끼우면 된다.
// [AI 연결] 자막 트랙: 소리 분류 AI(classify_sound) → 연출 매퍼(agent_style_mapper) → I3 JSON.
//   받는 곳: GET /api/v1/videos/{video_id}/captions (I3). 대사 글자·화자는 STT 결과와 합쳐서 온다(결합 방식 미정).
//   cues의 styleOverride·motion(글꼴·움직임)은 아직 화면에 안 씀 → CaptionLine.tsx 참고.
export const sampleTrack: SampleTrack = {
  schemaVersion: 1,
  trackId: 1,
  version: 1,
  aiGenerated: true,
  reviewed: true,
  credit: '대사 + 소리 자막(효과음·음악) · 검수 완료 12월 18일',
  cues: [
    { id: 1, startMs: 252000, endMs: 257000, layer: 1, cueType: 'sfx', speaker: null, text: '물 끓는 소리' },
    { id: 2, startMs: 260000, endMs: 264000, layer: 0, cueType: 'dialogue', speaker: '진행자', text: '면은 끓는 물에 바로 넣어 주세요.' },
    // important·urgent는 I3의 선택 값이다. 없으면 false로 본다
    { id: 4, startMs: 278000, endMs: 284000, layer: 1, cueType: 'sfx', speaker: null, text: '기름 튀는 소리 · 지글지글', important: true },
    { id: 5, startMs: 279000, endMs: 287000, layer: 0, cueType: 'dialogue', speaker: '진행자', text: '이제 불을 중불로 줄여 주세요.' },
    { id: 3, startMs: 281000, endMs: 290000, layer: 1, cueType: 'bgm', speaker: null, text: '밝은 배경 음악' },
    { id: 6, startMs: 295000, endMs: 300000, layer: 0, cueType: 'dialogue', speaker: '진행자', text: '노른자는 이 정도만 익히면 돼요.' },
    { id: 7, startMs: 300000, endMs: 303000, layer: 1, cueType: 'sfx', speaker: null, text: '타이머 알림음', important: true, urgent: true },
    { id: 8, startMs: 303000, endMs: 308000, layer: 0, cueType: 'dialogue', speaker: '진행자', text: '불 끄세요! 지금 바로요!', urgent: true },
  ],
};

// 대본 패널에만 나오는 음성 해설 줄 (자막 트랙이 아니라 해설 트랙에서 온다고 가정)
// 짧게/자세히 두 글은 와이어프레임 39·55쪽 "짧게 (지금) / 자세히" 전환용
// [AI 연결] 음성 해설: 화면해설 AI가 대사 빈 구간(I3 "화면해설 빈 구간 계산")에 넣는 글. 짧게/자세히 두 글 필요.
//   받는 경로·형식은 I2에서 정한다 (자막 트랙에는 넣지 않는다)
export const describeLines: DescribeLine[] = [
  { startMs: 260000, endMs: 264000, text: '진행자가 냄비에 면을 넣습니다.', long: '진행자가 끓는 냄비에 마른 면을 한 줌 넣고 젓가락으로 풀어 줍니다.' },
  { startMs: 274000, endMs: 278000, text: '진행자가 달군 팬에 달걀을 깨 넣습니다.', long: '진행자가 달군 팬에 기름을 한 숟가락 두르고 달걀 두 개를 깨 넣습니다. 흰자 가장자리가 노릇하게 부풀어 오릅니다.' },
  { startMs: 290000, endMs: 295000, text: '진행자가 팬을 살짝 기울입니다.', long: '진행자가 팬을 살짝 기울여 기름을 모으고, 숟가락으로 노른자 위에 끼얹습니다.' },
];

// AI 최근 문맥 요약 (가짜). 대사가 멈춘 구간에 "그 시각까지" 요약을 보여 준다.
// atMs = 이 요약이 다루는 마지막 시각. I3 트랙에는 아직 없는 값이라 형식은 AI 담당과 정해야 한다.
// 라이브 장면 해설 (와이어프레임 30·48쪽)
// [AI 연결] 라이브 장면 해설: 실시간 화면 해설 AI. 몇 초마다 새 글을 받을지, 받는 방식(주기 요청/스트림) 미정.
export const liveScene = '방송인이 칠판에 오늘 만들 요리 세 가지를 적고 있습니다.';

// 라이브 실시간 자막 (5초마다 하나씩 돌린다)
// [AI 연결] 라이브 실시간 자막: 음성 인식(STT) + 소리 분류 결과를 실시간으로 받는다.
//   대사가 멈춘 구간(pause)도 함께 받는다. 형식 미정.
// 받는 방식 미정. "자막 지연 약 3초" 값도 서버가 알려 줘야 함.
export const liveCues: LiveCue[] = [
  { cueType: 'dialogue', speaker: '진행자', text: '오늘은 질문을 먼저 받겠습니다' },
  { cueType: 'sfx', speaker: null, text: '후원 알림음' },
  { cueType: 'dialogue', speaker: '진행자', text: '네, 시청자3님 질문 받을게요' },
  { cueType: 'bgm', speaker: null, text: '잔잔한 배경 음악' },
  { cueType: 'dialogue', speaker: '진행자', text: '두 번째 요리는 배추 절이기예요' },
  // 대사가 멈춘 구간. 이때는 대사 자막을 내린다
  { cueType: 'pause' },
];

// 라이브에 들어온 순간 한 번 받는 최근 대화 요약(가짜). 방송 전체가 아니라 직전 대화 몇 마디만 담는다. 받을 값 제안: { text, when }. 형식 미정.
export const liveSummary = { text: '진행자가 시청자3님 질문을 받고, 두 번째 요리로 배추 절이기를 한다고 했습니다.', when: '방금 1분' };

// 스튜디오 검수 줄. confidence가 낮은 줄이 "확인 필요"로 먼저 나온다.
// [AI 연결] 검수 줄: AI가 만든 해설·자막과 그 확신값(confidence), 확신이 낮은 이유(reason).
//   확인 필요 기준 0.6은 화면 쪽 제안값(StudioReviewPage.tsx의 LOW). 경로 미정.
export const reviewItems: ReviewItem[] = [
  { id: 'r1', timeMs: 134000, kind: 'describe', text: '붉은 그릇에 썬 양파를 넣고 약한 불로 볶습니다.', confidence: 0.41, reason: '물체 색' },
  { id: 'r2', timeMs: 340000, kind: 'sfx', text: '[효과음] 기름 튀는 소리', confidence: 0.38, reason: '소리 종류' },
  { id: 'r3', timeMs: 422000, kind: 'dialogue', text: '[진행자] 간장은 두 숟가락만 넣으세요', confidence: 0.44, reason: '들린 말' },
  { id: 'r4', timeMs: 680000, kind: 'describe', text: '진행자가 그릇에 밥을 담습니다.', confidence: 0.52, reason: '동작' },
  { id: 'r5', timeMs: 545000, kind: 'sfx', text: '[효과음] 문 닫히는 소리', confidence: 0.49, reason: '소리 종류' }, // 와이어프레임은 18:05인데 영상 길이 12:34를 넘어 09:05로 바꿈
  { id: 'r6', timeMs: 252000, kind: 'sfx', text: '[물 끓는 소리]', confidence: 0.93 },
  { id: 'r7', timeMs: 279000, kind: 'dialogue', text: '[진행자] 이제 불을 중불로 줄여 주세요.', confidence: 0.97 },
  { id: 'r8', timeMs: 281000, kind: 'bgm', text: '[♪ 밝은 배경 음악]', confidence: 0.88 },
];

export const VIDEO_LENGTH_MS = 754000; // 12:34
