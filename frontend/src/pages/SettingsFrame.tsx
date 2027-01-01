import type { ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import { usePage } from '../a11y/usePage'
import { useIsMobile } from '../app/useIsMobile'

// 묶음 다섯 개와 알림. 주소의 마지막 이름이 key다.
export const GROUPS = {
  view: { name: '보기', title: '글자 크기와 화면 색 고르기' },
  visual: { name: '시각 지원', title: '듣기 편한 화면과 해설 고르기' },
  captions: { name: '자막', title: '자막의 종류와 모양 고르기' },
  others: { name: '나머지', title: '계정, 재생, 시청 기록과 단축키' },
  recommend: { name: '추천 관리', title: '추천에서 뺀 채널과 영상 되돌리기' },
  notifications: { name: '알림', title: '언제, 어떤 알림을 받을지 고르기' },
}
export type Group = keyof typeof GROUPS

// 묶음마다 화면을 나누는지. 휴대폰은 한 화면에 모두 보여 준다.
export const useSplitSettings = () => !useIsMobile()

// 왼쪽 메뉴 자리에 놓는 설정 메뉴
export function SettingsNav({ group }: { group: Group }) {
  const { pathname } = useLocation()
  return (
    <nav className="settings-nav" aria-label="설정 메뉴">
      <b>설정</b>
      <ul role="list">
        {Object.entries(GROUPS).map(([key, { name }]) => (
          <li key={key}><Link to={`/settings/${key}`} aria-current={key === group ? (pathname === `/settings/${key}` ? 'page' : 'true') : undefined}>{name}</Link></li>
        ))}
      </ul>
    </nav>
  )
}

// 웹: 왼쪽에 설정 메뉴, 오른쪽에 고른 묶음
export default function SettingsFrame({ group, hint, children }: { group: Group; hint: ReactNode; children: ReactNode }) {
  const { name, title } = GROUPS[group]
  const titleRef = usePage(name)
  return (
    <>
      <SettingsNav group={group} />
      <div className="settings-page">
        <h1 ref={titleRef} tabIndex={-1}><small>{name}</small> {title}</h1>
        <p className="sub">{hint}</p>
        {children}
      </div>
    </>
  )
}
