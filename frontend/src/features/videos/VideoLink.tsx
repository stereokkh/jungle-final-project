import type { MouseEvent } from 'react'
import { Link, useNavigate, type LinkProps } from 'react-router'
import { pathOf, type Video } from '../../data/types'

// 영상으로 가는 링크. 마우스나 손가락으로 누르면 유튜브처럼 바로 재생하고, 키보드로 열면 멈춘 채로 연다.
// 사이트는 화면 낭독기를 켰는지 알 수 없지만, 화면 낭독기는 링크를 키보드처럼 누른다(누른 횟수인 detail이 0).
// 바로 재생하면 낭독기가 제목을 읽는 소리와 영상 소리가 겹친다(KWCAG 5.4.2, #281). 재생할지는 WatchPage와 LivePage가 state.wait를 보고 정한다.
export default function VideoLink({ video, onClick, ...rest }: { video: Video } & Omit<LinkProps, 'to'>) {
  const navigate = useNavigate()
  function open(event: MouseEvent<HTMLAnchorElement>) {
    onClick?.(event)
    if (event.defaultPrevented || event.detail > 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    navigate(pathOf(video), { state: { wait: true } })
  }
  return <Link {...rest} to={pathOf(video)} onClick={open} />
}
