import { USE_SAMPLE } from './api'
import type { Video } from './types'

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

function vod(video_id: string, title: string, channel: string, length: string, view_count: number, days: number, category: string, ready = true): Video {
  const [minutes, seconds] = length.split(':').map(Number)
  return {
    video_id, title, category, view_count,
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
  vod('v4', '고양이와 함께하는 아침 루틴', '냥이네', '6:41', 450_000, 30, '일상'),
  vod('v5', '20분 전신 스트레칭', '몸튼튼', '20:10', 190_000, 4, '교육'),
  vod('v6', '서울 야경 명소 5곳', '느린여행', '9:15', 67_000, 2, '여행'),
  vod('v7', '초등 과학 실험: 화산 만들기', '실험실', '7:30', 30_000, 21, '교육'),
  vod('v8', '피아노 연주 모음 1시간', '소리공방', '60:00', 120, 0, '음악', false),
]

export const LIVES: Video[] = sampleOnly([
  live('l1', '함께 만드는 김장, 질문 받아요', '집밥연구소', 1024, '요리'),
  live('l2', '퇴근길 질문 받기', '개발하는 하루', 312, '일상'),
  live('l3', '파도 소리 들으며 공부하기', '공부방', 88, '교육'),
])

const KIMCHI: Video[] = [
  vod('k1', '처음 하는 김장, 순서대로', '집밥연구소', '12:34', 92_000, 5, '요리'),
  vod('k3', '김장 김치 보관하는 법', '살림노트', '8:05', 40_000, 365, '요리'),
  vod('k4', '김장 양념 비율 정리', '살림노트', '5:20', 110_000, 365, '요리'),
  vod('k5', '김장 배추 절이는 시간 비교', '실험실', '10:12', 21_000, 14, '요리'),
  vod('k6', '할머니의 김장 하루', '느린여행', '22:40', 310_000, 730, '일상'),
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
  { video: KIMCHI[0], left: '5분 10초부터 · 7분 남음' },
  { video: RECOMMENDED[1], left: '3분부터 · 5분 남음' },
])
export const HISTORY = pick('k1', 'v1', 'k6', 'v2', 'v5')
export const PLAYLIST = pick('v3', 'v8')

export const COMMENTS = sampleOnly([
  { name: '맑은하루', when: '2일 전', text: '음성 해설이 재료 위치까지 알려 줘서 따라 하기 편했어요.' },
  { name: '소리찾는밤', when: '1일 전', text: '효과음 자막에 "기름 튀는 소리"가 나와서 불 조절할 때를 알았어요.' },
])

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

// 재생 막대에 표시할 소리의 위치
export const SOUND_MARKS: { at: number; text: string; important?: boolean }[] = [
  { at: 42, text: '문 여는 소리' }, { at: 98, text: '물 트는 소리' }, { at: 151, text: '칼질 소리' },
  { at: 203, text: '그릇 놓는 소리' }, { at: 252, text: '물 끓는 소리' }, { at: 286, text: '기름 튀는 소리', important: true },
  { at: 352, text: '냉장고 닫는 소리' }, { at: 421, text: '믹서 소리' }, { at: 498, text: '초인종 소리', important: true },
  { at: 571, text: '웃음소리' }, { at: 655, text: '박수 소리' },
]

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

export type Chat = { name: string; text: string; amount?: number }
export const CHATS: Chat[] = [
  { name: '시청자1', text: LIVE_QUESTION },
  { name: '시청자4', text: '오늘도 잘 봤어요!', amount: 5000 },
  { name: '시청자7', text: '화면이 잘 보여요' },
  { name: '시청자2', text: '배추는 몇 포기예요?' },
  { name: '시청자6', text: '다시보기도 올라오나요?' },
]
