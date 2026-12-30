// 스튜디오 화면의 예시 자료. 영상 올리기·검수 저장·방송 기록·후원 내역 API가 아직 없어서(#170)
// 이 값을 보여 준다. 실서비스에서는 화면 제목 아래에 「예시」 안내가 붙는다(ui.tsx의 ExampleNote).
// API가 생기면 같은 모양의 서버 값으로 바꾼다.

export const SAMPLE = import.meta.env.VITE_API_URL === undefined

// 해설·자막 하나의 상태. 색만으로 구분하지 않도록 화면에서는 늘 글자와 그림을 함께 보여 준다
export type MakeState = 'ready' | 'making' | 'review' | 'failed'
export const STATE_TEXT: Record<MakeState, string> = { ready: '준비됨', making: '만드는 중', review: '검수 필요', failed: '만들지 못함' }

export interface StudioVideo {
  id: string
  title: string
  date: string
  length: string
  views: number
  comments: number
  likes: number
  description: MakeState
  caption: MakeState
  percent?: number // 만드는 중일 때 몇 % 했는지
}

export const VIDEOS: StudioVideo[] = [
  { id: 'v1', title: '겨울 무 조림, 10분이면 충분해요', date: '12월 26일', length: '12:40', views: 1840, comments: 23, likes: 152, description: 'review', caption: 'ready' },
  { id: 'v2', title: '시장에서 고른 귤로 만드는 잼', date: '12월 22일', length: '8:15', views: 3210, comments: 41, likes: 287, description: 'ready', caption: 'ready' },
  { id: 'v3', title: '혼자 사는 사람의 일주일 장보기', date: '12월 19일', length: '15:02', views: 5120, comments: 66, likes: 410, description: 'making', caption: 'ready', percent: 64 },
  { id: 'v4', title: '칼 가는 법, 숫돌 처음 쓰는 분께', date: '12월 15일', length: '9:48', views: 2760, comments: 18, likes: 199, description: 'failed', caption: 'review' },
]

// 검수할 줄. unsure는 AI가 자신 없다고 표시한 줄이다
export interface Line { id: string; at: string; text: string; unsure?: boolean; sound?: boolean } // sound: 소리 자막(효과음·음악)

export const DESCRIPTION_LINES: Line[] = [
  { id: 'd1', at: '0:04', text: '나무 도마 위에 껍질을 벗긴 무 반 개가 놓여 있습니다.' },
  { id: 'd2', at: '0:31', text: '무를 손가락 두 마디 두께로 둥글게 썹니다.' },
  { id: 'd3', at: '1:12', text: '냄비 바닥에 무를 깔고 멸치 육수를 붓습니다.', unsure: true },
  { id: 'd4', at: '2:48', text: '간장, 고춧가루, 다진 마늘을 작은 그릇에 섞습니다.' },
  { id: 'd5', at: '9:55', text: '윤기가 도는 무 조림을 흰 접시에 옮겨 담습니다.', unsure: true },
]

export const CAPTION_LINES: Line[] = [
  { id: 'c1', at: '0:01', text: '[잔잔한 음악] 안녕하세요, 오늘은 무 조림을 만들어 볼게요.' },
  { id: 'c2', at: '0:22', text: '무는 겨울에 제일 달아요.' },
  { id: 'c3', at: '1:05', text: '육수는 멸치랑 다시마로 냈어요.', unsure: true },
  { id: 'c4', at: '2:40', text: '양념은 간장 세 숟가락, 고춧가루 한 숟가락이에요.' },
  { id: 'c7', at: '3:30', text: '[효과음] 기름 튀는 소리', unsure: true, sound: true },
  { id: 'c5', at: '6:18', text: '[보글보글 끓는 소리]', sound: true },
  { id: 'c8', at: '8:12', text: '[타이머 알림음]', sound: true },
  { id: 'c6', at: '9:50', text: '국물이 자작해지면 불을 꺼 주세요.' },
]

export const LAST_LIVE = {
  title: '겨울 국 끓이기, 같이 만들어요',
  date: '12월 22일 화요일',
  average: 86,
  previousAverage: 71,
  peak: 142,
  minutes: 74,
  chats: 1320,
  donations: 185000,
  subscribers: 37,
}

// 이번 주에 해설이나 자막을 켜고 본 사람 수. 누가 봤는지는 모으지 않는다
export const WATCHED_WITH = { description: 48, descriptionBefore: 39, caption: 131, captionBefore: 120 }

export interface Donation { id: string; date: string; time: string; name: string; amount: number; message: string; where: string }

export const DONATIONS: Donation[] = [
  { id: 'n1', date: '12월 26일', time: '21:14', name: '귤좋아', amount: 10000, message: '무 조림 바로 따라 해 봤어요!', where: '영상 · 겨울 무 조림' },
  { id: 'n2', date: '12월 22일', time: '20:41', name: '국물러버', amount: 50000, message: '국물 색이 정말 좋네요.', where: '방송 · 겨울 국 끓이기' },
  { id: 'n3', date: '12월 22일', time: '20:12', name: '도마소리', amount: 5000, message: '', where: '방송 · 겨울 국 끓이기' },
  { id: 'n4', date: '12월 22일', time: '19:58', name: '파송송', amount: 30000, message: '해설 덕분에 처음부터 끝까지 따라갔어요.', where: '방송 · 겨울 국 끓이기' },
  { id: 'n5', date: '12월 19일', time: '13:30', name: '장보기초보', amount: 3000, message: '장보기 목록 고마워요.', where: '영상 · 일주일 장보기' },
  { id: 'n6', date: '12월 15일', time: '22:05', name: '숫돌입문', amount: 20000, message: '', where: '영상 · 칼 가는 법' },
  { id: 'n7', date: '12월 8일', time: '18:47', name: '귤좋아', amount: 10000, message: '잼 만들었어요.', where: '방송 · 귤잼 만들기' },
]

export const COMMENTS = [
  { id: 'm1', name: '오늘도집밥', video: '겨울 무 조림, 10분이면 충분해요', text: '무가 이렇게 빨리 익는 줄 몰랐어요.', when: '2시간 전' },
  { id: 'm2', name: '시장구경', video: '시장에서 고른 귤로 만드는 잼', text: '설탕을 줄여도 잘 굳나요?', when: '어제' },
]

export interface ChatLine { id: string; name: string; text: string; me?: boolean }
export const LIVE_CHAT: ChatLine[] = [
  { id: 'l1', name: '귤좋아', text: '오늘은 무슨 국이에요?' },
  { id: 'l2', name: '파송송', text: '자막 잘 보여요!' },
  { id: 'l3', name: '국물러버', text: '소고기 무국 좋아요' },
  { id: 'l4', name: '도마소리', text: '칼질 소리 좋네요' },
]

export const LIVE_NEWS = [
  { id: 'e1', kind: '후원', text: '파송송님이 30,000원을 후원했습니다.', message: '해설 덕분에 처음부터 끝까지 따라갔어요.', when: '19:58' },
  { id: 'e2', kind: '구독', text: '새 구독자 3명', message: '', when: '19:51' },
  { id: 'e3', kind: '후원', text: '도마소리님이 5,000원을 후원했습니다.', message: '', when: '19:44' },
]

export const won = (value: number) => `${value.toLocaleString('ko-KR')}원`
export const count = (value: number) => value.toLocaleString('ko-KR')
