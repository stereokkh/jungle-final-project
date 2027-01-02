import { createSavedStore } from '../shared/store'

// 사용자가 바꾸거나 끌 수 있는 단축키(#262). 플레이어, 마이크, 단축키 목록, 설정 화면, 접근성 안내가 모두 여기의 값을 쓴다.
// 키는 'K', 'Shift+N', 'Alt+M'처럼 적는다. 함께 누르는 키는 늘 Ctrl, Alt, Shift 순서다.
type Press = { key: string; code: string; ctrlKey: boolean; altKey: boolean; shiftKey: boolean; metaKey: boolean }

const SIGNS: Record<string, string> = {
  Comma: ',', Period: '.', Slash: '/', Equal: '+', Minus: '-', Semicolon: ';', Quote: "'", BracketLeft: '[', BracketRight: ']', Backslash: '\\', Backquote: '`',
}
// 자판마다 자리가 다른 글자는 찍히는 글자로 알아본다. +는 Shift 없이 =만 눌러도 된다
const PRINTED: Record<string, string> = { '?': 'Shift+/', '<': 'Shift+,', '>': 'Shift+.', '+': '+', '=': '+', '-': '-' }

// 글자가 찍히지 않아 어디서든 하나만 눌러도 되는 키. F1~F12 가운데 크롬, 엣지, 파이어폭스의 도움말에 쓰임이 없는 것만 받는다(2027-01-01 확인)
const ALONE = /^F[28]$/

// 누른 키. 단축키로 쓸 수 없는 키(Tab, Enter, F1 등)는 null이다.
// 한글을 쓰는 상태이거나 맥에서 Alt(Option)를 함께 누르면 다른 글자가 들어오므로, 그때는 자판의 자리(code)로 알아본다.
export function keyOf({ key, code, ctrlKey, altKey, shiftKey, metaKey }: Press): string | null {
  if (metaKey) return null
  if (!ctrlKey && !altKey && Object.hasOwn(PRINTED, key)) return PRINTED[key]
  const place = /^(?:Key|Digit)(.)$/.exec(code)?.[1] ?? SIGNS[code]
  if (ALONE.test(key)) return ctrlKey || altKey ? null : `${shiftKey ? 'Shift+' : ''}${key}`
  const base = /^[a-z\d]$/i.test(key) ? key.toUpperCase() : key.startsWith('Arrow') ? key : place ?? (Object.values(SIGNS).includes(key) ? key : null)
  return base && `${ctrlKey ? 'Ctrl+' : ''}${altKey ? 'Alt+' : ''}${shiftKey ? 'Shift+' : ''}${base}`
}

const split = (key: string) => /^((?:(?:Ctrl|Alt|Shift)\+)*)(.+)$/.exec(key)!.slice(1)
const ARROWS: Record<string, [shown: string, spoken: string]> = {
  ArrowLeft: ['←', '왼쪽 화살표'], ArrowRight: ['→', '오른쪽 화살표'], ArrowUp: ['↑', '위쪽 화살표'], ArrowDown: ['↓', '아래쪽 화살표'],
}
// 화면 낭독기는 쉼표와 마침표, 물음표를 보통 읽지 않고 넘어가므로 이름을 글로 적어 준다
const SPOKEN: Record<string, string> = { ',': '쉼표', '.': '마침표', '/': '슬래시', '+': '더하기', '-': '빼기', ';': '세미콜론', "'": '작은따옴표', '[': '여는 대괄호', ']': '닫는 대괄호', '\\': '역슬래시', '`': '백틱', '0~9': '0부터 9까지' }
export function shownKey(key: string) {
  const [held, base] = split(key)
  if (key === 'Shift+/') return '?'
  return `${held}${ARROWS[base]?.[0] ?? (base === '-' ? '−' : base)}${{ 'Shift+,': ' (<)', 'Shift+.': ' (>)' }[key] ?? ''}`
}
export function spokenKey(key: string) {
  const [held, base] = split(key)
  if (key === 'Shift+/') return '물음표'
  return `${held.replaceAll('+', ' ')}${ARROWS[base]?.[1] ?? SPOKEN[base] ?? base}`
}

