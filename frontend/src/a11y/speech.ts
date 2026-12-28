import { announce } from './announce'

// 사용자가 누른 뒤에만 소리 내어 읽는다. 브라우저의 한국어 음성을 쓰고, 없으면 스크린 리더에 글로 보낸다.
// 서버가 만든 해설 음성(I2)이 나오면 해설은 그 음성으로 바꾼다.
let timer: ReturnType<typeof setTimeout> | undefined
let current = 0

export function stopSpeaking() {
  current++
  clearTimeout(timer)
  window.speechSynthesis?.cancel()
}

export function speak(text: string, onEnd?: () => void) {
  if (navigator.userActivation && !navigator.userActivation.hasBeenActive) return
  stopSpeaking()
  const id = current
  const finish = () => {
    if (id !== current) return
    stopSpeaking()
    onEnd?.()
  }
  // 음성이 끝났다는 신호가 오지 않는 브라우저가 있어서, 넉넉한 시간이 지나면 끝난 것으로 본다
  const voice = window.speechSynthesis?.getVoices().find((item) => item.lang.startsWith('ko'))
  timer = setTimeout(finish, Math.max(3000, text.length * (voice ? 400 : 190)))
  if (!voice) return announce(text)

  const utterance = new SpeechSynthesisUtterance(text)
  utterance.voice = voice
  utterance.lang = 'ko-KR'
  utterance.onend = finish
  window.speechSynthesis.speak(utterance)
}
