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