// 브라우저가 이미 쓰는 키. 크롬, 엣지, 파이어폭스의 도움말에 있는 단축키를 모았다(2026-12-31 확인).
// Ctrl과 글자, 숫자를 함께 누르는 키는 세 브라우저가 거의 모두 쓰고 있어 한꺼번에 막는다.
const BROWSER = [/^Ctrl\+(Shift\+)?[A-Z\d+-]$/, /^Alt\+[DEF]$/, /^Alt\+Shift\+[ABINT]$/, /^Alt\+(Shift\+)?Arrow/]
// 화면 낭독기가 쓰는 키. NVDA는 Ctrl+Alt+화살표로 표를 옮기고 Ctrl+Alt+N으로 켜며, 맥의 VoiceOver는 Ctrl+Option을 모든 명령에 쓴다.
const READER = /^Ctrl\+Alt\+/

// 숫자 열 개를 한꺼번에 쓰는 기능의 키. 숫자 하나를 다른 기능에 주면 겹친다
const DIGITS = '0~9'
const same = (a: string, b: string) => a === b || (a === DIGITS && /^\d$/.test(b)) || (b === DIGITS && /^\d$/.test(a))

type Saved = { key?: string; off?: boolean } // 적지 않은 것은 기본값이다. key가 빈 글이면 그 키를 다른 기능에 주어 비어 있는 것이다

// everywhere는 화면 어디서나 듣는 단축키다. 글자가 찍히는 키를 주면 글을 쓰거나 말로 입력할 때 저절로 눌리므로 Alt나 Ctrl이 있어야 한다.
// 나머지는 초점이 그 안에 있을 때만 들으므로 글자 하나로도 바꿀 수 있다(KWCAG 6.1.4: 끌 수 있거나, 바꿀 수 있거나, 초점이 있을 때만 들으면 된다).
export function createShortcuts<Id extends string>(saveAs: string, all: Record<Id, readonly [name: string, first: string]>, everywhere: readonly NoInfer<Id>[]) {
  // 지금 쓰는 브라우저에만 저장한다. 계정에 저장하려면 서버에 자리가 있어야 한다
  const store = createSavedStore<Partial<Record<Id, Saved>>>(saveAs, {})
  const ids = Object.keys(all) as Id[]
  const nameOf = (id: Id) => all[id][0]
  const firstOf = (id: Id) => all[id][1]
  const chosen = (id: Id) => store.get()[id]?.key ?? firstOf(id)
  const isOff = (id: Id) => store.get()[id]?.off === true
  const isEmpty = (id: Id) => chosen(id) === ''
  const keyFor = (id: Id) => (isOff(id) ? null : chosen(id) || null) // 껐거나 비었으면 null
  const userOf = (key: string | null, except?: Id) => ids.find((id) => id !== except && key !== null && !isOff(id) && same(chosen(id), key))
  const trim = (id: Id, { key, off }: Saved): Saved => ({ ...(key !== undefined && key !== firstOf(id) && { key }), ...(off && { off }) })
  return {
    ids, nameOf, firstOf, chosen, isOff, isEmpty, keyFor, userOf,
    all: store.get,
    isEverywhere: (id: Id) => everywhere.includes(id),
    use: store.use,
    set: store.set,
    save: (id: Id, saved: Saved) => store.set({ ...store.get(), [id]: trim(id, saved) }),
    // 키를 주고, 그 키를 쓰던 기능은 비운다. 숫자 열 개를 쓰는 기능은 바꿀 수 없으므로 끈다
    give(id: Id, key: string) {
      const other = userOf(key, id)
      store.set({ ...store.get(), ...(other !== undefined && { [other]: firstOf(other) === DIGITS ? { off: true } : { key: '' } }), [id]: trim(id, { key }) })
    },
    isChanged: (id: Id) => chosen(id) !== firstOf(id),
    // 이 키를 쓸 수 없는 까닭. 쓸 수 있으면 빈 글이다. 다른 기능이 쓰는 키는 물어본 뒤 옮길 수 있으므로 여기서 막지 않는다
    problem(id: Id, key: string | null): string {
      if (key === null) return `이 키는 단축키로 쓸 수 없습니다. ${everywhere.includes(id) ? 'Alt와 글자를 함께 누르거나, F2나 F8을 누르세요.' : '글자, 숫자, 기호 가운데 하나를 누르세요.'}`
      if (key !== firstOf(id)) {
        const [held, base] = split(key)
        if (everywhere.includes(id) && (!held || held === 'Shift+') && !ALONE.test(base)) return '글자만으로는 글을 쓸 때도 눌립니다. Alt와 함께 누르세요.'
        if (!held && base in ARROWS) return '플레이어에서 5초 이동과 음량에 쓰는 키입니다. 다른 키를 누르세요.'
        if (READER.test(key)) return '화면 낭독기가 쓰는 키와 겹칩니다. 다른 키를 누르세요.'
        if (BROWSER.some((used) => used.test(key))) return '브라우저가 쓰는 키와 겹칩니다. 다른 키를 누르세요.'
      }
      return ''
    },
    // 이 키를 이미 쓰는 기능이 있으면 바꿀지 묻는 글. 없으면 빈 글이다
    question(id: Id, key: string): string {
      const other = userOf(key, id)
      if (other === undefined) return ''
      return `지금 [${nameOf(other)}]에서 쓰는 키입니다. 바꾸면 [${nameOf(other)}]${firstOf(other) === DIGITS ? '에 쓰는 숫자 키가 모두 꺼집니다' : '의 단축키는 비워집니다'}. 바꿀까요?`
    },
  }
}

