import { useState, type CSSProperties, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import Modal from '../../a11y/Modal'
import { usePage } from '../../a11y/usePage'
import { useApp } from '../../app/AppContext'
import { hueOf } from '../../data/format'
import { pathOf, type Video } from '../../data/types'
import Icon from '../../shared/Icon'
import { queue, shuffled } from '../player/mini'
import { Picture, VideoCard } from '../videos/cards'

// 재생목록 하나를 보는 화면. 왼쪽에 이름과 [모두 재생], 오른쪽에 영상 목록이 있다.
export default function PlaylistView({ name, note, videos, onRemove, onRename, onDelete }: {
  name: string
  note: string
  videos: Video[]
  onRemove: (video: Video) => void
  onRename?: (name: string) => void
  onDelete?: () => void
}) {
  const titleRef = usePage(name)
  const navigate = useNavigate()
  const { toast } = useApp()
  const [asking, setAsking] = useState<'rename' | 'delete' | null>(null)
  function play(list: Video[]) {
    queue.set({ name, videos: list, loop: false })
    navigate(pathOf(list[0]))
  }
  function remove(video: Video) {
    onRemove(video)
    toast(`${name}에서 뺐습니다.`)
    setTimeout(() => titleRef.current?.focus(), 50)
  }
  return (
    <div className="playlist">
      <div className="playlist-head">
        {videos[0] && <span className="thumbnail" style={{ '--hue': hueOf(videos[0].title) } as CSSProperties}><Picture video={videos[0]} /></span>}
        <h1 ref={titleRef} tabIndex={-1}>{name}</h1>
        <p className="sub">{note} · 영상 {videos.length}개</p>
        {videos.length > 0 && (
          <div className="playlist-play">
            <button type="button" className="button dark" onClick={() => play(videos)}><Icon name="play" />모두 재생</button>
            <button type="button" className="button" onClick={() => play(shuffled(videos))}><Icon name="shuffle" />셔플</button>
          </div>
        )}
        {(onRename || onDelete) && (
          <div className="playlist-play">
            {onRename && <button type="button" className="button plain" onClick={() => setAsking('rename')}><Icon name="edit" />이름 바꾸기</button>}
            {onDelete && <button type="button" className="button plain" onClick={() => setAsking('delete')}><Icon name="trash" />삭제</button>}
          </div>
        )}
      </div>
      <div>
        <h2 className="sr-only">영상 목록</h2>
        {videos.length === 0 && <p>담아 둔 영상이 없습니다.</p>}
        <ol role="list" className="rows small-rows">
          {videos.map((video) => <li key={video.video_id}><VideoCard video={video} row remove={{ label: `${name}에서 빼기`, run: () => remove(video) }} /></li>)}
        </ol>
      </div>
      {asking === 'rename' && (
        <Modal title="재생목록 이름 바꾸기" onClose={() => setAsking(null)}>
          {(close) => (
            <form
              className="new-list"
              onSubmit={(event: FormEvent<HTMLFormElement>) => {
                event.preventDefault()
                const next = String(new FormData(event.currentTarget).get('name')).trim()
                if (!next) return
                close()
                onRename!(next)
              }}
            >
              <label>이름<input name="name" autoFocus required maxLength={150} defaultValue={name} autoComplete="off" /></label>
              <div className="row"><button type="button" className="button plain" onClick={close}>취소</button><button type="submit" className="button primary">저장</button></div>
            </form>
          )}
        </Modal>
      )}
      {asking === 'delete' && (
        <Modal title="재생목록을 삭제할까요?" onClose={() => setAsking(null)}>
          {(close) => (
            <>
              <p>{name} 재생목록을 삭제합니다. 영상은 삭제되지 않습니다.</p>
              <div className="row"><button type="button" className="button plain" onClick={close}>취소</button><button type="button" className="button plain accent" onClick={() => { close(); onDelete!(); toast('재생목록을 삭제했습니다.') }}>삭제</button></div>
            </>
          )}
        </Modal>
      )}
    </div>
  )
}
