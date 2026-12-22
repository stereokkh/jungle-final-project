// 홈·검색·채널·스튜디오 화면이 쓰는 가짜 목록.
// [백엔드 연결] 아래 배열은 전부 서버 응답으로 바뀔 자리다. 모양(필드 이름)만 맞추면 화면은 그대로 쓴다.

/** 영상 카드 하나: ad = 음성 해설 제공, cc = 자막 제공, live = 라이브 중 */
export const VIDEOS = [
  { id: 'v1', title: '요리 초보도 30분이면 끝나는 저녁 3가지', channel: '집밥연구소', views: '조회수 12만회', age: '3일 전', duration: '12:34', ad: true, cc: true, tone: 'warm', topic: '요리', label: '저녁 3가지', desc: '양파 볶기부터 마무리 간까지, 퇴근 후 30분 안에 끝나는 저녁 세 가지를 만듭니다.' },
  { id: 'v2', title: '제주 동쪽 해안 하루 걷기', channel: '느린여행', views: '조회수 3.4만회', age: '1주 전', duration: '18:02', ad: true, cc: true, tone: 'sea', topic: '여행', label: '성산 해안길', desc: '성산일출봉에서 출발해 해안 도로를 따라 걷는 하루. 파도 소리를 그대로 담았습니다.' },
  { id: 'l1', title: '지금 라이브: 함께 만드는 김장', channel: '집밥연구소', viewers: '1,024명 시청 중', live: true, ad: true, cc: true, tone: 'warm', topic: '요리', label: '김장 라이브' },
  { id: 'v3', title: '처음 배우는 기타 코드 5개', channel: '소리공방', views: '조회수 8.1만회', age: '2주 전', duration: '9:47', ad: false, cc: true, tone: 'wood', topic: '음악', label: '기타 코드', desc: 'C, G, Am, F, Em 다섯 코드만으로 노래 한 곡을 끝까지 쳐 봅니다.' },
  { id: 'v4', title: '수어로 배우는 생활 표현 10가지', channel: '손말 채널', views: '조회수 2.2만회', age: '5일 전', duration: '11:20', ad: true, cc: true, tone: 'mint', topic: '교육', label: '생활 수어', desc: '인사, 감사, 길 묻기 등 매일 쓰는 표현 열 가지를 천천히 따라 합니다.' },
  { id: 'v5', title: '고양이와 함께하는 아침 루틴', channel: '냥이네', views: '조회수 45만회', age: '1개월 전', duration: '8:20', ad: true, cc: false, tone: 'peach', topic: '일상', label: '냥이 아침' },
  { id: 'l2', title: '지금 라이브: 퇴근길 질문 받기', channel: '개발하는 하루', viewers: '312명 시청 중', live: true, ad: false, cc: true, tone: 'night', topic: '게임', label: '퇴근길 Q&A' },
  { id: 'v6', title: '20분 전신 스트레칭', channel: '몸튼튼', views: '조회수 19만회', age: '4일 전', duration: '20:04', ad: true, cc: true, tone: 'mint', topic: '운동', label: '전신 스트레칭' },
  { id: 'v7', title: '서울 야경 명소 5곳', channel: '느린여행', views: '조회수 6.7만회', age: '2일 전', duration: '15:10', ad: true, cc: true, tone: 'night', topic: '여행', label: '서울 야경' },
  { id: 'v8', title: '초등 과학 실험: 화산 만들기', channel: '실험실', views: '조회수 3만회', age: '3주 전', duration: '8:20', ad: false, cc: true, tone: 'sky', topic: '교육', label: '화산 실험' },
  { id: 'v9', title: '피아노 연주 모음 1시간', channel: '소리공방', views: '조회수 102만회', age: '6개월 전', duration: '1:00:12', ad: false, cc: true, tone: 'wood', topic: '음악', label: '피아노 1시간' },
  { id: 'v10', title: '겨울 캠핑 장비 고르기', channel: '바깥생활', views: '조회수 4.5만회', age: '1주 전', duration: '14:22', ad: true, cc: true, tone: 'forest', topic: '여행', label: '캠핑 장비' },
];

/** 홈 위쪽 필터 칩. key가 'ad'·'cc'·'live'면 접근성 조건, 나머지는 주제 */
export const FILTERS = [
  { key: 'all', label: '전체' },
  { key: 'ad', label: '음성 해설 제공' },
  { key: 'cc', label: '자막 제공' },
  { key: 'live', label: '라이브' },
  { key: '요리', label: '요리' },
  { key: '여행', label: '여행' },
  { key: '음악', label: '음악' },
  { key: '게임', label: '게임' },
  { key: '교육', label: '교육' },
];

export const matchFilter = (v, key) =>
  key === 'all' ? true : key === 'ad' ? v.ad : key === 'cc' ? v.cc : key === 'live' ? v.live : v.topic === key;

/** 검색 결과(2-1). [백엔드 연결] 검색어로 서버에 묻는 자리. 지금은 "바다 소리" 고정 결과. */
export const SEARCH_RESULTS = [
  { id: 's1', title: '바다의 소리 — 파도와 갈매기 1시간', channel: '자연소리', views: '조회수 34만회', age: '1년 전', duration: '1:00:00', ad: true, cc: true, tone: 'sea', label: '파도 소리', desc: '바위에 부딪히는 파도와 갈매기 소리를 한 시간 동안 녹음했습니다. 공부·수면용.' },
  { id: 's2', title: '숲의 하루: 새소리와 바람', channel: '자연소리', views: '조회수 12만회', age: '8개월 전', duration: '25:10', ad: true, cc: true, tone: 'forest', label: '숲의 아침', desc: '이른 아침 숲에서 들리는 새소리와 바람 소리를 담았습니다.' },
  { id: 's3', title: '바닷가 마을 여행 브이로그', channel: '느린여행', views: '조회수 5.6만회', age: '2주 전', duration: '14:22', ad: true, cc: true, tone: 'sky', label: '바닷가 마을', desc: '작은 항구 마을의 시장, 골목, 방파제를 걸으며 찍은 브이로그입니다.' },
  { id: 's4', title: '파도 소리 들으며 공부하기 (라이브)', channel: '공부방', viewers: '312명 시청 중', live: true, ad: false, cc: true, tone: 'night', label: '파도 라이브', desc: '파도 소리를 틀어 두고 함께 공부해요. 50분 공부, 10분 휴식.' },
];

