import { announce } from '../a11y/announce'
import { ApiError, failureText } from '../data/api'
import { onFailure } from '../data/ViewerProvider'
import { useApp } from './AppContext'

// 서버에 저장하는 일. 되면 done을 읽어 주고, 안 되면 까닭을 화면과 화면 낭독기로 알린다. 됐는지를 돌려준다.
// 예) if (await attempt(saved.add(text), '댓글을 올렸습니다.')) 입력 칸 비우기
export function useAttempt() {
  const { toast } = useApp()
  return async (work: Promise<unknown>, done?: string) => {
    try {
      await work
      if (done) setTimeout(() => announce(done), 100) // 창이 닫히고 초점이 돌아간 뒤에 읽는다
      return true
    } catch (error) {
      const status = error instanceof ApiError ? error.status : 0
      onFailure(error) // 로그인이 끝났으면 로그아웃하고 따로 알려 준다
      if (status !== 401) toast(status === 429 ? '너무 자주 했습니다. 잠시 뒤에 다시 시도해 주세요.' : failureText(error))
      return false
    }
  }
}
