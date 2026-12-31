import { USE_SAMPLE } from './api'
import { hueOf } from './format'
import type { Video } from './types'
import type { NoticeOption, Vote } from './mine'

// 화면을 보기 위한 예시 자료. 영상, 채널, 숫자, 대본은 모두 지어낸 것이다.
// 서버에 연결하면 진짜 영상 옆에 지어낸 내용이 섞이지 않게 모두 빈 목록이 된다.
// 댓글, 라이브, 시청 기록처럼 아직 API가 없는 것은 API가 생기면 이 파일을 쓰는 곳을 바꾼다.
const sampleOnly = <T,>(list: T[]) => (USE_SAMPLE ? list : [])

// 해설과 자막은 모든 영상에 자동으로 들어간다. 올린 직후에는 아직 만드는 중(null)일 수 있다.
const tracks = (ready: boolean): Video['tracks'] => ({ description: ready ? 'done' : null, captions: ready ? 'done' : null })
const daysAgo = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString()

const DETAILS = {
  description: '재료 손질부터 마무리까지 한 번에 따라 하는 영상입니다. 각 단계는 챕터로 나눠 두었습니다.',
  thumbnail_url: null, playback_url: null, license_url: null, credit: null,
}

// 영상을 올린 사람이 적는 검색어. 검색창의 추천 검색어에 쓴다.
const TAGS: Record<string, string[]> = {
  v1: ['저녁 메뉴', '저녁 메뉴 추천', '요리 초보'], v2: ['제주도', '제주도 여행', '제주도 걷기'], v3: ['기타 배우기', '기타 코드'],
  v4: ['고양이', '고양이 브이로그'], v5: ['스트레칭', '전신 스트레칭', '홈트'], v6: ['서울 야경', '서울 여행'],
  v7: ['과학 실험', '초등 과학'], v8: ['피아노', '피아노 연주'],
  k1: ['김장', '김장 담그는 법', '김치'], k3: ['김치 보관법', '김치', '김장'], k4: ['김장 양념', '김장 양념 비율', '김장'],
  k5: ['김장 배추 절이기', '김장'], k6: ['김장', '김장 브이로그'], k7: ['김장', '김장 담그는 법', '혼자 김장'], k8: ['김장 양념', '김치 요리'],
}

function vod(video_id: string, title: string, channel: string, length: string, view_count: number, days: number, category: string, ready = true): Video {
  const [minutes, seconds] = length.split(':').map(Number)
  return {
    video_id, title, category, view_count,
    tags: TAGS[video_id],
    like_count: Math.round(view_count * 0.02),
    channel: { name: channel },
    duration_ms: (minutes * 60 + seconds) * 1000,
    published_at: daysAgo(days),
    tracks: tracks(ready),
    live: null,
    ...DETAILS,
  }
}

function live(video_id: string, title: string, channel: string, viewers: number, category: string): Video {
  return {
    video_id, title, category,
    channel: { name: channel },
    duration_ms: 0,
    view_count: 0,
    like_count: Math.round(viewers * 0.12),
    published_at: daysAgo(0),
    tracks: tracks(true),
    live: { viewers },
    ...DETAILS,
  }
}

const RECOMMENDED: Video[] = [
  vod('v1', '요리 초보도 30분이면 끝나는 저녁 3가지', '집밥연구소', '12:34', 120_000, 3, '요리'),
  vod('v2', '제주 동쪽 해안 하루 걷기', '느린여행', '8:20', 34_000, 7, '여행'),
  vod('v3', '처음 배우는 기타 코드 5개', '소리공방', '15:02', 81_000, 14, '음악'),
  vod('v4', '고양이와 함께하는 아침 루틴', '냥이네', '6:41', 450_000, 30, '연예·일상'),
  vod('v5', '20분 전신 스트레칭', '몸튼튼', '20:10', 190_000, 4, '교육'),
  { ...vod('v6', '서울 야경 명소 5곳', '느린여행', '9:15', 67_000, 2, '여행'), tracks: { description: 'failed', captions: 'done' } }, // 해설을 만들다 실패한 영상
  vod('v7', '초등 과학 실험: 화산 만들기', '실험실', '7:30', 30_000, 21, '교육'),
  vod('v8', '피아노 연주 모음 1시간', '소리공방', '60:00', 120, 0, '음악', false),
]