/** 채널(4) */
export const CHANNEL = {
  name: '집밥연구소',
  handle: '@집밥연구소',
  subscribers: '구독자 2.4만명',
  videoCount: '동영상 128개',
  intro: '매주 화·금, 따라 하기 쉬운 집밥 영상을 올립니다.',
  adRate: 92, // 음성 해설 제공 영상 비율(%)
  ccRate: 100, // 자막(소리 자막 포함) 제공 비율(%)
  videos: [
    { id: 'c1', title: '요리 초보도 30분이면 끝나는 저녁 3가지', views: '조회수 12만회', age: '3일 전', duration: '12:34', tone: 'warm', label: '저녁 3가지' },
    { id: 'c2', title: '지금 라이브: 함께 만드는 김장', viewers: '1,024명 시청 중', live: true, tone: 'warm', label: '김장 라이브' },
    { id: 'c3', title: '5분 반찬 3종', views: '조회수 4만회', age: '1주 전', duration: '5:12', tone: 'peach', label: '반찬 3종' },
    { id: 'c4', title: '냉장고 정리법', views: '조회수 2만회', age: '2주 전', duration: '7:40', tone: 'mint', label: '냉장고 정리' },
    { id: 'c5', title: '겨울 국물 요리', views: '조회수 7만회', age: '3주 전', duration: '10:05', tone: 'wood', label: '국물 요리' },
    { id: 'c6', title: '도시락 싸기', views: '조회수 3만회', age: '1개월 전', duration: '9:30', tone: 'sky', label: '도시락' },
    { id: 'c7', title: '칼 쓰는 법 기초', views: '조회수 9만회', age: '1개월 전', duration: '6:48', tone: 'forest', label: '칼질 기초' },
    { id: 'c8', title: '장보기 요령', views: '조회수 1만회', age: '2개월 전', duration: '8:15', tone: 'peach', label: '장보기' },
  ],
};

/** 스튜디오 대시보드(6) */
export const STUDIO = {
  reviewWaiting: { title: '요리 초보도 30분이면 끝나는 저녁 3가지', need: 5 }, // 검수 화면(StudioReviewPage) 제목과 같게
  recent: [
    { title: '요리 초보도 30분이면 끝나는 저녁 3가지', meta: '조회수 12만 · 좋아요 1.2천', tone: 'warm' },
    { title: '5분 반찬 3종', meta: '조회수 4만 · 좋아요 620', tone: 'peach' },
    { title: '냉장고 정리법', meta: '조회수 2만 · 좋아요 310', tone: 'mint' },
  ],
  donations: [
    { who: '시청자4', amount: '5,000원', msg: '오늘도 잘 봤어요!' },
    { who: '밝은하루', amount: '10,000원', msg: '해설 감사합니다' },
    { who: '소리없는밤', amount: '1,000원', msg: '김장 화이팅' },
  ],
  usage: '해설 듣기를 켠 시청 비율 18% · 자막 켠 시청 비율 41%',
};

/** 방송 관리(6-5). [백엔드 연결] 실시간 채팅·후원은 웹소켓으로 받을 자리. */
export const STUDIO_LIVE = {
  title: '함께 만드는 김장 — 질문 받아요',
  elapsed: '32:14',
  viewers: '1,024명',
  delay: '약 3초',
  ad: '켜짐 · 최근 해설 12초 전',
  donations: '오늘 23건 · 128,000원',
  lastAd: '방송인이 배추에 양념을 바르고 있습니다.',
  chat: [
    { who: '시청자1', text: '양념 비율 알려 주세요' },
    { who: '시청자4', text: '후원 5,000원 · 오늘도 잘 봤어요!', donate: true },
    { who: '시청자7', text: '자막 잘 보여요' },
  ],
};

/** 알림(유튜브식 종 모양 메뉴). [백엔드 연결] 구독 채널의 새 영상·라이브·답글 알림을 서버에서 받을 자리. */
export const NOTIFICATIONS = [
  { id: 'n1', channel: '집밥연구소', text: '집밥연구소님이 라이브 중: 함께 만드는 김장 — 질문 받아요', time: '방금', live: true, tone: 'warm', unread: true },
  { id: 'n2', channel: '느린여행', text: '느린여행님이 업로드함: 서울 야경 명소 5곳', time: '2시간 전', tone: 'night', unread: true },
  { id: 'n3', channel: '집밥연구소', text: '집밥연구소님이 회원님의 댓글에 답글을 남김: "감사합니다! 다음 영상도 해설을 검수해서 올릴게요."', time: '1일 전', tone: 'warm', unread: true },
  { id: 'n4', channel: '손말 채널', text: '손말 채널님이 업로드함: 수어로 배우는 생활 표현 10가지 · 음성 해설·자막 제공', time: '5일 전', tone: 'mint' },
  { id: 'n5', channel: '소리공방', text: '소리공방님이 업로드함: 처음 배우는 기타 코드 5개', time: '2주 전', tone: 'wood' },
];
