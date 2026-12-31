import { createShortcuts, shownKey } from '../a11y/shortcuts'
import { createSavedStore } from '../shared/store'

// 방송하는 사람을 위한 보조 기능(Figma S2 「보조 기능 켜기」, S2-1 「접근성 빠른 설정」, S9 「나를 위한 안내 방식」).
// 누구나 켤 수 있고, 켜는 이유는 묻지 않는다. 이 기기에만 저장한다(서버에 보내지 않음).
export interface Assist {
  visual: boolean // 시각 지원: 방송 중에 소리 안내 창
  hearing: boolean // 청각 지원: 방송 중에 글자 알림 창
  sound: boolean // 상태를 소리로 알림
  bigText: boolean // 상태를 큰 글자로 알림
  readChat: boolean // 채팅 듣기
  keys: boolean // 단축키를 버튼마다 보여 줌
  textSize: 'small' | 'normal' | 'large' | 'huge'
}

export const assist = createSavedStore<Assist>('studio-assist', {
  visual: false, hearing: false, sound: false, bigText: false, readChat: false, keys: false, textSize: 'normal',
})

export const flipAssist = (key: Exclude<keyof Assist, 'textSize'>) => assist.set({ ...assist.get(), [key]: !assist.get()[key] })

// 단축키. 설정(S9)에서 보여 주는 표와 방송 중 화면의 버튼이 같은 값을 쓰고, 설정에서 바꾸거나 끌 수 있다(#262).
// 채팅을 쓰는 중에도 듣는 키라 모두 Alt나 Ctrl과 함께 눌러야 한다.
// Figma의 마이크 끄기(Alt+1)와 방송 끝내기(Alt+3)는 OBS에서 하기로 해서(12/28 결정) 이 화면의 단축키에서 뺐다.
// 글자 알림 창의 두 버튼은 Figma에서 Alt+4, Alt+5인데, 시각 지원도 함께 켜면 채팅 듣기·느리게와 겹쳐서 비어 있는 Alt+1, Alt+3으로 옮겼다
const KEYS = {
  noticeOk: ['알림 확인했어요', 'Alt+1'],
  chatStop: ['채팅 멈춤', 'Alt+2'],
  noticePast: ['지난 알림 보기', 'Alt+3'],
  readChat: ['채팅 듣기', 'Alt+4'],
  slower: ['느리게 읽기', 'Alt+5'],
  faster: ['빠르게 읽기', 'Alt+6'],
  restrict: ['활동 제한', 'Alt+7'],
  remote: ['리모컨 열기', 'Alt+8'],
  assist: ['접근성 창 열기', 'Alt+9'],
  later: ['곧 답할게요', 'Alt+0'],
  now: ['지금 상황 다시 듣기', 'Alt+H'],
} as const
export type StudioKey = keyof typeof KEYS
export const studioKeys = createShortcuts<StudioKey>('studio-shortcuts', KEYS, Object.keys(KEYS) as StudioKey[])

// 단축키를 보여 주기로 했을 때만 버튼 옆에 붙이는 글자. 낭독기는 aria-keyshortcuts(shortcut)로 읽는다
export function KeyHint({ k }: { k: StudioKey }) {
  studioKeys.use()
  const key = studioKeys.keyFor(k)
  return assist.use().keys && key !== null ? <kbd className="st-kbd" aria-hidden="true">{shownKey(key)}</kbd> : null
}

// 단축키를 끈 동안에는 눌러도 동작하지 않으므로 낭독기에도 알리지 않는다
export const shortcut = (k: StudioKey) => (assist.get().keys ? studioKeys.keyFor(k) ?? undefined : undefined)
