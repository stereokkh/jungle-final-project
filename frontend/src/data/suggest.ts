import type { Video } from './types'

const MOST = 10
export type Suggestion = { words: string; past: boolean } // past: 전에 찾은 말

// 검색창에 쓰는 동안 보여 줄 말. 자동완성 API가 없어서 전에 찾은 말과 받아 둔 영상의 채널·분류·제목에서 고른다.
export function suggest(query: string, searches: string[], videos: Video[]): Suggestion[] {
  const typed = query.trim().toLowerCase()
  const past = searches.filter((words) => words.toLowerCase().includes(typed)).map((words) => ({ words, past: true }))
  if (!typed) return past.slice(0, MOST)
  const names = new Set<string>()
  const add = (test: (name: string) => boolean) => {
    for (const { channel, category } of videos) for (const name of [channel.name, ...category.split('·')]) if (test(name.toLowerCase())) names.add(name)
    for (const { title } of videos) if (test(title.toLowerCase())) names.add(title)
  }
  add((name) => name.startsWith(typed))
  add((name) => name.split(/[\s#[\]()|:·,]+/).some((word) => word.startsWith(typed)) || (typed.includes(' ') && name.includes(typed)))
  const found = [...names].filter((name) => !searches.includes(name)).map((words) => ({ words, past: false }))
  return [...past, ...found].slice(0, MOST)
}
