import { useState } from 'react'
import { announce } from '../../a11y/announce'
import Modal from '../../a11y/Modal'
import { usePage } from '../../a11y/usePage'
import { useApp } from '../../app/AppContext'
import type { Video } from '../../data/types'
import { useViewer } from '../../data/ViewerProvider'
import Icon from '../../shared/Icon'
import { VideoCard } from '../videos/cards'
import ShowMore from '../videos/ShowMore'

const DAY = 86_400_000
const startOfDay = (time: number) => new Date(time).setHours(0, 0, 0, 0)

// 오늘, 어제, 이번 주는 요일, 그 전은 날짜
function dayName(time: number) {
  const days = Math.round((startOfDay(Date.now()) - startOfDay(time)) / DAY)
  if (days <= 0) return '오늘'
  if (days === 1) return '어제'
  return new Intl.DateTimeFormat('ko-KR', days < 7 ? { weekday: 'long' } : { month: 'long', day: 'numeric' }).format(time)
}

type Asking = 'clear' | 'pause' | 'searches'
const FAILED = '지우지 못했습니다. 다시 시도해 주세요.'

// 시청 기록. 유튜브처럼 본 날로 묶고, 옆에서 찾기·지우기·일시중지를 한다.
export default function HistoryPage({ videos }: { videos: Video[] }) {
  const titleRef = usePage('시청 기록')
  const { watchedAt, historyOn, searches, toggle, forget, toggleHistory } = useViewer()
  const { toast } = useApp()
  const [query, setQuery] = useState('')
  const [asking, setAsking] = useState<Asking | null>(null)
  const words = query.trim().toLowerCase()
  const found = videos.filter((video) => `${video.title} ${video.channel.name}`.toLowerCase().includes(words))
  const dayOf = (video: Video) => dayName(watchedAt[video.video_id] ?? 0)

  async function remove(video: Video) {
    try {
      await forget(video.video_id)
    } catch {
      return toast(FAILED) // 목록은 그대로다. 알림 줄(role=status)이라 낭독기도 읽는다
    }
    toast('시청 기록에서 삭제했습니다.')
    setTimeout(() => titleRef.current?.focus(), 50)
  }
  async function clear() {
    try {
      await forget()
    } catch {
      return toast(FAILED)
    }
    toast('시청 기록을 모두 지웠습니다.')
  }
  const questions: Record<Asking, { title: string; text: string; button: string; run: () => void }> = {
    clear: { title: '시청 기록을 모두 지울까요?', text: '홈의 추천도 처음으로 돌아갑니다. 되돌릴 수 없습니다.', button: '시청 기록 지우기', run: () => void clear() },
    pause: { title: '시청 기록을 일시중지할까요?', text: '멈춘 동안 본 영상은 기록에 남지 않고, 홈의 추천에도 쓰지 않습니다.', button: '일시중지', run: () => { toggleHistory(); toast('시청 기록을 일시중지했습니다.') } },
    searches: { title: '검색 기록을 모두 지울까요?', text: '검색창에 전에 찾은 말이 나오지 않습니다. 되돌릴 수 없습니다.', button: '검색 기록 지우기', run: () => { searches.forEach((item) => toggle('searches', item)); toast('검색 기록을 모두 지웠습니다.') } },
  }
  const question = asking && questions[asking]

  return (
    <div className="history">
      <h1 ref={titleRef} tabIndex={-1} className="list-title">시청 기록</h1>
      <aside className="history-tools" aria-label="시청 기록 관리">
        <label className="history-search"><Icon name="search" /><input type="search" aria-label="시청 기록 검색" placeholder="시청 기록 검색" value={query} onChange={(event) => setQuery(event.target.value)} onBlur={() => { if (words) announce(`시청 기록 ${found.length}개를 찾았습니다.`) }} /></label>
        <button type="button" className="button plain" disabled={videos.length === 0} onClick={() => setAsking('clear')}><Icon name="trash" />시청 기록 지우기</button>
        {historyOn
          ? <button type="button" className="button plain" onClick={() => setAsking('pause')}><Icon name="pause" />시청 기록 일시중지</button>
          : <button type="button" className="button plain" onClick={() => { toggleHistory(); toast('시청 기록을 다시 남깁니다.') }}><Icon name="play" />시청 기록 켜기</button>}
        <button type="button" className="button plain" disabled={searches.length === 0} onClick={() => setAsking('searches')}><Icon name="trash" />검색 기록 지우기</button>
      </aside>
      <div className="history-list">
        {!historyOn && <p className="box">시청 기록이 일시중지되어 있습니다.</p>}
        {found.length === 0 && <p>{words ? '맞는 영상이 없습니다.' : '시청 기록이 없습니다.'}</p>}
        <ShowMore key={words} videos={found} step={20}>
          {(shown) => [...new Set(shown.map(dayOf))].map((day) => (
            <section key={day}>
              <h2>{day}</h2>
              <ul role="list" className="rows small-rows">
                {shown.filter((video) => dayOf(video) === day).map((video) => <li key={video.video_id}><VideoCard video={video} row remove={{ label: '시청 기록에서 삭제', run: () => remove(video) }} /></li>)}
              </ul>
            </section>
          ))}
        </ShowMore>
      </div>
      {question && (
        <Modal title={question.title} onClose={() => setAsking(null)}>
          {(close) => (
            <>
              <p>{question.text}</p>
              <div className="row"><button type="button" className="button plain" onClick={close}>취소</button><button type="button" className="button plain accent" onClick={() => { close(); question.run() }}>{question.button}</button></div>
            </>
          )}
        </Modal>
      )}
    </div>
  )
}
