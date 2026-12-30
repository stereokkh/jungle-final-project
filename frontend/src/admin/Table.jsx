import { useState } from 'react'
import { announce } from '../a11y/announce'

// columns: { name, value: 정렬할 값, show: 보여 줄 내용(없으면 value) }. 첫 칸은 줄의 이름이에요.
export default function Table({ caption, columns, rows, empty }) {
  const [sort, setSort] = useState(null) // null이면 서버가 준 순서 그대로
  if (!rows.length) return <p className="empty">{empty}</p>

  let sorted = rows
  if (sort) {
    const { value } = columns[sort.column]
    const compare = (a, b) => (typeof a === 'string' ? a.localeCompare(b, 'ko') : (a ?? -1) - (b ?? -1))
    sorted = [...rows].sort((a, b) => compare(value(a), value(b)) * (sort.down ? -1 : 1))
  }
  // 숫자는 큰 것부터, 이름은 가나다순부터 보여요.
  function change(column) {
    const down = sort?.column === column ? !sort.down : column > 0
    setSort({ column, down })
    announce(`${columns[column].name}, ${down ? '내림차순' : '오름차순'}으로 정렬했습니다.`)
  }

  return (
    <div className="scroll" role="region" aria-label={caption} tabIndex={0}>
      <table>
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            {columns.map(({ name }, i) => {
              const on = sort?.column === i
              return (
                <th scope="col" key={name} aria-sort={on ? (sort.down ? 'descending' : 'ascending') : undefined}>
                  <button className="sort" onClick={() => change(i)}>
                    {name}
                    <span aria-hidden="true">{on ? (sort.down ? ' ▼' : ' ▲') : ' ↕'}</span>
                  </button>
                </th>
              )
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row, i) => (
            <tr key={i}>
              {columns.map(({ name, value, show = value }, c) =>
                c === 0 ? <th scope="row" key={name}>{show(row)}</th> : <td key={name}>{show(row)}</td>,
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
