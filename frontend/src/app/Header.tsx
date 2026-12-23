import { Link } from 'react-router'
import { useSupport } from '../a11y/support'
import Icon from '../shared/Icon'
import SearchForm from './SearchForm'
import SupportBar from './SupportBar'

type Props = {
  mobile: boolean
  navOpen: boolean
  onToggleNav: () => void
  onSoon: (name: string) => void
}

export default function Header({ mobile, navOpen, onToggleNav, onSoon }: Props) {
  const { support } = useSupport()

  const logo = <Link to="/" className="logo" aria-label="Audivia 홈">Audivia</Link>

  // 시각 지원을 켜면 화면 아래에 큰 마이크가 나오므로 여기서는 뺀다(AppLayout)
  const search = (
    <>
      <SearchForm />
      {!support.visual && (
        <button type="button" className="button soon" onClick={() => onSoon('마이크')}>
          <Icon name="mic" /> 마이크
        </button>
      )}
    </>
  )

  const account = (
    <div className="account">
      <button type="button" className="button soon" onClick={() => onSoon('만들기')}>
        <Icon name="plus" /> <span className={mobile ? 'sr-only' : undefined}>만들기</span>
      </button>
      <button type="button" className="button soon" aria-label="알림" onClick={() => onSoon('알림')}>
        <Icon name="bell" />
      </button>
      <button type="button" className="button soon" aria-label="내 계정" onClick={() => onSoon('내 계정')}>
        <Icon name="person" />
      </button>
    </div>
  )

  if (mobile) {
    return (
      <header>
        <div className="row">{logo}{account}</div>
        <SupportBar mobile />
        <div className="row">{search}</div>
      </header>
    )
  }
  return (
    <header>
      <SupportBar />
      <div className="row">
        <button type="button" className="button" aria-label="메뉴" aria-expanded={navOpen} onClick={onToggleNav}>
          <Icon name="menu" />
        </button>
        {logo}{search}{account}
      </div>
    </header>
  )
}
