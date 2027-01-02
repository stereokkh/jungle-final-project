import { useEffect, useRef, useState } from 'react'
import { announce } from '../../a11y/announce'
import type { Video } from '../../data/types'
import { attachHls } from './attachHls'
import type { OwnedPlayer } from './createPlayer'
import type { Attach } from './types'
import { usePlayerState } from './usePlayerState'

const CHECK_MS = 15_000

// 라이브 해설은 원래 방송과 같은 폴더의 ad.m3u8이다. 해설을 섞고 방송 소리를 줄이는 일은 서버가 한다. 예시 영상은 null이다.
const describedUrl = ({ playback_url }: Video) => playback_url?.replace(/index\.m3u8(?=$|\?)/, 'ad.m3u8') ?? null

// 방송에 해설이 있는지. 방송 중에 생길 수 있어서 찾을 때까지 다시 묻는다. 없으면 CDN이 403으로 답한다.
export function useDescribed(video: Video) {
  const url = describedUrl(video)
  const [status, setStatus] = useState<'checking' | 'none' | 'found'>(url ? 'checking' : 'none')
  useEffect(() => {
    if (!url) return
    let timer: ReturnType<typeof setTimeout>
    let left = false
    let asking: AbortController
    const check = async () => {
      asking = new AbortController()
      timer = setTimeout(() => asking.abort(), 3000)
      const found = await fetch(url, { cache: 'no-store', signal: asking.signal }).then((response) => response.status === 200, () => false)
      clearTimeout(timer)
      if (left) return
      setStatus(found ? 'found' : 'none')
      if (!found) timer = setTimeout(check, CHECK_MS)
    }
    void check()
    return () => { left = true; asking.abort(); clearTimeout(timer) }
  }, [url])
  return status
}

// 해설을 켜면 ad.m3u8로, 끄면 원래 방송으로 바꾼다. 해설이 켜져 있는지를 돌려준다.
export function useDescribedSource(video: Video, player: OwnedPlayer, element: HTMLVideoElement | null, found: boolean) {
  const on = usePlayerState(player, (state) => state.descriptionOn) && found
  const current = useRef(false) // 지금 붙인 것이 해설 방송인지. 처음에는 원래 방송이다(createFor)
  useEffect(() => {
    if (!element || current.current === on) return
    current.current = on
    const attach = attachHls(element, on ? describedUrl(video)! : video.playback_url!, false, true)
    // 해설 방송이 끊기면 해설을 끄고 원래 방송으로 이어 간다. 다시 켜는 것은 시청자가 정한다.
    const attachDescribed: Attach = (signal, _, onQualities) => {
      let failed = false
      return attach(signal, () => {
        if (failed || signal.aborted) return
        failed = true
        player.setDescription(false)
        announce('장면 해설을 재생할 수 없어 해설 없이 방송을 이어 갑니다.')
      }, onQualities)
    }
    player.replace(on ? attachDescribed : attach)
  }, [video, player, element, on])
  return on
}
