import { Link, useLocation, useParams } from 'react-router'
import { usePage } from '../a11y/usePage'
import Icon from '../shared/Icon'
import { CopyValue, copyText, StudioTitle } from './Parts'
import { VIDEOS } from './sample'

// 게시 완료(Figma v0.7). 무엇이 공개됐는지와 다음에 할 일을 보여 준다
export default function DonePage() {
  const { id } = useParams()
  const { state } = useLocation()
  const titleRef = usePage('게시했습니다')
  const title = (state?.title as string | undefined) ?? VIDEOS.find((video) => video.id === id)?.title ?? '새 영상'
  const reviewed = state?.review !== false
  const link = `${location.origin}${location.pathname}#/watch/${id ?? 'new'}`

  return (
    <div className="studio-page narrow-page">
      <StudioTitle title="게시했습니다" titleRef={titleRef} />
      <section className="panel" aria-labelledby="done-video">
        <div className="done-video">
          <div className="done-thumb" aria-hidden="true"><Icon name="play" /></div>
          <div>
            <h2 id="done-video">{title}</h2>
            <p className="row-tags">
              <span className="state state-ready"><Icon name="check" /><span>누구나 볼 수 있음</span></span>
              <span className="state state-ready"><Icon name="check" /><span>{reviewed ? '해설⁠·⁠자막 검수 완료' : '해설⁠·⁠자막 자동 공개'}</span></span>
            </p>
          </div>
        </div>
        <CopyValue id="done-link" label="영상 링크" value={link} onCopy={() => copyText(link, '영상 링크')} />
      </section>
      <div className="button-row">
        <Link to="/studio" className="button primary">대시보드로</Link>
        <Link to="/studio/upload" className="button outline">다른 영상 올리기</Link>
      </div>
    </div>
  )
}
