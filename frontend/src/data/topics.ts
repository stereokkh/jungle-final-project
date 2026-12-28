import type { IconName } from '../shared/Icon'

// 메뉴의 [더보기]에 놓는 주제. 이름은 영상 정보의 category(I1)와 같다. 라이브는 주제가 아니라 화면이 따로 있다.
export const TOPICS: { name: string; icon: IconName }[] = [
  { name: '음악', icon: 'music' },
  { name: '게임', icon: 'game' },
  { name: '스포츠', icon: 'trophy' },
  { name: '요리', icon: 'food' },
  { name: '여행', icon: 'place' },
  { name: '교육', icon: 'study' },
]
export const topicPath = (name: string) => `/topic/${encodeURIComponent(name)}`
