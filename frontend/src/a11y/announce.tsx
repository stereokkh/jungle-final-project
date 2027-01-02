// 화면이 바뀐 사실을 스크린 리더에게 글로 알린다. 예) announce('구독했습니다.')
// 대화 상자가 열려 있으면 스크린 리더가 그 바깥을 읽지 않으므로 대화 상자 안의 알림 영역에 쓴다.
// 전체 화면일 때도 그 바깥은 읽지 않을 수 있어서, 전체 화면이 된 플레이어 안의 알림 영역에 쓴다.
// 그 밖에는 화면 전체의 알림 영역(AppLayout)에 쓴다. 플레이어 안의 영역은 전체 화면에서만 쓴다.
// 스튜디오에서는 같은 글이 화면 아래에도 보인다(streamer.css). 이미 화면에 같은 글이 있으면 readOnly로 소리로만 알린다.
export function announce(text: string, { readOnly = false } = {}) {
  const scope = document.querySelector('dialog[open]') ?? document.fullscreenElement
  const region = scope?.querySelector('[data-announce]') ?? document.querySelector('[data-announce="page"]') ?? document.querySelector('[data-announce]')
  if (!region) return
  const line = document.createElement('p')
  line.textContent = text
  if (readOnly) line.className = 'sr-only'
  region.append(line)
  setTimeout(() => line.remove(), 5000)
}

// 창이 닫히거나 화면이 바뀌면 초점이 옮겨 가고, 화면 낭독기는 초점이 간 곳을 읽느라 바로 앞의 알림을 건너뛴다.
// 초점을 옮기는 일과 함께 알릴 때는 이만큼(ms) 뒤에 알린다.
export const AFTER_FOCUS = 500

// 알림 영역은 글이 들어오기 전부터 화면에 있어야 읽힌다. 그래서 빈 채로 미리 그려 둔다.
// page는 화면 전체의 영역이다. 대화 상자와 플레이어 안의 영역은 그 안에서만 쓴다.
export function AnnounceRegion({ page = false }: { page?: boolean }) {
  return <div className="sr-only" role="status" data-announce={page ? 'page' : ''} />
}
