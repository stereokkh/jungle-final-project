import { useMemo } from 'react'
import { useSupport } from '../../a11y/support'
import { shownCues, shownKey } from './look'
import type { Cue } from './types'

// 자막 옵션에서 숨긴 것을 뺀 줄. 색이나 움직임만 바꾼 때에는 같은 배열을 돌려준다
export function useShownCues(cues: Cue[]) {
  const { captionLook } = useSupport().support
  const key = shownKey(captionLook)
  return useMemo(() => shownCues(cues, captionLook), [cues, key])
}
