import { useEffect, useState } from 'react'
import type { Video } from '../../data/types'
import type { Piece } from '../player/attachHls'
import type { Cue } from './types'

// 라이브 자막(docs/interfaces/sound-caption.md의 "라이브"). 재생목록 옆의 captions.json을 되풀이해 받는다.
type Body = { talk?: boolean; parts: Record<string, number>; cues: Cue[] }

const EVERY = 2000 // 화면은 20초 늦게 나가므로 이 간격으로 받아도 제때 뜬다
const LOOK = 15_000 // 자막을 만들지 않는 방송에서 다시 찾아보는 간격
const JITTER = 80 // 자리가 이보다 적게 달라지면(ms) 그대로 둔다. 바꾸면 떠 있는 줄을 다시 그린다

// 자막의 때는 만드는 쪽이 처음 들은 소리부터 센다. 모두 by만큼 옮겨 플레이어의 시각으로 바꾼다
function shift(cue: Cue, by: number): Cue {
  return {
    ...cue,
    startMs: cue.startMs + by,
    endMs: cue.endMs + by,
    ...(cue.words && { words: cue.words.map((word) => ({ ...word, startMs: word.startMs + by, endMs: word.endMs + by, ...(word.fly && { fly: { ...word.fly, startMs: (word.fly.startMs ?? cue.startMs) + by, ...(word.fly.lastMs && { lastMs: word.fly.lastMs + by }) } }) })) }),
    ...(cue.music && { music: { ...cue.music, endMs: cue.music.endMs + by } }),
  }
}

// 바뀌지 않은 줄은 앞의 것을 그대로 쓴다. 떠 있는 줄의 움직임이 처음부터 다시 시작하지 않는다
function merge(old: Cue[], next: Cue[]) {
  const before = new Map(old.map((cue) => [cue.id, cue]))
  const out = next.map((cue) => {
    const same = before.get(cue.id)
    return same && JSON.stringify(same) === JSON.stringify(cue) ? same : cue
  })
  return out.length === old.length && out.every((cue, index) => cue === old[index]) ? old : out
}

// element가 없으면(예시 방송) 받지 않는다. found는 자막을 만들고 있는 방송인지, talk은 대사도 만드는지다
export function useLiveCaptions(video: Video, element: HTMLVideoElement | null, on: boolean) {
  const [body, setBody] = useState<Body | null>(null)
  const [by, setBy] = useState<number | null>(null)
  const [cues, setCues] = useState<Cue[]>([])
  const found = body !== null
  const url = element && video.playback_url ? new URL('captions.json', new URL(video.playback_url, location.href)).href : null

  useEffect(() => {
    if (!url || (found && !on)) return
    const stop = new AbortController()
    async function load() {
      try {
        const reply = await fetch(url!, { signal: stop.signal })
        if (reply.ok) setBody(await reply.json())
      } catch { /* 자막을 받지 못해도 방송은 그대로 나온다. 다음 차례에 다시 받는다 */ }
    }
    void load()
    const timer = setInterval(() => void load(), found ? EVERY : LOOK)
    return () => {
      clearInterval(timer)
      stop.abort()
    }
  }, [url, found, on])

  // 지금 나오는 조각의 번호로 두 시각을 맞춘다. 늦게 들어오거나 건너뛰어도 조각마다 다시 맞는다
  const [piece, setPiece] = useState<Piece | null>(null)
  useEffect(() => {
    if (!element) return
    const hear = (event: Event) => setPiece((event as CustomEvent<Piece>).detail)
    element.addEventListener('piece', hear)
    return () => element.removeEventListener('piece', hear)
  }, [element])
  useEffect(() => {
    const at = piece && body?.parts[piece.number]
    if (piece && at !== undefined && at !== null) setBy((old) => (old !== null && Math.abs(old - (piece.startMs - at)) < JITTER ? old : piece.startMs - at))
  }, [piece, body])
  useEffect(() => {
    if (body && by !== null) setCues((old) => merge(old, body.cues.map((cue) => shift(cue, by))))
  }, [body, by])
  return { cues, found, talk: body?.talk === true }
}
