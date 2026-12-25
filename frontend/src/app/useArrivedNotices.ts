import { useEffect, useRef } from 'react'
import { useLocation } from 'react-router'
import { speaking } from '../a11y/speech'
import { useSupport } from '../a11y/support'
import { useNotices } from '../data/notices'
import { nowPlaying } from '../features/player/mini'
import type { AppValue } from './AppContext'

// 시각 지원 화면에서 새로 온 알림을 언제 알릴지 정한다. 듣던 말이 끝난 뒤에 알리고, 누르던 자리는 옮기지 않는다.
// 기본 화면은 유튜브처럼 종의 숫자만 바뀐다.
export function useArrivedNotices({ toast, openDialog }: Pick<AppValue, 'toast' | 'openDialog'>) {
  const { support } = useSupport()
  const { fresh } = useNotices()
  const { pathname } = useLocation()
  const busy = speaking.use() !== null
  const playing = nowPlaying.use()
  const told = useRef(fresh.length)
  const count = fresh.length

  useEffect(() => {
    if (count <= told.current || busy) return
    const watching = /^\/(watch|live)\/./.test(pathname)
    if (playing && support.whileWatching === 'gather') return // 멈추면 다시 살펴본다
    const some = fresh.slice(0, count - told.current)
    told.current = count
    if (!support.visual || (playing && support.whileWatching === 'off')) return
    if (watching && !playing && support.whileWatching === 'gather') return // 그 화면의 HeldNotices가 개수로 보여 준다
    // 하루에 한 번 모아 받으면 라이브만 바로 알린다. 나머지는 알림 목록에 쌓인다.
    const loud = support.daily ? some.filter((notice) => notice.video?.live) : some
    if (loud.length === 0) return
    toast(loud.length === 1 ? `새 알림. ${loud[0].text}` : `새 알림 ${loud.length}개`, { label: '알림 보기', run: () => openDialog('notices') })
  }, [count, busy, playing, pathname, support, toast, openDialog])
}
