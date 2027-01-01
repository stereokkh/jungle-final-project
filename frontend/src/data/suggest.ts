import type { Video } from './types'

const MOST = 10
const LONGEST_TAG = 20 // 이보다 긴 태그는 검색어가 아니라 태그 여러 개를 붙여 쓴 것이다
export type Suggestion = { words: string; past: boolean } // past: 전에 찾은 말
type Keyword = { words: string; channels: Set<string>; named: boolean } // channels: 이 말을 쓰는 채널, named: 제목 말고 태그·채널·분류에도 있는 말

// '김치 찌개'와 '김치찌개'를 같은 말로 본다
const keyOf = (words: string) => words.toLowerCase().replace(/\s+/g, '')

// 제목에서 이어진 낱말 1~3개. '제주도 여행 브이로그'에서 '제주도', '제주도 여행', '여행 브이로그' 등이 나온다.
const phrases = (title: string) => title.split(/[^\p{L}\p{N}\s]+/u).flatMap((part) => {
  const words = part.trim().split(/\s+/)
  return words.flatMap((_, from) => [1, 2, 3].filter((size) => from + size <= words.length).map((size) => words.slice(from, from + size).join(' ')))
})

// 검색어로 쓸 만한 말. 영상을 올린 사람이 적은 태그, 채널, 분류, 시리즈 이름과 두 채널 이상의 제목에 나오는 말이다.
// 한 채널이 모든 영상에 같은 태그를 달기도 해서, 영상이 아니라 채널을 세어 여러 채널이 쓰는 말을 앞에 둔다.
function keywordsOf(videos: Video[]) {
  const keywords = new Map<string, Keyword>()
  for (const { title, channel, category, series_title, tags = [] } of videos) {
    const add = (words: string, named: boolean) => {
      const key = keyOf(words)
      if (key.length < 2) return
      const keyword = keywords.get(key) ?? { words, channels: new Set<string>(), named }
      if (words.length > keyword.words.length) keyword.words = words // 띄어 쓴 쪽이 읽기 쉽다
      keyword.named ||= named
      keyword.channels.add(channel.name)
      keywords.set(key, keyword)
    }
    for (const words of [channel.name, series_title ?? '', ...category.split('·')]) add(words.trim(), true)
    for (const words of tags.flatMap((tag) => tag.split(/[#,]/))) if (words.length <= LONGEST_TAG) add(words.trim(), true)
    for (const words of phrases(title)) add(words, false)
  }
  return [...keywords].filter(([, { channels, named }]) => named || channels.size > 1)
    .sort(([a, one], [b, other]) => other.channels.size - one.channels.size || a.length - b.length)
}

// 처음 글자를 쓸 때 한 번 만들고, 영상 목록이 바뀔 때만 다시 만든다
let made: { from: Video[]; keywords: ReturnType<typeof keywordsOf> } | null = null

// 검색창에 쓰는 동안 보여 줄 검색어. 자동완성 API가 없어서 전에 찾은 말과 받아 둔 영상의 정보에서 고른다.
// 쓴 글과 같은 말, 쓴 글로 시작하는 말, 쓴 글이 들어 있는 말의 차례다.
export function suggest(query: string, searches: string[], videos: Video[]): Suggestion[] {
  const typed = query.trim().toLowerCase()
  const past = searches.filter((words) => words.toLowerCase().includes(typed)).map((words) => ({ words, past: true }))
  if (!typed) return past.slice(0, MOST)
  if (made?.from !== videos) made = { from: videos, keywords: keywordsOf(videos) }
  const start = keyOf(typed)
  const groups: string[][] = [[], [], []]
  for (const [key, { words }] of made.keywords) {
    if (key === start) groups[0].push(words)
    else if (key.startsWith(start)) groups[1].push(words)
    else if (words.toLowerCase().includes(typed)) groups[2].push(words)
  }
  const found = groups.flat().filter((words) => !searches.includes(words)).map((words) => ({ words, past: false }))
  return [...past, ...found].slice(0, MOST)
}