export type Shortcuts<Id extends string> = ReturnType<typeof createShortcuts<Id>>

// 시청자 화면의 단축키. 플레이어의 것은 유튜브와 같고, 초점이 플레이어 안에 있을 때만 듣는다.
export const shortcuts = createShortcuts('audivia.shortcuts', {
  play: ['재생, 일시정지', 'K'],
  back: ['10초 뒤로', 'J'],
  forward: ['10초 앞으로', 'L'],
  previous: ['이전 영상', 'Shift+P'],
  next: ['다음 영상', 'Shift+N'],
  frameBack: ['이전 장면(멈췄을 때)', ','],
  frameForward: ['다음 장면(멈췄을 때)', '.'],
  slower: ['재생 속도 느리게', 'Shift+,'],
  faster: ['재생 속도 빠르게', 'Shift+.'],
  chapterBack: ['이전 챕터', 'Ctrl+ArrowLeft'],
  chapterForward: ['다음 챕터', 'Ctrl+ArrowRight'],
  numbers: ['영상의 0~90% 위치로', DIGITS], // 숫자 열 개를 함께 쓰므로 바꾸지는 못하고 끌 수만 있다
  mic: ['마이크', 'Alt+M'],
  list: ['단축키 목록 보기(플레이어 안에서)', 'Shift+/'],
  fullscreen: ['전체 화면', 'F'],
  theater: ['영화관 모드, 기본 보기', 'T'],
  mini: ['소형 플레이어', 'I'],
  mute: ['음소거', 'M'],
  captions: ['자막 켜기, 끄기', 'C'],
  description: ['해설 켜기, 끄기', 'D'],
  bigger: ['자막 크게', '+'],
  smaller: ['자막 작게', '-'],
}, ['mic'])
export type ShortcutId = (typeof shortcuts.ids)[number]

// 단축키 목록과 설정 화면에 보이는 순서. [하는 일, 키]로 적은 것은 어느 플레이어에서나 쓰는 기본 키라 바꾸지 않는다. 키가 아니면 글로 적는다.
export const SHORTCUT_GROUPS: { name: string; items: (ShortcutId | [what: string, how: string[] | string])[] }[] = [
  { name: '재생', items: [
    'play', ['재생, 일시정지(버튼이 아닌 곳에서)', ['스페이스바']], 'back', 'forward', ['5초 뒤로, 앞으로', ['ArrowLeft', 'ArrowRight']], 'previous', 'next', 'frameBack', 'frameForward', 'slower', 'faster',
    'numbers', ['영상 처음으로', ['Home']], 'chapterBack', 'chapterForward', ['누르는 동안 2배로 보기', '영상을 길게 누르기'],
  ] },
  { name: '어디서나', items: ['mic', 'list', ['영상 카드의 더보기 메뉴(카드에서)', ['Shift+F10', '메뉴 키']], ['영상 메뉴(플레이어 안에서)', ['Shift+F10', '메뉴 키']]] },
  { name: '일반', items: ['fullscreen', 'theater', 'mini', ['작은 창으로 보기(PIP)', '플레이어의 버튼'], ['음량 올리기, 내리기', ['ArrowUp', 'ArrowDown']], 'mute'] },
  { name: '자막과 해설', items: ['captions', 'description', 'bigger', 'smaller'] },
]

export const OFF = '꺼 둠'
export const EMPTY = '없음' // 그 키를 다른 기능에 주어 비어 있다
// 버튼 이름표에 적는 키. 껐으면 적지 않는다
export const tipOf = (id: ShortcutId) => { const key = shortcuts.keyFor(id); return key === null ? undefined : shownKey(key) }
// 안내 글의 {mic} 같은 자리를 지금 쓰는 키로 바꾼다
export const fillKeys = (text: string) => text.replace(/\{(\w+)\}/g, (_, id: ShortcutId) => tipOf(id) ?? (shortcuts.isOff(id) ? OFF : EMPTY))
