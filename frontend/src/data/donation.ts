// 후원. 결제는 연결하지 않았고, 시연용 결제 화면까지만 있다.
export const won = (amount: number) => `${amount.toLocaleString('ko-KR')}원`
export const STEP = 1000 // 1,000원 단위로만 보낸다
export const MOST = 100_000 // 한 번에 보낼 수 있는 가장 큰 금액

// 금액에 따라 색, 쓸 수 있는 글자 수, 채팅 위에 고정되는 시간(분)이 커진다. 유튜브 슈퍼챗의 단계를 따랐다(값은 확인 필요).
// 글자 수는 서버가 받는 200자를 넘지 않게 한다(#127).
// 색은 흰 글자나 검은 글자가 4.5:1을 넘게 골랐다.
type Tier = { from: number; back: string; text: string; letters: number; minutes: number }
const TIERS: Tier[] = [
  { from: 100_000, back: '#d00000', text: '#ffffff', letters: 200, minutes: 60 },
  { from: 50_000, back: '#c2185b', text: '#ffffff', letters: 200, minutes: 30 },
  { from: 20_000, back: '#c43e00', text: '#ffffff', letters: 200, minutes: 10 },
  { from: 10_000, back: '#ffca28', text: '#0f0f0f', letters: 200, minutes: 5 },
  { from: 5000, back: '#1de9b6', text: '#0f0f0f', letters: 150, minutes: 2 },
  { from: 2000, back: '#00e5ff', text: '#0f0f0f', letters: 50, minutes: 0 },
  { from: 1000, back: '#1e63d6', text: '#ffffff', letters: 0, minutes: 0 },
]
export const tierOf = (amount: number) => TIERS.find(({ from }) => amount >= from) ?? TIERS.at(-1)!

// 보낼 수 없는 금액이면 까닭을 알려 준다
export function wrongAmount(amount: number): string {
  if (!Number.isInteger(amount) || amount < STEP) return `${won(STEP)}부터 보낼 수 있습니다.`
  if (amount > MOST) return `한 번에 ${won(MOST)}까지 보낼 수 있습니다.`
  if (amount % STEP !== 0) return `${won(STEP)} 단위로 입력해 주세요.`
  return ''
}
// '5,000' -> 5000
export const amountOf = (text: string) => Number(text.replace(/[^\d]/g, ''))
