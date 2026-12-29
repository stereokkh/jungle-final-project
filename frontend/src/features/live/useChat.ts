import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { announce } from '../../a11y/announce'
import { ApiError, failureText, fetchLive, openChat, sendChat, sendDonation, USE_SAMPLE, type ApiChat } from '../../data/api'
import { CHATS, type Chat } from '../../data/sample'
import { session } from '../../data/session'
import { createSavedStore } from '../../shared/store'

const MOST = 200 // 화면에 남기는 채팅 수
const LONGEST_WAIT = 30_000

// 서버는 누가 썼는지 이름만 준다. 같은 이름이 있을 수 있으므로, 내가 보낸 것은 번호를 적어 두고 '나'로 보인다.
const sent = createSavedStore<string[]>('audivia.sent-chats', [])
// 로그인이 끝나 보내지 못한 글. 다시 로그인하고 돌아오면 입력칸에 넣어 준다.
export const unsent = createSavedStore('audivia.unsent-chat', { account: '', liveId: '', text: '' })

const toChat = ({ id, name, text, amount, created_at }: ApiChat): Chat => ({ id, name, text, amount: amount ?? undefined, at: Date.parse(created_at) })

const REASONS: Record<string, string> = {
  blocked_word: '쓸 수 없는 말이 들어 있어 보내지 못했습니다. 고쳐서 다시 보내 주세요.',
  login_required: '로그인이 끝나 보내지 못했습니다.',
  live_not_found: '방송이 끝나 보내지 못했습니다.',
  not_enough_points: '포인트가 모자라 후원하지 못했습니다.',
  invalid_request: '200자가 넘어 보내지 못했습니다.',
}
export const reasonOf = (error: unknown) =>
  (error instanceof ApiError && REASONS[error.code ?? '']) || `보내지 못했습니다. ${failureText(error)}`

// 방송 하나의 채팅. 받기는 WebSocket, 보내기는 일반 API로 한다(docs/interfaces/live-chat.md). 예시 모드에서는 이 화면에만 보인다.
// onGift는 보고 있는 동안 후원이 올 때마다 한 번 부른다. 내가 보낸 것도 온다.
export function useChat(liveId: string, onGift: (chat: Chat) => void) {
  const { account = '', token } = session.use() ?? {}
  sent.use() // 내가 보낸 것이 늘면 다시 그린다
  const [chats, setChats] = useState(CHATS)
  const [link, setLink] = useState<'on' | 'off' | 'ended'>('on')
  const add = (chat: Chat) => setChats((old) => (chat.id !== undefined && old.some(({ id }) => id === chat.id) ? old : [...old, chat].slice(-MOST)))

  const named = (chat: Chat) => (sent.get().includes(`${account}:${chat.id}`) ? { ...chat, name: '나' } : chat)
  const remember = ({ id }: ApiChat) => sent.set([...sent.get(), `${account}:${id}`].slice(-MOST))
  const giving = useRef<Promise<void>>(Promise.resolve()) // 보내고 있는 내 후원
  const tellGift = useEffectEvent((chat: Chat) => onGift(named(chat)))

  useEffect(() => {
    if (USE_SAMPLE) return
    let socket: WebSocket
    let timer: ReturnType<typeof setTimeout>
    let wait = 1000
    let down = false
    let left = false
    function leave() {
      left = true
      clearTimeout(timer)
      socket.onmessage = socket.onclose = null
      socket.close()
    }
    function connect() {
      socket = openChat(liveId)
      socket.onmessage = ({ data }) => {
        const message = JSON.parse(data)
        if (message.type === 'chat') {
          const chat = toChat(message.item)
          add(chat)
          // 내 후원은 답보다 여기에 먼저 온다. 답을 기다려야 내 것인지 안다.
          if (chat.amount) void giving.current.then(() => { if (!left) tellGift(chat) })
        }
        if (message.type !== 'recent') return
        setChats(message.items.map(toChat))
        wait = 1000
        if (down) announce('채팅이 다시 연결됐습니다.')
        down = false
        setLink('on')
      }
      socket.onclose = () => {
        if (!down) announce('채팅 연결이 끊겼습니다. 다시 연결하고 있습니다.') // 다시 시도할 때마다 알리지는 않는다
        down = true
        setLink('off')
        timer = setTimeout(connect, wait)
        wait = Math.min(wait * 2, LONGEST_WAIT)
        // 끝난 방송에는 연결되지 않는데 브라우저는 까닭을 알려 주지 않는다. 방송이 남아 있는지 따로 묻는다.
        fetchLive(liveId).catch((error) => {
          if (left || !(error instanceof ApiError && error.code === 'live_not_found')) return
          leave()
          setLink('ended')
          announce('방송이 끝났습니다.')
        })
      }
    }
    connect()
    return leave
  }, [liveId])

  async function send(text: string) {
    if (USE_SAMPLE) return add({ name: '나', text })
    const chat = await sendChat(token, liveId, text)
    remember(chat)
    add(toChat(chat)) // 끊겨 있는 동안에도 보낸 것은 보인다
  }
  // 남은 포인트를 돌려준다
  async function donate(amount: number, text: string) {
    const answer = sendDonation(token, liveId, amount, text)
    giving.current = answer.then(({ chat }) => remember(chat), () => {})
    const { chat, balance } = await answer
    add(toChat(chat))
    return balance
  }
  return { chats: chats.map(named), link, add, send, donate }
}
