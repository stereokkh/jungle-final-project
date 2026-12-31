import { announce } from '../a11y/announce'
import { useAction, useLoad } from './api.js'
import { lengthOf, usd } from './format.js'
import { Button, Dialog, Failure } from './ui.jsx'

const TEXTS = {
  convert: { title: '영상을 다시 변환할까요?', what: '변환을 처음부터 다시 합니다. 끝나면 화면 해설과 자막도 만듭니다.', warn: '변환과 AI 비용이 다시 듭니다.', done: '다시 변환합니다.' },
  description: { title: '화면 해설을 다시 만들까요?', what: '화면 해설 작업만 다시 처리합니다. 자막은 그대로 둡니다.', warn: 'AI를 다시 부르므로 비용이 다시 듭니다.', done: '화면 해설을 다시 만듭니다.' },
  captions: { title: '자막을 다시 만들까요?', what: '자막 작업만 다시 처리합니다. 화면 해설은 그대로 둡니다.', warn: 'AI를 다시 부르므로 비용이 다시 듭니다.', done: '자막을 다시 만듭니다.' },
}

// after: 다시 처리한 뒤 이어서 부를 것. 신고 화면이 신고를 끝낼 때 써요.
export default function Retry({ video, type, after = [], reload, onClose }) {
  const { title, what, warn, done } = TEXTS[type]
  const { data } = useLoad(`/admin/costs/${encodeURIComponent(video.video_id)}`)
  const { run, error } = useAction(reload)
  return (
    <Dialog title={title} onClose={onClose}>
      {(close) => {
        async function again() {
          if (!await run([[`/admin/videos/${encodeURIComponent(video.video_id)}/retry`, { type }], ...after])) return
          close()
          announce(done) // 창 안에서 알리면 창과 함께 사라져서, 닫은 뒤에 알려요
        }
        return <>
          <p>{video.title}{video.duration_ms && ` (${lengthOf(video)})`}의 {what}</p>
          <div className="caution">
            <b>{warn}</b>
            <p>이 영상에 지금까지 든 비용은 {!data ? '확인하는 중입니다.' : data.calls ? `${usd(data.cost_usd ?? 0)}입니다.` : '없습니다.'}</p>
          </div>
          <Failure error={error} />
          <div className="actions">
            <Button onClick={close}>취소</Button>
            <Button look="primary" onClick={again}>다시 처리하기</Button>
          </div>
        </>
      }}
    </Dialog>
  )
}