export const LIVES: Video[] = sampleOnly([
  live('l1', '함께 만드는 김장, 질문 받아요', '집밥연구소', 1024, '요리'),
  live('l2', '퇴근길 질문 받기', '개발하는 하루', 312, '연예·일상'),
  live('l3', '파도 소리 들으며 공부하기', '공부방', 88, '교육'),
])

const KIMCHI: Video[] = [
  // 출처가 있는 영상. 수집한 영상은 설명의 [더보기]를 펼쳐야 출처가 보이는 것을 확인할 때 쓴다. 출처와 채널은 지어낸 것이다.
  { ...vod('k1', '처음 하는 김장, 순서대로', '집밥연구소', '12:34', 92_000, 5, '요리'), credit: '예시 출처: 김장일기 채널의 「우리 집 김장」(YouTube, CC BY 4.0)', license_url: 'https://creativecommons.org/licenses/by/4.0/deed.ko' },
  vod('k3', '김장 김치 보관하는 법', '살림노트', '8:05', 40_000, 365, '요리'),
  vod('k4', '김장 양념 비율 정리', '살림노트', '5:20', 110_000, 365, '요리'),
  vod('k5', '김장 배추 절이는 시간 비교', '실험실', '10:12', 21_000, 14, '요리'),
  vod('k6', '할머니의 김장 하루', '느린여행', '22:40', 310_000, 730, '연예·일상'),
  vod('k7', '혼자 하는 김장 5포기', '집밥연구소', '14:18', 77_000, 365, '요리'),
  vod('k8', '김장하고 남은 양념 쓰기', '집밥연구소', '6:55', 18_000, 365, '요리'),
]

export const VIDEOS: Video[] = sampleOnly([KIMCHI[0], ...LIVES, ...KIMCHI.slice(1), ...RECOMMENDED])
export const findVideo = (id: string | undefined) => VIDEOS.find((video) => video.video_id === id)

const pick = (...ids: string[]) => VIDEOS.filter((video) => ids.includes(video.video_id))

export const CHANNELS = sampleOnly([
  { name: '집밥연구소', live: true, news: '지금 라이브' },
  { name: '소리공방', live: false, news: '새 영상 1개' },
  { name: '개발하는 하루', live: true, news: '지금 라이브' },
  { name: '느린여행', live: false, news: '새 영상 없음' },
])
export const NEW_VIDEOS = pick('l1', 'l2', 'v1', 'v2', 'v3', 'v6', 'v8')
export const CONTINUE = sampleOnly([
  { video: KIMCHI[0], left: '5분 10초부터 · 7분 남음', watched: 0.41 },
  { video: RECOMMENDED[1], left: '3분부터 · 5분 남음', watched: 0.36 },
])
export const HISTORY = pick('k1', 'v1', 'k6', 'v2', 'v5')
export const PLAYLIST = pick('v3', 'v8')

// 알림 예시. everything은 채널의 종을 '전체'로 두었을 때만 오는 알림이다.
export type Notice = { id: string; option: NoticeOption; channel: string; text: string; when: string; important?: boolean; everything?: boolean; video: Video | undefined }
const notice = (id: string, option: NoticeOption, video: Video | undefined, when: string, text: string, more: Partial<Notice> = {}): Notice =>
  ({ id, option, video, when, text, channel: video?.channel.name ?? '', ...more })
