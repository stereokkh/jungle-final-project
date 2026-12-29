import { Link } from 'react-router'
import Modal from '../../a11y/Modal'
import { useApp } from '../../app/AppContext'
import { useMember } from '../../app/useMember'
import { profileOf, type Comment } from '../../data/sample'
import { channelPath } from '../../data/types'
import Avatar from '../../shared/Avatar'
import Icon from '../../shared/Icon'
import SubscribeButton from '../videos/SubscribeButton'

// 댓글의 아이콘을 누르면 나오는 짧은 프로필. 화면을 옮기지 않고 누구인지 보고, 더 보려면 [채널 보기]로 간다.
export default function ProfileCard({ name, comments, anchor, onClose }: { name: string; comments: Comment[]; anchor: HTMLElement; onClose: () => void }) {
  const { soon } = useApp()
  const member = useMember()
  const { joined, subscribers } = profileOf(name)
  const me = name === '나'
  return (
    <Modal title={`${name} 프로필`} anchor={anchor} onClose={onClose}>
      {(close) => (
        <>
          <div className="profile-card">
            <div className="profile-head">
              <Avatar name={name} />
              <p><b>{name}</b><small>가입: {joined} · 구독자 {subscribers}명</small></p>
              {!me && <button type="button" className="icon-button" aria-label={`${name} 신고`} onClick={() => { close(); member('신고하려면', () => soon('신고')) }}><Icon name="flag" /></button>}
            </div>
            <div className="profile-buttons">
              {!me && <SubscribeButton channel={name} />}
              <Link to={channelPath(name)} className="button" onClick={close}>채널 보기</Link>
            </div>
            <h3>이 영상에 쓴 댓글 {comments.length}개</h3>
            <ul role="list">{comments.slice(0, 3).map((comment) => <li key={comment.id}><small>{comment.when}</small>{comment.text}</li>)}</ul>
          </div>
          <button type="button" className="button" onClick={close}>닫기</button>
        </>
      )}
    </Modal>
  )
}
