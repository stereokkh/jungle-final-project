import { useState } from 'react'
import { useSupport } from '../../a11y/support'

// 자막 전체를 켜고 끈다(I8의 captionsOn, setCaptions). 청각 지원을 켠 사람에게는 처음부터 나온다.
// 대사와 효과음을 따로 켜는 것은 화면 설정(useSupport)이고, 둘 다 켜져 있을 때만 그 종류가 보인다.
export function useCaptionsOn(available: boolean) {
  const { support } = useSupport()
  const [on, setOn] = useState(support.hearing)
  const [hearing, setHearing] = useState(support.hearing)
  if (hearing !== support.hearing) {
    // 보는 중에 청각 지원을 켜거나 끄면 자막도 따라간다
    setHearing(support.hearing)
    setOn(support.hearing)
  }
  return [available && on, setOn] as const
}
