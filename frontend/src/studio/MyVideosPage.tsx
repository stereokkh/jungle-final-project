import { useEffect, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import { announce } from '../a11y/announce'
import Modal from '../a11y/Modal'
import { usePage } from '../a11y/usePage'
import { countOf, lengthOf } from '../data/format'
import { session } from '../data/session'
import { pathOf } from '../data/types'
import { dropVideo } from '../data/videos'
import DeleteReplay from './DeleteReplay'
import { changeVideo, deleteVideo, fetchAllMine, publishVideo, uploadErrorText, type MyVideo, type StudioStatus } from './studioApi'
import { Box, Chips, Find, Page } from './ui'
import { CATEGORIES } from './UploadPage'

const STATUS: Record<StudioStatus, string> = { uploading: '올리는 중', processing: '준비 중', review: '공개 전', published: '공개 중', failed: '만들지 못함', hidden: '공개 중지됨' }
const SHOW = [['all', '전체'], ['published', '공개 중'], ['review', '공개 전'], ['making', '준비 중']] as const
type Show = (typeof SHOW)[number][0]
const matches = (status: StudioStatus, show: Show) => show === 'all' || status === show || (show === 'making' && (status === 'uploading' || status === 'processing'))

// 자막과 해설이 어디까지 됐는지(docs/ux-messages.md 3.3). 실제 상태와 다르게 말하지 않도록 나누고, 모르는 것은 만들기 전으로 본다
const TRACK_TEXT: Record<string, string> = { done: '있음', processing: '만드는 중', queued: '차례 기다리는 중', failed: '만들지 못함' }
const trackText = ({ tracks }: MyVideo) => (['captions', 'description'] as const).map((name) => `${name === 'captions' ? '자막' : '해설'} ${TRACK_TEXT[tracks[name] ?? ''] ?? '만들기 전'}`).join(' · ')
const dayOf = (at: string | null) => (at ? new Date(at).toLocaleDateString('ko-KR', { month: 'long', day: 'numeric' }) : '')

// 실서비스의 동영상 화면. 내가 올린 영상을 서버에서 받아 보고, 고치고, 공개한다(업로드 API: studioApi.ts).
// 숨기기는 서버에 아직 없어서 버튼을 두지 않고 준비 중이라고 알린다. 변환 중인 영상은 서버가 지워 주지 않아(409) [지우기]도 두지 않는다.
export default function MyVideosPage() {
  const titleRef = usePage('동영상')
  const token = session.use()?.token
  const [params] = useSearchParams()
  const [show, setShow] = useState<Show>('all')
  const [find, setFind] = useState(params.get('q') ?? '') // 위쪽 줄의 「내 채널에서 검색」으로 왔으면 그 낱말로 찾는다
  const [videos, setVideos] = useState<MyVideo[] | null>(null)
  const [problem, setProblem] = useState('')
  const [tries, setTries] = useState(0)
  const [editing, setEditing] = useState<MyVideo | null>(null)
  const [publishing, setPublishing] = useState('')
  const [deleting, setDeleting] = useState<{ video: MyVideo; opener: HTMLElement } | null>(null)

  useEffect(() => { setFind(params.get('q') ?? '') }, [params])
  useEffect(() => {
    if (!token) return
    let current = true
    setProblem('')
    fetchAllMine().then((next) => { if (current) setVideos(next) }, (error) => { if (current) setProblem(uploadErrorText(error)) })
    return () => { current = false }
  }, [token, tries])

  // 고치거나 공개한 답으로 그 줄만 바꾼다
  const put = (next: MyVideo) => setVideos((old) => old && old.map((video) => (video.video_id === next.video_id ? next : video)))
  async function publish(video: MyVideo) {
    if (publishing) return
    setPublishing(video.video_id)
    try {
      put(await publishVideo(video.video_id))
      announce(`“${video.title}”을 공개했습니다.`)
    } catch (error) {
      announce(uploadErrorText(error), { readOnly: true })
      setProblem(uploadErrorText(error))
    } finally {
      setPublishing('')
    }
  }

  const upload = <Link to="/studio/upload" className="button primary">영상 올리기</Link>
  if (!token) {
    return <Page title="동영상" titleRef={titleRef} real><p>로그인하면 내가 올린 영상을 보고 고칠 수 있습니다.</p><Link to="/login" state={{ from: '/studio/content/videos' }} className="button primary">로그인</Link></Page>
  }
  const list = (videos ?? []).filter((video) => video.title.includes(find.trim()) && matches(video.status, show))
  return (
    <Page title="동영상" titleRef={titleRef} sub="내가 올린 영상을 보고 고쳐요." actions={upload} real>
      <div className="st-filters">
        <Chips label="보기" shown options={SHOW} value={show} onChange={setShow} />
        <Find label="제목으로 찾기" value={find} onChange={setFind} />
      </div>
      <Box title={videos ? `영상 목록 ${countOf(list.length)}개` : '영상 목록'} className="st-focus">
        {problem && <p className="st-error" role="alert">{problem} <button type="button" className="button st-outline" onClick={() => setTries(tries + 1)}>다시 시도</button></p>}
        {!videos && !problem && <p role="status">영상을 불러오고 있습니다.</p>}
        {videos && list.length === 0 && <p className="st-hint">{videos.length === 0 ? '아직 올린 영상이 없어요. [영상 올리기]로 첫 영상을 올려 보세요.' : '찾는 영상이 없어요.'}</p>}
        {list.length > 0 && (
          <div className="st-scroll">
            <table className="st-table">
              <thead><tr><th scope="col">제목</th><th scope="col">공개 상태</th><th scope="col">자막·해설</th><th scope="col"><span className="sr-only">할 일</span></th></tr></thead>
              <tbody>
                {list.map((video) => (
                  <tr key={video.video_id}>
                    <th scope="row" data-label="제목">
                      <span className="st-title-cell">
                        <span className="st-thumb" aria-hidden="true">{video.thumbnail_url && <img src={video.thumbnail_url} alt="" loading="lazy" onError={(event) => { event.currentTarget.hidden = true }} />}</span>
                        <span>{video.title}<small className="st-hint">{[dayOf(video.published_at), video.duration_ms ? lengthOf(video) : '', `조회수 ${countOf(video.view_count)}회`].filter(Boolean).join(' · ')}</small></span>
                      </span>
                    </th>
                    <td data-label="공개 상태">{STATUS[video.status]}{video.status === 'failed' && video.fail_reason && <small className="st-hint"> {video.fail_reason}</small>}{video.status === 'hidden' && <small className="st-hint"> 운영자가 공개를 멈췄습니다. 다시 공개하려면 운영자에게 문의해 주세요.</small>}</td>
                    <td data-label="자막·해설">{trackText(video)}</td>
                    <td><div className="st-cells">
                      {video.status === 'published' && <Link to={pathOf(video)} className="button st-outline">보기<span className="sr-only">: {video.title}</span></Link>}
                      {video.status === 'review' && <button type="button" className="button st-blue-line" aria-disabled={publishing === video.video_id} onClick={() => void publish(video)}>공개하기<span className="sr-only">: {video.title}</span></button>}
                      <button type="button" className="button" onClick={() => setEditing(video)}>고치기<span className="sr-only">: {video.title}</span></button>
                      {video.status !== 'processing' && <button type="button" className="button st-danger" onClick={(event) => setDeleting({ video, opener: event.currentTarget })}>지우기<span className="sr-only">: {video.title}</span></button>}
                    </div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="st-hint">방송의 다시보기도 여기에서 지울 수 있습니다. 준비 중인 영상은 준비가 끝난 뒤에 지울 수 있습니다. 숨기기는 준비 중입니다.</p>
      </Box>
      {deleting && (
        <DeleteReplay
          title={deleting.video.title}
          opener={deleting.opener}
          send={() => deleteVideo(deleting.video.video_id)}
          onDelete={() => { setVideos((old) => old && old.filter((video) => video.video_id !== deleting.video.video_id)); dropVideo(deleting.video.video_id) }}
          onClose={() => setDeleting(null)}
        />
      )}
      {editing && <Edit video={editing} onSaved={put} onClose={() => setEditing(null)} />}
    </Page>
  )
}

function Edit({ video, onSaved, onClose }: { video: MyVideo; onSaved: (video: MyVideo) => void; onClose: () => void }) {
  const [title, setTitle] = useState(video.title)
  const [about, setAbout] = useState(video.description)
  const [category, setCategory] = useState(video.category)
  const [problem, setProblem] = useState('')
  const [sending, setSending] = useState(false)
  const names = CATEGORIES.map((name) => name.replace(/\u2060/g, ''))
  async function save(event: FormEvent, close: () => void) {
    event.preventDefault()
    if (sending) return
    if (!title.trim()) return setProblem('제목을 입력해 주세요.')
    setSending(true)
    try {
      onSaved(await changeVideo(video.video_id, { title: title.trim(), description: about, category }))
      close()
      setTimeout(() => announce('영상 정보를 저장했습니다.'), 100)
    } catch (error) {
      setProblem(uploadErrorText(error))
      setSending(false)
    }
  }
  return (
    <Modal title="영상 고치기" onClose={onClose}>
      {(close) => (
        <form onSubmit={(event) => void save(event, close)} noValidate>
          {problem && <p className="st-error" role="alert">{problem}</p>}
          <label className="st-field"><span>제목 (필수)</span><input className="st-text" value={title} maxLength={100} aria-invalid={!!problem && !title.trim()} onChange={(event) => setTitle(event.target.value)} /></label>
          <label className="st-field"><span>설명</span><textarea className="st-text st-area" rows={5} value={about} maxLength={5000} onChange={(event) => setAbout(event.target.value)} /></label>
          <label className="st-field"><span>분류</span><select className="st-text" value={category} onChange={(event) => setCategory(event.target.value)}>{(names.includes(category) ? names : [category, ...names]).map((name) => <option key={name}>{name}</option>)}</select></label>
          <div className="row">
            <button type="button" className="button" onClick={close}>닫기</button>
            <button type="submit" className="button primary" aria-disabled={sending}>저장</button>
          </div>
        </form>
      )}
    </Modal>
  )
}
