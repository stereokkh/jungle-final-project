import { useState } from 'react'
import { announce } from '../a11y/announce'
import { day, dayTime, dollars, megabytes, number, time } from './format.js'

const count = (value) => `${number(value)}번`
const percent = (value) => `${value}%`
const API = [
  { key: 'api_calls', name: 'API 호출', show: count, least: 2 },
  { key: 'api_errors', name: '서버 오류', show: count, least: 2 },
]
const AI = [
  { key: 'ai_calls', name: 'AI 호출', show: count, least: 2 },
  { key: 'ai_cost_usd', name: 'AI 비용', show: dollars, least: 0.01 },
]
const SERVER = [
  { key: 'cpu', name: 'CPU', show: percent, top: 100 },
  { key: 'memory', name: '메모리', show: percent, top: 100 },
  { key: 'sent_bytes', name: '보낸 양', show: megabytes, least: 2e6 },
  { key: 'broadcasts', name: '방송 수', show: (value) => `${value}개`, least: 2 },
]
// 전체, 메인 서버, 라이브 서버에서 고를 수 있는 차트
const CHARTS = { all: [...API, ...AI], main: [...API, ...SERVER], live: [...SERVER].reverse() }

// 눈금이 1, 2, 5로 시작하는 깔끔한 숫자가 되게 올려요.
function roundUp(max) {
  const unit = 10 ** Math.floor(Math.log10(max))
  return [1, 2, 5, 10].find((n) => n * unit >= max) * unit
}

export default function Chart({ series, hours, target }) {
  const views = CHARTS[target]
  const [view, setView] = useState(views[0])
  const [picked, setPicked] = useState(null)
  const valuesOf = (v) => series.map((bar) => bar[v.key] ?? 0) // 서버가 꺼져 있던 때는 null이에요
  const values = valuesOf(view)
  const max = Math.max(...values)
  const top = view.top ?? roundUp(Math.max(max, view.least))
  const label = (at) => (hours === 720 ? day(at) : dayTime(at))
  const axis = (at) => (hours <= 24 ? time(at) : day(at))
  // 고르지 않았을 때는 가장 많은 때를 알려 줘요.
  const shown = picked !== null && picked < series.length ? picked : values.indexOf(max)
  const every = Math.ceil(series.length / 6)
  const textAt = (v, i) => `${label(series[i].at)} · ${series[i][v.key] === null ? '기록 없음' : v.show(series[i][v.key])}`
  function summary(v) {
    const all = valuesOf(v)
    const most = Math.max(...all)
    return most ? `가장 많은 때 · ${textAt(v, all.indexOf(most))}` : '이 기간에는 기록이 없습니다.'
  }
  const readout = picked === null ? summary(view) : textAt(view, shown)

  function move(event) {
    const last = series.length - 1
    const to = { ArrowLeft: shown - 1, ArrowDown: shown - 1, ArrowRight: shown + 1, ArrowUp: shown + 1, Home: 0, End: last }[event.key]
    if (to === undefined) return
    event.preventDefault()
    setPicked(Math.min(last, Math.max(0, to)))
  }

  return (
    <>
      <div className="choices" role="group" aria-label="차트에서 볼 것">
        {views.map((v) => (
          <button key={v.key} aria-pressed={v === view} onClick={() => { setView(v); announce(summary(v)) }}>{v.name}</button>
        ))}
      </div>
      <p className="readout">{readout}</p>
      <div className="plot">
        <div className="ticks" aria-hidden="true">
          {[top, top / 2, 0].map((tick) => <span key={tick}>{view.show === count ? number(tick) : view.show(tick)}</span>)}
        </div>
        <div
          className="bars"
          role="slider"
          tabIndex={0}
          aria-label={`${view.name} 추이. 왼쪽, 오른쪽 화살표로 시간을 옮깁니다.`}
          aria-valuemin={0}
          aria-valuemax={series.length - 1}
          aria-valuenow={shown}
          aria-valuetext={readout}
          onKeyDown={move}
          onPointerLeave={() => setPicked(null)}
          onBlur={() => setPicked(null)}
        >
          {values.map((value, i) => (
            <div key={series[i].at} className="slot" data-on={i === picked || undefined} onPointerEnter={() => setPicked(i)} onPointerDown={() => setPicked(i)}>
              <i style={{ height: `${(value / top) * 100}%`, minHeight: value ? 2 : 0 }} />
              {i % every === 0 && <span data-odd={(i / every) % 2 || undefined}>{axis(series[i].at)}</span>}
            </div>
          ))}
        </div>
      </div>
      <details>
        <summary>차트를 표로 보기</summary>
        <div className="scroll" role="region" aria-label="시간별 숫자" tabIndex={0}>
          <table>
            <thead><tr><th scope="col">시각</th>{views.map((v) => <th scope="col" key={v.key}>{v.name}</th>)}</tr></thead>
            <tbody>
              {[...series].reverse().map((bar) => (
                <tr key={bar.at}>
                  <th scope="row">{label(bar.at)}</th>
                  {views.map((v) => <td key={v.key}>{bar[v.key] === null ? '-' : v.show(bar[v.key])}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  )
}
