import type { VoiceCommand } from '../../app/AppContext'

// 같은 뜻의 말을 한 가지로 맞춘다. 화면이 등록한 말과 들은 말을 모두 바꿔서 비교한다.
const ORDER = ['첫', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉', '열']
const COUNT = ['일', '이', '삼', '사', '오', '육', '칠', '팔', '구', '십']
const SAME: [RegExp, string | ((all: string, word: string) => string)][] = [
  [/[\s.,?!~]/g, ''],
  [/^(저번에|지난번에|아까|어제|최근에|전에)?(보던|봤던|보다만|본)(거|것|영상)(를|을)?(이어서)?/, '저번에보던거'],
  [new RegExp(`^(${ORDER.join('|')})번째`), (_, word) => `${ORDER.indexOf(word) + 1}번`],
  [new RegExp(`^(${COUNT.join('|')})번`), (_, word) => `${COUNT.indexOf(word) + 1}번`],
  [/^(\d+)번째/, '$1번'],
  [/^(\d+번)(거|것|꺼|영상)(를|을)?/, '$1'],
  [/^(잠깐|일시)?(멈춰|멈춤|정지|스톱|그만)(해)?(줘|주세요|줘요)?$/, '정지'],
  [/^(볼륨|소리|음량)(을|를)?(좀|더|조금)?(크게|올려|키워|높여)(해)?(줘|주세요|줘요)?$/, '볼륨크게'],
  [/^(볼륨|소리|음량)(을|를)?(좀|더|조금)?(작게|내려|줄여|낮춰)(해)?(줘|주세요|줘요)?$/, '볼륨작게'],
  [/^(10|십)초(만)?(앞|뒤)으?로(가|이동해?)?(줘|주세요|줘요)?$/, '10초$3로'],
  [/^(화면|음성)해설/, '해설'],
  [/^(해설|자막)(을|를)/, '$1'],
  [/^(해설|자막)(틀어|보여)(줘|주세요|줘요)?$/, '$1켜기'],
  [/^(음소거(를)?(해제|풀어|꺼)|소리(를)?(다시)?켜)(해)?(줘|주세요|줘요)?$/, '음소거해제'],
  [/^(음소거|소리(를)?꺼|조용히)(해)?(줘|주세요|줘요)?$/, '음소거'],
  [/^(다음|이전)(영상|거|화|회|편)(으?로)?(을|를)?(틀어|재생해?|보여|넘겨|넘어가|가)?(줘|주세요|줘요)?$/, '$1영상'],
  [/^(영상)?처음부터(다시)?(틀어|재생해?|보여)?(줘|주세요|줘요)?$/, '처음부터'],
  [/^(더|좀)?(빠르게|느리게)(해|틀어|재생해)?(줘|주세요|줘요)?$/, '$2'],
  [/(틀어|재생해?|보여|들려)(줘|주세요|줘요|봐)?$/, '재생'],
  [/(켜(줘|주세요|줘요)?|켜기)$/, '켜기'],
  [/(꺼(줘|주세요|줘요)?|끄기)$/, '끄기'],
]
const plain = (text: string) =>
  SAME.reduce((now, [from, to]) => (typeof to === 'string' ? now.replace(from, to) : now.replace(from, to)), text)

// '30'과 '삼십'을 모두 30으로
const NUMBER = '\\d+|[일이삼사오육칠팔구십백]+'
function toNumber(word: string) {
  if (/^\d+$/.test(word)) return Number(word)
  let total = 0
  let digit = 0
  for (const letter of word) {
    if (letter === '십' || letter === '백') {
      total += (digit || 1) * (letter === '십' ? 10 : 100)
      digit = 0
    } else digit = COUNT.indexOf(letter) + 1
  }
  return total + digit
}

const MOVE = new RegExp(`^(?:(${NUMBER})분)?(?:(${NUMBER})초)?만?더?(앞|뒤)으?로(?:가|이동해?|넘겨|돌려|감아)?(?:줘|주세요|줘요)?$`)
// '1분 30초 뒤로' -> -90
export function secondsOf(heard: string) {
  const [, minutes = '0', seconds = '0', way] = heard.replace(/[\s.,?!~]/g, '').match(MOVE) ?? []
  const total = toNumber(minutes) * 60 + toNumber(seconds)
  return total > 0 ? total * (way === '뒤' ? -1 : 1) : undefined
}

const RATE = /^(?:재생속도)?(\d+(?:\.\d+)?|[일이두삼사])(?:[점쩜](\d+|[일이삼사오육칠팔구]+))?배속(?:으?로)?(?:해|틀어|재생해?)?(?:줘|주세요|줘요)?[.?!]?$/
// '1.5배속', '일 점 오 배속' -> 1.5
export function rateOf(heard: string) {
  const said = heard.replace(/\s/g, '')
  if (/^(?:원래|보통)속도로?(?:해|틀어|재생해?)?(?:줘|주세요|줘요)?[.?!]?$/.test(said)) return 1
  const [, whole, part = ''] = said.match(RATE) ?? []
  if (!whole) return undefined
  const digits = (word: string) => word.replace('두', '2').replace(/[가-힣]/g, (letter) => {
    const digit = COUNT.indexOf(letter) + 1
    return digit > 0 ? String(digit) : letter
  })
  return Number(digits(whole) + (part && `.${digits(part)}`))
}

export function findCommand(commands: VoiceCommand[], heard: string): { run: () => void } | undefined {
  const said = plain(heard)
  const same = commands.find(({ phrase }) => plain(phrase) === said)
  if (same) return { run: () => same.run() }
  for (const { numberOf, run } of commands) {
    const value = numberOf?.(heard)
    if (value !== undefined) return { run: () => run(value) }
  }
}
