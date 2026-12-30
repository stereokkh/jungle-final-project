import { useSupport, type CaptionKind } from '../../a11y/support'
import { createStore } from '../../shared/store'
import type { Player } from './types'

// 시청 중에 잠깐 바꾼 자막 종류(대사만, 대사와 소리). 그 영상의 플레이어에만 붙고 저장하지 않는다(#153 완료 기준 2).
// 다른 영상으로 가거나 새로 고치면 설정 화면에 저장한 값으로 돌아간다. 소형 플레이어는 같은 플레이어를 넘겨받으므로 그대로 이어진다.
// 자막과 해설을 켜고 끈 것은 플레이어의 captionsOn, descriptionOn에 있다(I8). 여기에는 종류만 둔다.
let kinds = new WeakMap<Player, CaptionKind>()
const changed = createStore(0)

export function useCaptionKind(player: Player): CaptionKind {
  changed.use()
  const { support } = useSupport()
  return kinds.get(player) ?? support.captionKind
}

// 설정에서 종류를 바꾸면 영상마다 잠깐 바꾼 것을 잊고 새 설정을 따른다
export function forgetCaptionKinds() {
  kinds = new WeakMap()
  changed.set(changed.get() + 1)
}

export function setCaptionKind(player: Player, kind: CaptionKind) {
  kinds.set(player, kind)
  changed.set(changed.get() + 1)
}
