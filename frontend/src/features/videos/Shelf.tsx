import { useRef, type ReactNode } from 'react'
import { Link } from 'react-router'
import Icon from '../../shared/Icon'
import { slideBy } from '../../shared/motion'

export const SHELF = 12 // 한 칸에 보여 주는 수

// 한 줄로 놓고 옆으로 넘기는 칸. 전체는 [모두 보기]에서 본다. 다른 주소로 가면 path, 같은 화면에서 바뀌면 onAll을 준다.
export default function Shelf({ name, path, onAll, count, children }: { name: string; path?: string; onAll?: () => void; count: number; children: ReactNode }) {
  const ref = useRef<HTMLUListElement>(null)
  const move = (direction: number) => slideBy(ref.current!, direction * ref.current!.clientWidth * 0.9)
  return (
    <section className="shelf">
      <div className="shelf-head">
        <h2>{path ? <Link to={path}>{name}<Icon name="right" /></Link> : name}</h2>
        {count > 0 && (
          <>
            {/* 마우스로 넘기는 버튼. 키보드는 Tab으로 카드를 옮기면 저절로 넘어간다 */}
            {count > 4 && (
              <span className="shelf-move" aria-hidden="true">
                <button type="button" tabIndex={-1} className="icon-button" onClick={() => move(-1)}><Icon name="left" /></button>
                <button type="button" tabIndex={-1} className="icon-button" onClick={() => move(1)}><Icon name="right" /></button>
              </span>
            )}
            {path && <Link to={path} className="button outline" aria-label={`${name} 모두 보기`}>모두 보기</Link>}
            {onAll && <button type="button" className="button outline" aria-label={`${name} 모두 보기`} onClick={onAll}>모두 보기</button>}
          </>
        )}
      </div>
      {count > 0 ? <ul ref={ref} role="list" className="shelf-list">{children}</ul> : <p className="sub">담아 둔 영상이 없습니다.</p>}
    </section>
  )
}
