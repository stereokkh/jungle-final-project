import type { VoiceCommand } from '../../app/AppContext'

// 같은 뜻의 말을 한 가지로 맞춘다. 화면이 등록한 말과 들은 말을 모두 바꿔서 비교한다.
const ORDER = ['첫', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉', '열']
const COUNT = ['일', '이', '삼', '사', '오', '육', '칠', '팔', '구', '십']
const SAME: [RegExp, string | ((all: string, word: string) => string)][] = [
  [/[\s.,?!~]/g, ''],
  [new RegExp(`^(${ORDER.join('|')})번째`), (_, word) => `${ORDER.indexOf(word) + 1}번`],
  [new RegExp(`^(${COUNT.join('|')})번`), (_, word) => `${COUNT.indexOf(word) + 1}번`],
  [/^(\d+)번째/, '$1번'],
  [/^(\d+번)(거|것|꺼|영상)(를|을)?/, '$1'],
  [/^(잠깐|일시)?(멈춰|멈춤|정지|스톱|그만)(해)?(줘|주세요|줘요)?$/, '정지'],
  [/^(볼륨|소리|음량)(을|를)?(좀|더|조금)?(크게|올려|키워|높여)(해)?(줘|주세요|줘요)?$/, '볼륨크게'],
  [/^(볼륨|소리|음량)(을|를)?(좀|더|조금)?(작게|내려|줄여|낮춰)(해)?(줘|주세요|줘요)?$/, '볼륨작게'],
  [/^(10|십)초(만)?(앞|뒤)으?로(가|이동해?)?(줘|주세요|줘요)?$/, '10초$3로'],
  [/^(화면|음성)해설/, '해설'],
  [/^해설(을|를)?틀어(줘|주세요|줘요)?$/, '해설켜기'],
  [/(틀어|재생해?|보여|들려)(줘|주세요|줘요|봐)?$/, '재생'],
  [/(켜(줘|주세요|줘요)?|켜기)$/, '켜기'],
  [/(꺼(줘|주세요|줘요)?|끄기)$/, '끄기'],
]
const plain = (text: string) =>
  SAME.reduce((now, [from, to]) => (typeof to === 'string' ? now.replace(from, to) : now.replace(from, to)), text)

export function findCommand(commands: VoiceCommand[], heard: string) {
  const said = plain(heard)
  return commands.find(({ phrase }) => plain(phrase) === said)
}
