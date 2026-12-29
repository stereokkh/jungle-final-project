import type { ReactNode } from 'react'
import { announce } from '../a11y/announce'
import Icon from '../shared/Icon'
import { type MakeState, STATE_TEXT } from './sample'

// 화면 글자에서 「해설·자막」처럼 가운뎃점으로 이은 낱말은 가운뎃점 양옆에 보이지 않는 글자(U+2060, 줄바꿈 막기)를 넣어
// 「해설·」에서 줄이 끊기지 않게 했다. 화면 낭독기는 이 글자를 읽지 않는다.

// 스튜디오 화면 위쪽의 제목 줄: 제목 · 상태 · 오른쪽 끝 버튼
export function StudioTitle({ title, titleRef, tag, children, describedBy }: {
  title: string
  titleRef: React.RefObject<HTMLHeadingElement | null>
  tag?: string
  children?: ReactNode // 제목 오른쪽의 버튼
  describedBy?: string
}) {
  return (
    <div className="studio-title">
      <h1 ref={titleRef} tabIndex={-1} aria-describedby={describedBy}>{title}</h1>
      {tag && <span className="tag">{tag}</span>}
      {children && <div className="studio-title-actions">{children}</div>}
    </div>
  )
}

const STATE_ICON: Record<MakeState, 'check' | 'replay' | 'edit' | 'flag'> = { ready: 'check', making: 'replay', review: 'edit', failed: 'flag' }

// 해설·자막 상태. 색과 함께 그림과 글자로 보여 준다
export function StateTag({ kind, state, percent }: { kind: string; state: MakeState; percent?: number }) {
  return (
    <span className={`state state-${state}`}>
      <Icon name={STATE_ICON[state]} />
      <span><span className="state-kind">{kind}</span> {STATE_TEXT[state]}{state === 'making' && percent !== undefined && ` ${percent}%`}</span>
    </span>
  )
}

// 복사할 값(서버 주소, 영상 링크). 입력칸에 넣으면 좁은 화면에서 끝이 잘려 보여서, 줄을 바꿔 다 보이는 글자로 둔다
export function CopyValue({ id, label, value, onCopy }: { id: string; label: string; value: string; onCopy: () => void }) {
  return (
    <>
      <p className="field-label" id={`${id}-label`}>{label}</p>
      <div className="copy-row">
        <code className="copy-value" id={id} aria-labelledby={`${id}-label ${id}`}>
          {/* 줄을 바꿀 때는 / 나 . 뒤에서 바꾼다 */}
          {value.split(/(?<=[/.])/).map((part, index) => <span key={index}>{part}<wbr /></span>)}
        </code>
        <button type="button" className="button" onClick={onCopy}>복사<span className="sr-only">: {label}</span></button>
      </div>
    </>
  )
}

// 클립보드에 복사하고 결과를 알린다
export async function copyText(value: string, name: string) {
  try {
    await navigator.clipboard.writeText(value)
    announce(`${name}를 복사했습니다.`)
  } catch {
    announce(`${name}를 복사하지 못했습니다. 글자를 길게 눌러 직접 골라서 복사해 주세요.`)
  }
}
