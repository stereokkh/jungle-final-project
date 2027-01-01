import { Link, useParams } from 'react-router'
import { usePage } from '../a11y/usePage'
import { ABOUT_PAGES } from '../data/about'
import NotFoundPage from './NotFoundPage'

// 이용약관, 개인정보처리방침, 접근성 안내
export default function AboutPage() {
  const { page = '' } = useParams()
  return Object.hasOwn(ABOUT_PAGES, page) ? <About key={page} {...ABOUT_PAGES[page]} /> : <NotFoundPage />
}

function About({ name, lead, draft, parts }: (typeof ABOUT_PAGES)[string]) {
  const titleRef = usePage(name)
  return (
    <div className="page about-page">
      <h1 ref={titleRef} tabIndex={-1}>{name}</h1>
      <p>{lead}</p>
      {draft && <p className="box">지금 보이는 글은 초안입니다. 정식 내용이 정해지면 바뀔 수 있습니다.</p>}
      {parts.map(({ name, text, to }) => (
        <section key={name}>
          <h2>{name}</h2>
          <p>{text}</p>
          {to && <p><Link to={to[0]} className="text-link">{to[1]}</Link></p>}
        </section>
      ))}
    </div>
  )
}
