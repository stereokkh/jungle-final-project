import { Link } from 'react-router'
import { usePage } from '../a11y/usePage'
import Icon from '../shared/Icon'
import { StateTag, StudioTitle } from './Parts'
import { COMMENTS, count, DONATIONS, LAST_LIVE, VIDEOS, WATCHED_WITH, won } from './sample'

// 스튜디오 첫 화면(Figma v0.7 「대시보드」). 손볼 것(해설·자막 상태)을 맨 앞에 두고, 방송·영상·후원·댓글을 카드로 모은다
export default function DashboardPage() {
  const titleRef = usePage('채널 대시보드')
  const fix = VIDEOS.filter((video) => video.description !== 'ready' || video.caption !== 'ready')
  const latest = VIDEOS.slice(0, 3)
  const diff = LAST_LIVE.average - LAST_LIVE.previousAverage
  return (
    <div className="studio-page">
      <StudioTitle title="채널 대시보드" titleRef={titleRef}>
        <Link to="/studio/upload" className="button primary"><Icon name="upload" />동영상 올리기</Link>
      </StudioTitle>

      <div className="card-grid">
        <section className="panel" aria-labelledby="state-title">
          <h2 id="state-title">해설⁠·⁠자막 상태</h2>
          <p className="hint">손볼 영상과 만드는 중인 영상 {fix.length}개</p>
          <ul className="row-list">
            {fix.map((video) => (
              <li key={video.id}>
                <p className="row-title">{video.title}</p>
                <div className="row-tags">
                  <StateTag kind="해설" state={video.description} percent={video.percent} />
                  <StateTag kind="자막" state={video.caption} />
                </div>
                {(video.description === 'review' || video.caption === 'review' || video.description === 'failed') && (
                  <Link to={`/studio/review/${video.id}`} className="button outline small">
                    {video.description === 'failed' ? '다시 만들고 검수하기' : '검수하기'}<span className="sr-only">: {video.title}</span>
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </section>

        <section className="panel" aria-labelledby="live-card-title">
          <h2 id="live-card-title">최근 방송</h2>
          <p className="row-title">{LAST_LIVE.title}</p>
          <p className="hint">{LAST_LIVE.date} · {LAST_LIVE.minutes}분</p>
          <dl className="stats">
            <div><dt>평균 시청자</dt><dd>{LAST_LIVE.average}명</dd></div>
            <div><dt>최고 시청자</dt><dd>{LAST_LIVE.peak}명</dd></div>
            <div><dt>채팅</dt><dd>{count(LAST_LIVE.chats)}개</dd></div>
            <div><dt>후원</dt><dd>{won(LAST_LIVE.donations)}</dd></div>
          </dl>
          <p>직전 방송보다 평균 시청자가 {diff}명 많았습니다.</p>
          <Link to="/studio/live" className="button outline small">방송 준비하기</Link>
        </section>

        <section className="panel" aria-labelledby="videos-title">
          <h2 id="videos-title">게시된 동영상</h2>
          <ul className="row-list">
            {latest.map((video) => (
              <li key={video.id}>
                <p className="row-title">{video.title}</p>
                <p className="hint">{video.date} · 조회수 {count(video.views)}회 · 댓글 {video.comments}개 · 좋아요 {count(video.likes)}개</p>
              </li>
            ))}
          </ul>
        </section>

        <section className="panel" aria-labelledby="watched-title">
          <h2 id="watched-title">해설⁠·⁠자막으로 본 사람</h2>
          <p className="hint">이번 주</p>
          <dl className="stats">
            <div><dt>해설로 본 사람</dt><dd>{WATCHED_WITH.description}명</dd><dd className="hint">지난주보다 {WATCHED_WITH.description - WATCHED_WITH.descriptionBefore}명 많음</dd></div>
            <div><dt>자막으로 본 사람</dt><dd>{WATCHED_WITH.caption}명</dd><dd className="hint">지난주보다 {WATCHED_WITH.caption - WATCHED_WITH.captionBefore}명 많음</dd></div>
          </dl>
          <p className="hint">켜고 본 사람 수만 셉니다. 누가 봤는지, 장애가 있는지는 알 수 없습니다.</p>
        </section>

        <section className="panel" aria-labelledby="donation-card-title">
          <h2 id="donation-card-title">최근 후원</h2>
          <ul className="row-list">
            {DONATIONS.slice(0, 3).map((donation) => (
              <li key={donation.id}>
                <p className="row-title">{donation.name} · {won(donation.amount)}</p>
                <p className="hint">{donation.date} · {donation.where}</p>
              </li>
            ))}
          </ul>
          <Link to="/studio/donations" className="button outline small">후원 내역 보기</Link>
        </section>

        <section className="panel" aria-labelledby="comment-card-title">
          <h2 id="comment-card-title">최근 댓글</h2>
          <ul className="row-list">
            {COMMENTS.map((comment) => (
              <li key={comment.id}>
                <p className="row-title">{comment.text}</p>
                <p className="hint">{comment.name} · {comment.when} · {comment.video}</p>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  )
}
