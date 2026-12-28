import { useNavigate } from 'react-router'
import type { VoiceCommand } from '../../app/AppContext'
import { sentenceOf } from '../../data/format'
import { pathOf, type Video } from '../../data/types'

export const FIVE = 5 // 한 번에 읽는 영상의 수

// "추천 5개입니다. 1번. …. 2번. …. 번호로 골라 주세요."
export function listOf(what: string, videos: Video[], from = 1): string {
  if (videos.length === 0) return `${what}이 없습니다.`
  return `${what} ${videos.length}개입니다. ${videos.map((video, index) => `${from + index}번. ${sentenceOf(video)}`).join(' ')} 듣고 싶은 번호를 말하거나 눌러 주세요.`
}

// "3번 재생"이라고 말하면 그 번호의 영상으로 가서 바로 재생한다. 시각 지원의 시청 화면은 말로 재생을 요청했을 때만 저절로 재생한다(WatchPage).
export function usePlayCommands(videos: Video[], from = 1): VoiceCommand[] {
  const navigate = useNavigate()
  return videos.map((video, index) => ({ phrase: `${from + index}번 재생`, quiet: index > 0, run: () => { navigate(pathOf(video), { state: { play: true } }) } }))
}
