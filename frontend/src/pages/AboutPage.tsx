import { Fragment, useRef } from 'react'
import { Link, useParams } from 'react-router'
import { fillKeys, shortcuts } from '../a11y/shortcuts'
import { usePage } from '../a11y/usePage'
import { ABOUT_PAGES, UNDECIDED, type AboutPart } from '../data/about'
import NotFoundPage from './NotFoundPage'

// 이용약관, 개인정보처리방침, 접근성 안내
export default function AboutPage() {
  const { page = '' } = useParams()
  return Object.hasOwn(ABOUT_PAGES, page) ? <About key={page} page={page} {...ABOUT_PAGES[page]} /> : <NotFoundPage />
}

// 아직 정하지 않은 곳은 색과 테두리로 눈에 띄게 한다
const Text = ({ children }: { children: string }) => fillKeys(children).split(UNDECIDED).map((part, index) => <Fragment key={index}>{index > 0 && <mark className="undecided">{UNDECIDED}</mark>}{part}</Fragment>)

function About({ page, name, lead, facts, draft, parts }: (typeof ABOUT_PAGES)[string] & { page: string }) {
  const titleRef = usePage(name)
  shortcuts.use() // 다른 탭에서 바꾼 단축키도 글에 바로 나온다
  const ref = useRef<HTMLDivElement>(null)
  // 주소의 # 뒤를 화면 주소로 쓰므로(HashRouter) 목차는 링크 대신 버튼으로 만들어 그 제목으로 초점을 옮긴다
  function go(index: number) {
    const heading = ref.current!.querySelectorAll<HTMLElement>('section > h2')[index]
    heading.focus({ preventScroll: true })
    heading.scrollIntoView({ block: 'start' })
  }
  return (
    <div ref={ref} className="page about-page">
      <nav className="about-tabs" aria-label="약관과 안내">
        {Object.entries(ABOUT_PAGES).map(([id, { name }]) => <Link key={id} to={`/about/${id}`} aria-current={id === page ? 'page' : undefined}>{name}</Link>)}
      </nav>
      <h1 ref={titleRef} tabIndex={-1}>{name}</h1>
      <p>{lead}</p>
      {draft && <p className="box">지금 보이는 글은 초안입니다. <mark className="undecided">{UNDECIDED}</mark>라고 적힌 곳은 아직 정하지 않은 내용이며, 정식 내용이 정해지면 바뀔 수 있습니다.</p>}
      <dl className="about-facts">{facts.map(([what, value]) => <div key={what}><dt>{what}</dt><dd><Text>{value}</Text></dd></div>)}</dl>
      <nav className="about-contents" aria-label="목차">
        <h2>목차</h2>
        <ul role="list">{parts.map(({ name }, index) => <li key={name}><button type="button" className="text-link" onClick={() => go(index)}>{name}</button></li>)}</ul>
      </nav>
      {parts.map((part) => <Part key={part.name} {...part} />)}
    </div>
  )
}

function Part({ name, text = [], list, table, after, to }: AboutPart) {
  return (
    <section>
      <h2 tabIndex={-1}>{name}</h2>
      {text.map((line) => <p key={line}><Text>{line}</Text></p>)}
      {list && <ul>{list.map((line) => <li key={line}><Text>{line}</Text></li>)}</ul>}
      {table && (
        <table>
          <caption className="sr-only">{name}</caption>
          <thead><tr>{table.head.map((cell) => <th key={cell} scope="col">{cell}</th>)}</tr></thead>
          <tbody>
            {table.rows.map(([first, ...rest]) => <tr key={first}><th scope="row"><Text>{first}</Text></th>{rest.map((cell, index) => <td key={index}><Text>{cell}</Text></td>)}</tr>)}
          </tbody>
        </table>
      )}
      {after && <p><Text>{after}</Text></p>}
      {to && <p><Link to={to[0]} className="text-link">{to[1]}</Link></p>}
    </section>
  )
}
