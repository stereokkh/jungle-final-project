import { createSavedStore } from '../shared/store'

// 처음 로그인하는 사람에게 보여 주는 약관. 문구는 초안이다(#194). id는 서버와 같아야 한다(docs/interfaces/login.md).
export type Term = { id: string; name: string; short: string; required: boolean; details: { name: string; text: string }[]; page?: string } // page는 전문을 보여 주는 화면(/about/…)

export const TERMS: Term[] = [
  {
    id: 'age', name: '만 14세 이상입니다', short: '만 14세 미만은 보호자의 동의가 필요해서 아직 가입할 수 없습니다.', required: true, details: [],
  },
  {
    id: 'service', name: '이용약관', short: '영상, 댓글, 후원을 쓸 때 서로 지킬 약속입니다.', required: true, details: [
      { name: '할 수 있는 일', text: '영상과 라이브를 보고, 해설과 자막을 만들어 달라고 하고, 댓글과 채팅을 쓸 수 있습니다.' },
      { name: '하면 안 되는 일', text: '남의 영상을 허락 없이 올리거나 다른 사람을 괴롭히는 글을 쓰면 안 됩니다.' },
      { name: '그만 쓸 때', text: '언제든 탈퇴할 수 있습니다.' },
    ], page: 'terms',
  },
  {
    id: 'privacy', name: '개인정보 수집과 이용', short: '로그인을 확인하고 본 영상을 저장하는 데 씁니다.', required: true, details: [
      { name: '쓰는 곳', text: '로그인 확인, 시청 기록 저장' },
      { name: '받는 정보', text: '로그인한 회사가 알려 주는 계정 번호와 이름(아이디로 가입하면 아이디, 비밀번호, 닉네임), 시청 기록(영상, 마지막 위치, 본 시각)' },
      { name: '보관하는 기간', text: '탈퇴할 때까지' },
      { name: '동의하지 않으면', text: '로그인할 수 없습니다. 영상, 해설, 자막은 로그인하지 않아도 그대로 쓸 수 있습니다.' },
    ], page: 'privacy',
  },
  {
    id: 'news', name: '새 소식 받기', short: '새 기능과 행사 소식을 알림으로 보내 드립니다.', required: false, details: [],
  },
]

// 예시에서 이미 동의한 회사. 서버에서는 서버가 기억하고, 처음 온 사람에게만 동의를 물으라고 409로 답한다.
export const agreedWith = createSavedStore<string[]>('audivia.agreed', [])
