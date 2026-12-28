import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { speak, stopSpeaking } from '../../a11y/speech'
import { sentenceOf, summaryOf } from '../../data/format'
import { pathOf, type Video } from '../../data/types'
import Icon from '../../shared/Icon'

// 추천 듣기: 무엇을 볼지 정하지 않았을 때 추천 영상을 귀로 하나씩 훑는다
export default function ListenRecommended({ videos }: { videos: Video[] }) {
  const [index, setIndex] = useState<number | null>(null)
  const playRef = useRef<HTMLAnchorElement>(null)
  const startRef = useRef<HTMLButtonElement>(null)
  const listening = index !== null

  // 누른 버튼이 사라지므로 초점을 새로 나온 버튼으로 옮긴다
  const first = useRef(true)
  useEffect(() => {
    if (first.current) {
      first.current = false
      return
    }
    ;(listening ? playRef : startRef).current?.focus()
  }, [listening])

  function listen(next: number) {
    setIndex(next)
    speak(sentenceOf(videos[next]))
  }

  if (index === null) {
    return (
      <button ref={startRef} type="button" className="listen" onClick={() => listen(0)}>
        <Icon name="sound" />추천 듣기 <span>추천 영상을 하나씩 읽어 줍니다</span>
      </button>
    )
  }
  const video = videos[index]
  return (
    <section className="listening" aria-label="추천 듣기">
      <b>추천 듣기 · {index + 1}/{videos.length}</b>
      <p>{video.title}<small>{summaryOf(video)}</small></p>
      <div className="big-buttons three">
        <Link ref={playRef} to={pathOf(video)} className="big primary"><Icon name="play" />재생</Link>
        <button type="button" className="big" onClick={() => listen((index + 1) % videos.length)}><Icon name="next" />다음</button>
        <button type="button" className="big" onClick={() => { stopSpeaking(); setIndex(null) }}><Icon name="close" />그만</button>
      </div>
    </section>
  )
}
