// 홈·검색·채널·스튜디오 화면이 쓰는 가짜 목록.
// [백엔드 연결] 아래 배열은 전부 서버 응답으로 바뀔 자리다. 모양(필드 이름)만 맞추면 화면은 그대로 쓴다.

import type { Category, ChatMessage, NotificationItem, Video, VideoChannel } from '../types';

const daysAgo = (n: number) => new Date(Date.now() - n * 86400000).toISOString(); // 언제 열어도 "3일 전"으로 보이게 하는 가짜 공개 시각
const channelOf = (id: number, name: string): VideoChannel => ({ id, handle: `@${name.replaceAll(' ', '')}`, name });

/** 영상 하나. 이름은 I1(docs/interfaces/video-metadata.md)을 따르고, 화면이 쓰는 필드만 넣었다.
 *  tracks: description = 음성 해설, captions = 자막. 'done'이면 있음.
 *  I1에 없는 것: live·viewers(라이브 정보, I5에서 정함), tone·label(썸네일 그림이 오기 전까지 쓰는 색과 글자) */
export const VIDEOS: Video[] = [
  { video_id: 'v1', title: '요리 초보도 30분이면 끝나는 저녁 3가지', channel: channelOf(1, '집밥연구소'), view_count: 120000, published_at: daysAgo(3), duration_ms: 754000, tracks: { description: 'done', captions: 'done' }, tone: 'warm', category: '교육', label: '저녁 3가지', description: '양파 볶기부터 마무리 간까지, 퇴근 후 30분 안에 끝나는 저녁 세 가지를 만듭니다.' },
  { video_id: 'v2', title: '제주 동쪽 해안 하루 걷기', channel: channelOf(2, '느린여행'), view_count: 34000, published_at: daysAgo(7), duration_ms: 1082000, tracks: { description: 'done', captions: 'done' }, ai_captions: true, tone: 'sea', category: '다큐', label: '성산 해안길', description: '성산일출봉에서 출발해 해안 도로를 따라 걷는 하루. 파도 소리를 그대로 담았습니다.' },
  { video_id: 'l1', title: '지금 라이브: 함께 만드는 김장', channel: channelOf(1, '집밥연구소'), viewers: '1,024명 시청 중', live: true, tracks: { description: 'done', captions: 'done' }, tone: 'warm', category: '예능', label: '김장 라이브' },
  { video_id: 'v3', title: '처음 배우는 기타 코드 5개', channel: channelOf(3, '소리공방'), view_count: 81000, published_at: daysAgo(14), duration_ms: 587000, tracks: { description: null, captions: 'done' }, tone: 'wood', category: '교육', label: '기타 코드', description: 'C, G, Am, F, Em 다섯 코드만으로 노래 한 곡을 끝까지 쳐 봅니다.' },
  { video_id: 'v4', title: '수어로 배우는 생활 표현 10가지', channel: channelOf(4, '손말 채널'), view_count: 22000, published_at: daysAgo(5), duration_ms: 680000, tracks: { description: 'done', captions: 'done' }, tone: 'mint', category: '교육', label: '생활 수어', description: '인사, 감사, 길 묻기 등 매일 쓰는 표현 열 가지를 천천히 따라 합니다.' },
  { video_id: 'v5', title: '고양이와 함께하는 아침 루틴', channel: channelOf(5, '냥이네'), view_count: 450000, published_at: daysAgo(30), duration_ms: 500000, tracks: { description: 'done', captions: null }, tone: 'peach', category: '기타', label: '냥이 아침' },
  { video_id: 'l2', title: '지금 라이브: 퇴근길 질문 받기', channel: channelOf(6, '개발하는 하루'), viewers: '312명 시청 중', live: true, tracks: { description: null, captions: 'done' }, tone: 'night', category: '기타', label: '퇴근길 Q&A' },
  { video_id: 'v6', title: '20분 전신 스트레칭', channel: channelOf(7, '몸튼튼'), view_count: 190000, published_at: daysAgo(4), duration_ms: 1204000, tracks: { description: 'done', captions: 'done' }, ai_captions: true, tone: 'mint', category: '스포츠', label: '전신 스트레칭' },
  { video_id: 'v7', title: '서울 야경 명소 5곳', channel: channelOf(2, '느린여행'), view_count: 67000, published_at: daysAgo(2), duration_ms: 910000, tracks: { description: 'done', captions: 'done' }, ai_captions: true, tone: 'night', category: '다큐', label: '서울 야경' },
  { video_id: 'v8', title: '초등 과학 실험: 화산 만들기', channel: channelOf(8, '실험실'), view_count: 30000, published_at: daysAgo(21), duration_ms: 500000, tracks: { description: null, captions: 'done' }, ai_captions: true, tone: 'sky', category: '교육', label: '화산 실험' },
  { video_id: 'v9', title: '피아노 연주 모음 1시간', channel: channelOf(3, '소리공방'), view_count: 1020000, published_at: daysAgo(180), duration_ms: 3612000, tracks: { description: null, captions: 'done' }, tone: 'wood', category: '연예', label: '피아노 1시간' },
  { video_id: 'v10', title: '겨울 캠핑 장비 고르기', channel: channelOf(9, '바깥생활'), view_count: 45000, published_at: daysAgo(7), duration_ms: 862000, tracks: { description: 'done', captions: 'done' }, ai_captions: true, tone: 'forest', category: '기타', label: '캠핑 장비' },
  // 수집한 영상. 제목·설명·출처는 I1의 예시 그대로다. 출처가 있는 영상은 설명란에 출처를 보여 준다
  { video_id: '1rP5pkH9Xdo', title: '피아골(1955) 복원본 -Piagol (Pi-agol) Restoration Ver', channel: { id: 12, handle: '@koreanfilm', name: '한국고전영화 Korean Classic Film' }, view_count: 0, published_at: daysAgo(1), duration_ms: 6505501, tracks: { description: 'done', captions: 'done' }, ai_captions: true, tone: 'night', category: '드라마', label: '피아골', description: '2016년도에 복원한 영화입니다. 감독: 이강천', license_url: null, credit: '피아골(1955) 복원본 -Piagol (Pi-agol) Restoration Ver / 한국고전영화 Korean Classic Film / Public domain / https://www.youtube.com/watch?v=1rP5pkH9Xdo' },
];