const latest = (name: string) => VIDEOS.find((video) => video.channel.name === name && !video.live)
const uploaded = (id: string, name: string, when: string, more?: Partial<Notice>) => notice(id, 'subscriptions', latest(name), when, `${name}에서 영상을 올렸습니다: ${latest(name)?.title}`, more)
export const NOTICES: Notice[] = sampleOnly([
  notice('n1', 'subscriptions', LIVES[0], '방금', `집밥연구소에서 라이브를 시작했습니다: ${LIVES[0]?.title}`, { important: true }),
  notice('n2', 'replies', findVideo('k1'), '2시간 전', '소리찾는밤님이 내 댓글에 답글을 남겼습니다: "저도 이 부분이 도움이 됐어요."', { important: true, channel: '소리찾는밤' }),
  uploaded('n3', CHANNELS[1]?.name ?? '', '5시간 전'),
  uploaded('n4', CHANNELS[0]?.name ?? '', '1일 전', { everything: true }),
  notice('n5', 'recommended', findVideo('v5'), '2일 전', '추천 영상: 20분 전신 스트레칭'),
  uploaded('n6', CHANNELS[3]?.name ?? '', '3일 전'),
  notice('n7', 'replies', findVideo('k1'), '4일 전', '맑은하루님이 내 댓글을 좋아합니다.', { channel: '맑은하루' }),
])

// 시각 지원 화면에서 영상을 보는 동안 온 것처럼 넣는 예시 알림
export const LATE_NOTICE: Notice | undefined = USE_SAMPLE ? notice('late', 'subscriptions', findVideo('k7'), '방금', `집밥연구소에서 영상을 올렸습니다: ${findVideo('k7')?.title}`) : undefined

// 도움이 된 순서(likes)와 최신순(앞에 있을수록 최근)으로 줄을 세운다
export type Comment = { id: string; name: string; when: string; text: string; likes: number; replies?: Comment[]; at?: number; edited?: boolean; mine?: boolean; vote?: Vote | null } // at: 예시 모드에서 내가 쓴 때, vote: 내가 누른 것
export const COMMENTS: Comment[] = sampleOnly([
  { id: 'c1', name: '소리찾는밤', when: '1일 전', likes: 48, text: '효과음 자막에 "기름 튀는 소리"가 나와서 불 조절할 때를 알았어요.' },
  { id: 'c2', name: '맑은하루', when: '2일 전', likes: 132, text: '음성 해설이 재료 위치까지 알려 줘서 따라 하기 편했어요.', replies: [
    { id: 'c2-1', name: '주말엔집밥', when: '1일 전', likes: 6, text: '저도요. 화면을 안 보고도 순서를 알 수 있었어요.' },
  ] },
  { id: 'c3', name: '초보자취생', when: '2일 전', likes: 21, text: '중간에 불 줄이는 부분만 다시 보면 될 것 같아요. 고맙습니다!' },
  { id: 'c4', name: '하늘바라기', when: '3일 전', likes: 9, text: '다음 영상도 기다릴게요.' },
  { id: 'c5', name: '느긋한고양이', when: '3일 전', likes: 3, text: '설명이 차분해서 좋네요.' },
])

// 댓글을 쓴 사람. 영상을 올리지 않아도 채널 화면과 프로필 카드가 있다. 가입한 때와 구독자 수는 지어낸 값이다.
export const isCommenter = (name: string) => name === '나' || COMMENTS.some((comment) => comment.name === name || comment.replies?.some((reply) => reply.name === name))
export const profileOf = (name: string) => ({ joined: `${(hueOf(name) % 5) + 1}년 전`, subscribers: (hueOf(name) % 90) + 3 })

// 채널을 소개하는 글. 채널 API가 생기면 서버에서 받는다.
const ABOUT: Record<string, string> = {
  집밥연구소: '집에서 따라 하기 쉬운 밥과 반찬을 만듭니다.\n매주 화요일과 금요일에 새 영상을 올리고, 토요일 저녁에는 라이브로 함께 요리합니다.',
  소리공방: '악기를 처음 배우는 분을 위한 채널입니다.\n소리가 나는 원리부터 천천히 알려 드립니다.',
}
export const aboutOf = (name: string) => (USE_SAMPLE ? ABOUT[name] ?? '예시 설명입니다. 이 채널을 소개하는 글이 여기에 들어갑니다.' : null)

