import { clock } from '../data/format'

const KST = { timeZone: 'Asia/Seoul' }

export const number = (value) => value.toLocaleString('ko-KR')
export const percent = (part, all) => (all ? `${((part / all) * 100).toFixed(part && part / all < 0.1 ? 1 : 0)}%` : '0%')
export const seconds = (ms) => (ms === null ? '-' : `${ms / 1000}초`)
export const perMinute = (calls, minutes) => {
  const rate = calls / minutes
  return calls && rate < 0.1 ? '0.1번 미만' : `${number(Number(rate.toFixed(rate < 10 ? 1 : 0)))}번`
}

// AI는 한 번에 1센트도 안 되는 일이 많아서 1달러보다 작으면 넷째 자리까지 보여요.
export function dollars(value, small = 4) {
  if (value === null) return '모름'
  const usd = Number(value)
  const size = Math.abs(usd)
  const digits = size > 0 && size < 1 ? small : 2
  if (size > 0 && size < 10 ** -digits) return `$${10 ** -digits} 미만`
  return `${usd < 0 ? '-' : ''}$${size.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`
}

export const awsDollars = (value) => dollars(value, 2)

export function megabytes(bytes) {
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)}GB`
  return bytes && bytes < 1e6 ? '1MB 미만' : `${number(Math.round(bytes / 1e6))}MB`
}

export const time = (at, withSeconds) =>
  new Date(at).toLocaleTimeString('ko-KR', { ...KST, hour: 'numeric', minute: '2-digit', second: withSeconds && '2-digit' })
export const day = (at) => new Date(at).toLocaleDateString('en-US', { ...KST, month: 'numeric', day: 'numeric' })
export const dayTime = (at) => `${day(at)} ${time(at)}`

// 주소만 보면 무슨 기능인지 알기 어려워서 이름을 붙여요. 여기에 없으면 주소만 보여요.
// 디스코드(backend/src/modules/stats/discord.py)의 이름과 같게 써요.
const ROUTES = {
  'GET /videos': '영상 목록',
  'GET /videos/{video_id}': '영상 정보',
  'GET /videos/{video_id}/description': '음성 해설',
  'GET /search': '검색',
  'POST /login': '로그인',
  'GET /history': '시청 기록 보기',
  'POST /history': '시청 위치 저장',
}
export const routeName = (route) => ROUTES[route] ?? route

export const PARTS = { description: '음성 해설', sound: '소리 자막', voice: '음성 인식', search: '검색' }
export const JOBS = { description: '음성 해설', captions: '소리 자막' }
export const JOB_STATES = { queued: '기다림', processing: '처리 중', done: '끝남', failed: '실패' }

const short = (value) => value.toLocaleString('ko-KR', { notation: 'compact' })
export function amount(value, unit) {
  if (unit === 'audio_ms') return `${number(Math.round(value / 6000) / 10)}분`
  return `${short(value)} ${unit === 'char' ? '자' : '토큰'}`
}

const SERVICES = {
  'Amazon Elastic Compute Cloud - Compute': '서버 (EC2)',
  'EC2 - Other': '서버 디스크·네트워크 (EC2)',
  'Amazon Virtual Private Cloud': '고정 IP (VPC)',
  'Amazon Relational Database Service': 'DB (RDS)',
  'Amazon Simple Storage Service': '영상 저장 (S3)',
  'Amazon CloudFront': '영상·화면 전송 (CloudFront)',
  'AWS Elemental MediaConvert': '영상 변환 (MediaConvert)',
  'Amazon EC2 Container Registry (ECR)': '서버 이미지 보관 (ECR)',
  'Amazon Route 53': '도메인 (Route 53)',
  'AWS Cost Explorer': '비용 조회 (Cost Explorer)',
}
export const serviceName = (name) => SERVICES[name] ?? name

// 아래는 와이어프레임 v0.7의 관리자 화면에서 써요.
const parts = (at) => Object.fromEntries(
  new Intl.DateTimeFormat('en-US', { ...KST, month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
    .formatToParts(new Date(at)).map(({ type, value }) => [type, value]),
)
export const shortTime = (at) => (({ month, day: date, hour, minute }) => `${month}/${date} ${hour}:${minute}`)(parts(at)) // 12/23 09:40
export const longDay = (at) => (({ month, day: date }) => `${month}월 ${date}일`)(parts(at))
export const longTime = (at) => (({ hour, minute }) => `${longDay(at)} ${hour}:${minute}`)(parts(at))
export const lengthOf = (video) => (video.duration_ms ? clock(Math.round(video.duration_ms / 1000)) : '길이 확인 전')

// 표에서 자릿수가 맞게 늘 넷째 자리까지 보여요. 금액을 모르면 —
export function usd(value) {
  if (value === null || value === undefined) return '—'
  const amountUsd = Number(value)
  return amountUsd > 0 && amountUsd < 0.0001 ? '$0.0001 미만' : `$${amountUsd.toLocaleString('en-US', { minimumFractionDigits: 4, maximumFractionDigits: 4 })}`
}

export const FEATURES = { description: '화면 해설', sound: '소리 자막', voice: '음성 명령', search: '검색' }
export const costOf = (parts, part) => parts.find((p) => p.part === part)
// 10분으로 환산한 금액은 해설과 자막을 모두 만든 영상만 셈해요(지표 M4).
export const isFinished = (video) => video.description_status === 'done' && (video.captions_status === 'done' || video.has_audio === false)
export const perTenMinutes = (video) => (isFinished(video) && video.duration_ms && video.cost_usd !== null ? (Number(video.cost_usd) * 600_000) / video.duration_ms : null)

export const STATUS = {
  published: { name: '공개', tone: 'good' },
  uploading: { name: '올리는 중', tone: 'busy' },
  processing: { name: '처리 중', tone: 'busy' },
  review: { name: '공개 전', tone: 'wait' },
  hidden: { name: '공개 중지됨', tone: 'warn' },
  failed: { name: '변환 실패', tone: 'fail' },
}
const TRACKS = {
  done: { name: '완료', tone: 'good' },
  processing: { name: '만드는 중', tone: 'busy' },
  queued: { name: '대기', tone: 'wait' },
  failed: { name: '실패', tone: 'fail' },
}
export const TRACK = (video) => TRACKS[video.description_status] ?? { name: '작업 전' }
export const CAPTIONS = (video) => TRACKS[video.captions_status] ?? { name: video.has_audio === false ? '소리 없음' : '작업 전' }

// 다시 처리할 것. 실패한 것이 여럿이면 앞의 것부터 해요.
export function failedOf(video) {
  if (video.status === 'failed') return video.origin === 'collected' ? null : 'convert'
  return ['description', 'captions'].find((type) => video[`${type}_status`] === 'failed') ?? null
}
