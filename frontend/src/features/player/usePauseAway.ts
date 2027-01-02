import { useEffect } from 'react'
import { useSupport } from '../../a11y/support'
import { useApp } from '../../app/AppContext'
import { spokenTime } from '../../data/format'
import type { Player } from './types'

const FLASH = 1000 // 창을 새로 열거나 옮길 때 영상이 잠깐 가려지는 것은 떠난 것으로 치지 않는다(ms)

// 다른 탭이나 창으로 가서 영상이 보이지 않으면 멈춘다. 소리로 이어 들을 수 없는 사람이 장면과 자막을 놓치지 않게 하려는 것이다.
// 초점(blur)이 아니라 화면이 보이는지로 판단하므로, 모니터 두 대로 영상을 보면서 옆 창을 눌러도 멈추지 않는다.
// 작은 창(PIP)은 다른 창 위에 계속 보이므로 멈추지 않는다. 돌아와도 저절로 재생하지 않고 어디서 멈췄는지 알린다.
export function usePauseAway(player: Player, element: HTMLVideoElement | null) {
  const { support: { pauseAway } } = useSupport()
  const { toast } = useApp()
  useEffect(() => {
    let told = true // 돌아왔을 때 한 번만 알린다
    let at = 0
    let leftAt = 0
    const update = () => {
      if (document.hidden) {
        if (!pauseAway || player.getState().paused || (element && document.pictureInPictureElement === element)) return
        player.pause()
        at = player.getCurrentMs()
        leftAt = Date.now()
        told = false
      } else if (!told) {
        told = true
        if (Date.now() - leftAt < FLASH) return void player.play()
        toast(`화면을 떠나 ${spokenTime(Math.floor(at / 1000))}에서 멈췄습니다. 재생을 누르면 이어서 봅니다.`)
      }
    }
    const off = player.on('play', update) // 떠나 있는 동안 다음 영상이 저절로 시작되는 것도 멈춘다
    document.addEventListener('visibilitychange', update)
    return () => {
      document.removeEventListener('visibilitychange', update)
      off()
    }
  }, [player, element, pauseAway, toast])
}