/** 영상 분류. I1(docs/interfaces/video-metadata.md)이 정한 8개 */
export const CATEGORIES: Category[] = ['드라마', '다큐', '뉴스', '교육', '예능', '스포츠', '연예', '기타'];

/** 홈 위쪽 필터 칩. 켠 지원에 맞는 영상만 남긴 뒤(SupportFilter) 그 안에서 라이브와 분류(category)를 고른다 */
export const FILTERS = [
  { key: 'all', label: '전체' },
  { key: 'live', label: '라이브' },
  ...CATEGORIES.map((c) => ({ key: c, label: c })),
];

export const matchFilter = (v: Video, key: string) =>
  key === 'all' ? true : key === 'live' ? v.live : v.category === key;

/** 검색 결과(2-1). [백엔드 연결] 검색어로 서버에 묻는 자리. 지금은 "바다 소리" 고정 결과. */
export const SEARCH_RESULTS: Video[] = [
  { video_id: 's1', title: '바다의 소리 — 파도와 갈매기 1시간', channel: channelOf(10, '자연소리'), view_count: 340000, published_at: daysAgo(365), duration_ms: 3600000, tracks: { description: 'done', captions: 'done' }, ai_captions: true, tone: 'sea', label: '파도 소리', description: '바위에 부딪히는 파도와 갈매기 소리를 한 시간 동안 녹음했습니다. 공부·수면용.' },
  { video_id: 's2', title: '숲의 하루: 새소리와 바람', channel: channelOf(10, '자연소리'), view_count: 120000, published_at: daysAgo(240), duration_ms: 1510000, tracks: { description: 'done', captions: 'done' }, tone: 'forest', label: '숲의 아침', description: '이른 아침 숲에서 들리는 새소리와 바람 소리를 담았습니다.' },
  { video_id: 's3', title: '바닷가 마을 여행 브이로그', channel: channelOf(2, '느린여행'), view_count: 56000, published_at: daysAgo(14), duration_ms: 862000, tracks: { description: 'done', captions: 'done' }, ai_captions: true, tone: 'sky', label: '바닷가 마을', description: '작은 항구 마을의 시장, 골목, 방파제를 걸으며 찍은 브이로그입니다.' },
  { video_id: 's4', title: '파도 소리 들으며 공부하기 (라이브)', channel: channelOf(11, '공부방'), viewers: '312명 시청 중', live: true, tracks: { description: null, captions: 'done' }, tone: 'night', label: '파도 라이브', description: '파도 소리를 틀어 두고 함께 공부해요. 50분 공부, 10분 휴식.' },
];

interface ChannelProfile extends VideoChannel {
  subscribers: string;
  videoCount: string;
  intro: string;
  adRate: number;
  ccRate: number;
  videos: Video[];
}