// 4분 12초부터 5분 30초까지의 예시 대본. 실제 해설은 I2, 자막은 I3 형식으로 받는다.
// 자막 줄은 I3(소리 자막 형식)의 이름을 따른다. dialogue 대사, sfx 효과음, bgm 배경음악. description은 음성 해설이다.
export type ScriptLine = { startMs: number; endMs: number; cueType: 'dialogue' | 'sfx' | 'bgm' | 'description'; text: string; speaker?: string; important?: boolean }
export const SCRIPT_RANGE = { fromMs: 252_000, toMs: 330_000 }
export const SCRIPT: ScriptLine[] = sampleOnly([
  { startMs: 252_000, endMs: 258_000, cueType: 'sfx', text: '물 끓는 소리' },
  { startMs: 260_000, endMs: 266_000, cueType: 'description', text: '진행자가 냄비에 면을 넣습니다.' },
  { startMs: 281_000, endMs: 286_000, cueType: 'bgm', text: '♪ 밝은 배경 음악' },
  { startMs: 286_000, endMs: 292_000, cueType: 'sfx', text: '기름 튀는 소리 · 지글지글', important: true },
  { startMs: 288_000, endMs: 293_000, cueType: 'dialogue', speaker: '진행자', text: '이제 불을 중불로 줄여 주세요.' },
  { startMs: 293_000, endMs: 299_000, cueType: 'description', text: '진행자가 팬을 살짝 기울입니다.' },
  { startMs: 297_000, endMs: 302_000, cueType: 'dialogue', speaker: '진행자', text: '노른자는 이 정도만 익히면 돼요.' },
  { startMs: 303_000, endMs: 309_000, cueType: 'sfx', text: '타이머 소리 · 삐삐', important: true },
  { startMs: 306_000, endMs: 311_000, cueType: 'dialogue', speaker: '손님', text: '냄새가 정말 좋네요.' },
  { startMs: 311_000, endMs: 317_000, cueType: 'description', text: '진행자가 달걀을 접시에 옮겨 담습니다.' },
  { startMs: 318_000, endMs: 323_000, cueType: 'dialogue', speaker: '진행자', text: '접시에 담고 후추를 뿌리면 끝입니다.' },
  { startMs: 323_000, endMs: 329_000, cueType: 'sfx', text: '박수 소리' },
])

export const LIVE_SCENE = '진행자가 배추에 양념을 바르고 있습니다.'
export const LIVE_QUESTION = '양념 비율 알려 주세요'
export const LIVE_LINES: { text: string; sound?: boolean; answer?: boolean }[] = [
  { text: '배추는 하룻밤 절였습니다.' },
  { text: '물 끓는 소리', sound: true },
  { text: '질문이 올라왔네요.' },
  { text: '간장 2, 고춧가루 3 비율입니다.', answer: true },
  { text: '많이 넣으면 텁텁해지거든요.', answer: true },
  { text: '이제 양념을 발라 볼게요.' },
  { text: '박수 소리', sound: true },
  { text: '잎 사이사이에 넣어 주세요.' },
]

export type Chat = { id?: number; name: string; text: string; amount?: number; at?: number } // id: 서버의 채팅 번호, at: 보낸 때(고정 시간을 재는 데 쓴다)
export const CHATS: Chat[] = sampleOnly([
  { name: '시청자1', text: LIVE_QUESTION },
  { name: '시청자4', text: '오늘도 잘 봤어요!', amount: 5000 },
  { name: '시청자7', text: '화면이 잘 보여요' },
  { name: '시청자2', text: '배추는 몇 포기예요?' },
  { name: '시청자6', text: '다시보기도 올라오나요?' },
])
