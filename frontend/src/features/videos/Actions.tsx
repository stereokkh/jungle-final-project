import { useSupport } from '../../a11y/support'
import { useApp } from '../../app/AppContext'
import { useAttempt } from '../../app/useAttempt'
import { useMember } from '../../app/useMember'
import type { useReactions } from '../../data/community'
import { countOf } from '../../data/format'
import { pathOf, type Video } from '../../data/types'
import { useViewer } from '../../data/ViewerProvider'
import Icon from '../../shared/Icon'

// 영상과 라이브 제목 아래의 버튼들
export default function Actions({ video, reactions, seconds }: { video: Video; reactions: ReturnType<typeof useReactions>; seconds?: number }) {
  const { saved, toggle } = useViewer()
  const { openVideoMenu, saveTo, share, toast } = useApp()
  const { support } = useSupport()
  const attempt = useAttempt()
  const member = useMember()
  const { vote } = reactions
  const choose = (next: 'like' | 'dislike') => member('영상에 반응하려면', () => void attempt(reactions.choose(next)))
  // 일반인 화면은 유튜브처럼 그림만 두고, 이름은 마우스를 올리거나 초점이 오면 보인다. 시각 지원은 글을 늘 보여 준다.
  const look = (name: string) => (support.visual ? { className: 'button' } : { className: 'icon-button filled', 'aria-label': name, 'data-tip': name })
  // 유튜브처럼 수만 보인다. 수를 모르면 "좋아요"라고 적는다.
  const likes = reactions.likes === null ? '' : countOf(reactions.likes)
  const isSaved = saved.includes(video.video_id)
  return (
    <>
      <div className="votes" role="group" aria-label="영상 평가">
        <button type="button" className="button" aria-pressed={vote === 'like'} data-tip={support.visual ? undefined : '좋아요'} aria-label={`좋아요 ${likes}`.trim()} onClick={() => choose('like')}>
          <Icon name="like" />{likes && !support.visual ? likes : `좋아요 ${likes}`.trim()}
        </button>
        <button type="button" className="button" aria-pressed={vote === 'dislike'} aria-label="싫어요" onClick={() => choose('dislike')}><Icon name="dislike" /></button>
      </div>
      <button type="button" {...look('공유')} onClick={() => share(pathOf(video), seconds)}><Icon name="share" />{support.visual && '공유'}</button>
      <button
        type="button"
        {...look('나중에 볼 영상')}
        aria-pressed={isSaved}
        onClick={() => member('영상을 담아 두려면', () => {
          toggle('saved', video.video_id)
          toast(isSaved ? '나중에 볼 영상에서 뺐습니다.' : '나중에 볼 영상에 담았습니다.', support.visual ? undefined : { label: '다른 목록에 저장', run: () => saveTo(video) })
        })}
      >
        <Icon name="saved" />{support.visual && '나중에 볼 영상'}
      </button>
      <button type="button" className="icon-button filled" aria-label="이 영상 더보기" data-tip={support.visual ? undefined : '더보기'} onClick={(event) => openVideoMenu(video, event.currentTarget, { own: true })}><Icon name={support.visual ? 'more' : 'moreAcross'} /></button>
    </>
  )
}
