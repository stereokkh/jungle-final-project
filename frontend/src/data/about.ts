import { TERMS } from './terms'

// 약관과 안내 화면(/about/…). 이용약관과 개인정보는 가입할 때 보여 주는 약관(terms.ts)을 그대로 쓰고, 지금 실제로 하는 일만 더한다.
// 정식 약관, 시행일, 문의할 곳은 확정 필요.
type About = { name: string; lead: string; draft?: boolean; parts: { name: string; text: string; to?: [path: string, label: string] }[] }

const term = (id: string) => TERMS.find((item) => item.id === id)!

export const ABOUT_PAGES: Record<string, About> = {
  terms: { name: '이용약관', lead: term('service').short, draft: true, parts: term('service').details },
  privacy: {
    name: '개인정보처리방침', lead: term('privacy').short, draft: true, parts: [
      ...term('privacy').details,
      { name: '받지 않는 정보', text: '구글, 카카오, 네이버로 로그인해도 이메일, 전화번호, 생일은 받지 않습니다.' },
      { name: '이 브라우저에만 저장하는 것', text: '화면과 자막 설정, 검색 기록, 재생목록, 나중에 볼 영상, 추천에서 뺀 채널과 영상은 지금 쓰는 브라우저에만 저장됩니다. 다른 기기에서는 보이지 않습니다.' },
      { name: '기록 지우기', text: '시청 기록은 하나씩 또는 한꺼번에 지울 수 있습니다.', to: ['/library/history', '시청 기록 열기'] },
      { name: '탈퇴하기', text: '계정 메뉴의 [회원 탈퇴]를 누르면 계정, 시청 기록, 약관 동의 기록, 올린 영상을 모두 지웁니다.' },
    ],
  },
  accessibility: {
    name: '접근성 안내', lead: '보지 않고도, 듣지 않고도, 마우스 없이도 영상을 찾아 볼 수 있게 만들고 있습니다.', parts: [
      { name: '눈으로 보기 어려울 때', text: '시각 지원을 켜면 글자와 버튼이 커지고, 영상에 번호와 듣기 버튼이 붙고, 장면을 말로 설명하는 해설이 켜집니다.', to: ['/settings/visual', '시각 지원 설정 열기'] },
      { name: '소리를 듣기 어려울 때', text: '대사뿐 아니라 박수, 물 끓는 소리, 음악까지 글자로 보여 주는 자막을 고를 수 있습니다. 자막의 크기, 글자색, 배경도 바꿀 수 있습니다.', to: ['/settings/captions', '자막 설정 열기'] },
      { name: '화면을 읽기 편하게', text: '글자 크기, 고대비, 밝은 화면과 어두운 화면, 움직임 줄이기를 고를 수 있습니다.', to: ['/settings/view', '보기 설정 열기'] },
      { name: '키보드와 화면 낭독기', text: '모든 화면에서 Tab을 처음 누르면 [시각 지원 켜기](켠 뒤에는 [접근성 설정 바로가기]), 한 번 더 누르면 [본문 바로가기]가 나옵니다. 화면 제목과 목록을 구분해 두어 화면 낭독기로 건너뛰며 읽을 수 있습니다.' },
      { name: '말로 찾기', text: '검색창 옆의 마이크를 누르거나 Alt+M을 누르고 찾을 영상을 말합니다.' },
      { name: '해설과 자막', text: '해설과 자막은 AI가 만들어서 틀린 곳이 있을 수 있습니다. 영상에 따라 아직 만드는 중이거나 만들기를 기다리는 것도 있습니다.' },
      { name: '따르는 기준', text: '한국형 웹 콘텐츠 접근성 지침(KWCAG) 2.2를 먼저 따르고, 거기에 없는 항목은 웹 콘텐츠 접근성 지침(WCAG) 2.2 AA를 따릅니다. 모든 화면이 기준에 맞는지는 아직 점검하고 있습니다.' },
    ],
  },
}