/** 채널(4) */
export const CHANNEL: ChannelProfile = {
  id: 1,
  name: '집밥연구소',
  handle: '@집밥연구소',
  subscribers: '구독자 2.4만명',
  videoCount: '동영상 128개',
  intro: '매주 화·금, 따라 하기 쉬운 집밥 영상을 올립니다.',
  adRate: 92, // 음성 해설 제공 영상 비율(%)
  ccRate: 100, // 자막(소리 자막 포함) 제공 비율(%)
  videos: [
    VIDEOS[0], // 홈과 같은 영상은 같은 번호를 써야 보관함·기록에 두 번 쌓이지 않는다
    VIDEOS[2],
    { video_id: 'c3', title: '5분 반찬 3종', channel: channelOf(1, '집밥연구소'), view_count: 40000, published_at: daysAgo(7), duration_ms: 312000, ai_captions: true, tone: 'peach', label: '반찬 3종' },
    { video_id: 'c4', title: '냉장고 정리법', channel: channelOf(1, '집밥연구소'), view_count: 20000, published_at: daysAgo(14), duration_ms: 460000, tone: 'mint', label: '냉장고 정리' },
    { video_id: 'c5', title: '겨울 국물 요리', channel: channelOf(1, '집밥연구소'), view_count: 70000, published_at: daysAgo(21), duration_ms: 605000, ai_captions: true, tone: 'wood', label: '국물 요리' },
    { video_id: 'c6', title: '도시락 싸기', channel: channelOf(1, '집밥연구소'), view_count: 30000, published_at: daysAgo(30), duration_ms: 570000, tone: 'sky', label: '도시락' },
    { video_id: 'c7', title: '칼 쓰는 법 기초', channel: channelOf(1, '집밥연구소'), view_count: 90000, published_at: daysAgo(30), duration_ms: 408000, ai_captions: true, tone: 'forest', label: '칼질 기초' },
    { video_id: 'c8', title: '장보기 요령', channel: channelOf(1, '집밥연구소'), view_count: 10000, published_at: daysAgo(60), duration_ms: 495000, tone: 'peach', label: '장보기' },
  ],
};

/** 번호로 영상 찾기. [백엔드 연결] 영상 하나를 받아 오는 요청으로 바뀔 자리 */
export const findVideo = (id: string | undefined) => [...VIDEOS, ...SEARCH_RESULTS, ...CHANNEL.videos].find((v) => v.video_id === id);

/** 스튜디오 대시보드(6) */
export const STUDIO = {
  reviewWaiting: { title: '요리 초보도 30분이면 끝나는 저녁 3가지', need: 5 }, // 검수 화면(StudioReviewPage) 제목과 같게
  recent: [
    { title: '요리 초보도 30분이면 끝나는 저녁 3가지', meta: '조회수 12만 · 좋아요 1.2천', tone: 'warm' },
    { title: '5분 반찬 3종', ai_captions: true, meta: '조회수 4만 · 좋아요 620', tone: 'peach' },
    { title: '냉장고 정리법', meta: '조회수 2만 · 좋아요 310', tone: 'mint' },
  ],
  donations: [
    { who: '시청자4', amount: '5,000원', msg: '오늘도 잘 봤어요!' },
    { who: '밝은하루', amount: '10,000원', msg: '해설 감사합니다' },
    { who: '소리없는밤', amount: '1,000원', msg: '김장 화이팅' },
  ],
  usage: { adOn: 18, ccOn: 41 }, // 해설·자막을 켠 시청 비율(%)
};

interface StudioLiveInfo {
  title: string;
  elapsed: string;
  viewers: string;
  delay: string;
  ad: string;
  donations: string;
  lastAd: string;
  chat: ChatMessage[];
}

/** 방송 관리(6-5). [백엔드 연결] 실시간 채팅·후원은 웹소켓으로 받을 자리. */
export const STUDIO_LIVE: StudioLiveInfo = {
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
export const NOTIFICATIONS: NotificationItem[] = [
  { id: 'n1', channel: '집밥연구소', text: '집밥연구소님이 라이브 중: 함께 만드는 김장 — 질문 받아요', time: '방금', live: true, tone: 'warm', unread: true },
  { id: 'n2', video_id: 'v7', channel: '느린여행', text: '느린여행님이 업로드함: 서울 야경 명소 5곳', time: '2시간 전', tone: 'night', unread: true },
  { id: 'n3', video_id: 'v1', channel: '집밥연구소', text: '집밥연구소님이 회원님의 댓글에 답글을 남김: "감사합니다! 다음 영상도 해설을 검수해서 올릴게요."', time: '1일 전', tone: 'warm', unread: true },
  { id: 'n4', video_id: 'v4', channel: '손말 채널', text: '손말 채널님이 업로드함: 수어로 배우는 생활 표현 10가지 · 음성 해설·자막 제공', time: '5일 전', tone: 'mint' },
  { id: 'n5', video_id: 'v3', channel: '소리공방', text: '소리공방님이 업로드함: 처음 배우는 기타 코드 5개', time: '2주 전', tone: 'wood' },
];
