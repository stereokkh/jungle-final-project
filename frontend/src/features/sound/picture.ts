// 영상에서 그림이 실제로 놓인 자리. 위아래나 옆의 검은 부분은 뺀다. 플레이어의 왼쪽 위가 (0, 0)이다.
export function pictureOf(video: HTMLVideoElement, player: Element) {
  const box = video.getBoundingClientRect()
  const from = player.getBoundingClientRect()
  const scale = Math.min(box.width / (video.videoWidth || 16), box.height / (video.videoHeight || 9))
  const [width, height] = [(video.videoWidth || 16) * scale, (video.videoHeight || 9) * scale]
  return new DOMRect(box.left - from.left + (box.width - width) / 2, box.top - from.top + (box.height - height) / 2, width, height)
}
