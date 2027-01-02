import { useState } from 'react'
import { announce } from '../a11y/announce'
import ShortcutButtons from '../a11y/ShortcutButtons'
import ShortcutKey from '../a11y/ShortcutKey'
import { usePage } from '../a11y/usePage'
import { assist, flipAssist, studioKeys } from './assist'
import { copyText } from './Parts'
import { Box, Chips, Page, SwitchRow, useToggles } from './ui'

const SERVER = 'rtmp://live.audivia.example/live'
const KEY = 'sk-example-1a2b3c4d'
const WHO = [['all', '모두'], ['follow', '팔로워만'], ['sub', '구독자만']] as const
const DELAY = [['short', '짧게 (약 4초)'], ['normal', '보통 (약 10초)']] as const
const SIZE = [['small', '작게'], ['normal', '보통'], ['large', '크게'], ['huge', '아주 크게']] as const
const FIRST_WORDS = ['바보', '꺼져', '멍청이', '병신', '닥쳐', '찐따', '애자', '틀딱']

// 설정(Figma S9). 방송할 때 쓰는 값을 미리 정해 두면 [방송하기]를 열 때 그대로 들어간다.
// Figma와 다르게 둔 것(12/28 결정): 볼 수 있는 사람은 누구나(공개)로 고정, 시청자 접근성의 AI 자막·해설 스위치는 자동 안내로 바꿈,
// 단축키 표에서 마이크 끄기·방송 끝내기를 빼고(OBS에서 함) 이 화면에 있는 동작으로 채움
export default function LiveSettingsPage() {
  const titleRef = usePage('설정')
  const help = assist.use()
  studioKeys.use()
  const [changed, setChanged] = useState(0)
  const touch = () => setChanged((value) => value + 1)
  const [title, setTitle] = useState('집밥연구소의 요리 방송')
  const [chatWho, setChatWho] = useState<(typeof WHO)[number][0]>('all')
  const [delay, setDelay] = useState<(typeof DELAY)[number][0]>('short')
  const [words, setWords] = useState(FIRST_WORDS)
  const [word, setWord] = useState('')
  const [on, flip] = useToggles({ reconnect: true, hide: true, slow: false, link: true, repeat: true, donate: true, show: true, read: true })
  const change = <T,>(set: (value: T) => void) => (value: T) => { set(value); touch() }
  const flipTouch = (key: Parameters<typeof flip>[0]) => { flip(key); touch() }
  const save = () => { setChanged(0); announce('설정을 저장했습니다. 다음 방송부터 이 값이 들어갑니다.') }
  const saveButton = <button type="button" className="button primary" onClick={save}>저장하기</button>

  return (
    <Page title="설정" titleRef={titleRef} sub="방송할 때 쓰는 값을 미리 정해 둬요. [방송하기]를 열면 이 값이 그대로 들어가요." actions={
      <>{changed > 0 && <span className="st-hint" aria-live="polite">바꾼 값이 {changed}개 있어요</span>}{saveButton}</>
    }>
      <div className="st-two">
        <Box title="방송 기본 정보">
          <label className="st-field"><span>기본 방송 제목</span><input className="st-input" value={title} onChange={(event) => change(setTitle)(event.target.value)} /></label>
          <div className="st-field">
            <label className="st-label" htmlFor="set-kind">분류</label>
            <div className="st-input-row"><input id="set-kind" className="st-input" defaultValue="요리" onChange={touch} /><button type="button" className="button st-outline" onClick={() => announce('분류 목록은 아직 준비 중입니다.')}>분류 고르기</button></div>
          </div>
          <label className="st-field"><span>해시태그 (최대 5개)</span><input className="st-input" defaultValue="#요리 #집밥 #초보요리" onChange={touch} /></label>
          <div className="st-field"><span className="st-label">볼 수 있는 사람</span><p><b>누구나 (공개)</b> <span className="st-hint">비공개 방송은 아직 지원하지 않습니다.</span></p></div>
        </Box>
        <Box title="송출 설정">
          <div className="st-field"><span className="st-label">송출 주소</span>
            <div className="st-input-row"><input className="st-input" readOnly value={SERVER} aria-label="송출 주소" /><button type="button" className="button st-outline" onClick={() => copyText(SERVER, '송출 주소')}>복사</button></div>
          </div>
          <div className="st-field"><span className="st-label">송출 키</span>
            <div className="st-input-row">
              <input className="st-input" readOnly type="password" value={KEY} aria-label="송출 키" autoComplete="off" />
              <button type="button" className="button st-outline" onClick={() => copyText(KEY, '송출 키')}>복사</button>
              <button type="button" className="button st-outline" onClick={() => announce('예시 화면이라 새 키는 만들지 않았습니다.')}>새로 만들기</button>
            </div>
            <p className="st-hint">송출 키는 비밀번호처럼 다른 사람에게 보여 주지 않습니다.</p>
          </div>
          <div className="st-field"><span className="st-label">화면이 늦게 보이는 정도</span><Chips label="화면이 늦게 보이는 정도" options={DELAY} value={delay} onChange={change(setDelay)} /></div>
          <SwitchRow title="끊기면 자동으로 다시 연결" hint="1분 안에 이어지면 같은 방송으로 봐요" checked={on.reconnect} onChange={() => flipTouch('reconnect')} />
        </Box>
        <Box title="채팅 설정">
          <div className="st-field"><span className="st-label">채팅을 쓸 수 있는 사람</span><Chips label="채팅을 쓸 수 있는 사람" options={WHO} value={chatWho} onChange={change(setChatWho)} /></div>
          <div className="st-switch-list">
            <SwitchRow title="비하하는 말 가리기" hint="가린 채팅은 [가려진 채팅 보기]로만 열려요" checked={on.hide} onChange={() => flipTouch('hide')} />
            <SwitchRow title="천천히 채팅하기" hint="한 사람이 10초에 한 번만 쓸 수 있어요" checked={on.slow} onChange={() => flipTouch('slow')} />
            <SwitchRow title="링크 막기" hint="채팅에 인터넷 주소를 못 쓰게 해요" checked={on.link} onChange={() => flipTouch('link')} />
            <SwitchRow title="같은 글을 계속 올리면 10분 제한" hint="1분에 5번 넘게 올릴 때" checked={on.repeat} onChange={() => flipTouch('repeat')} />
          </div>
          <div className="st-field" style={{ marginTop: '0.875rem' }}>
            <label className="st-label" htmlFor="ban-word">막을 낱말 (지금 {words.length}개)</label>
            <form className="st-input-row" onSubmit={(event) => {
              event.preventDefault()
              const next = word.trim()
              if (!next || words.includes(next)) return
              setWords([next, ...words]); setWord(''); touch(); announce(`“${next}”를 막을 낱말에 더했습니다.`)
            }}>
              <input id="ban-word" className="st-input" placeholder="낱말을 쓰고 [더하기]를 누르세요" value={word} onChange={(event) => setWord(event.target.value)} />
              <button type="submit" className="button st-outline">더하기</button>
            </form>
          </div>
          <ul className="st-tags">
            {words.slice(0, 2).map((item) => <li key={item}><button type="button" className="st-tag" onClick={() => { setWords(words.filter((w) => w !== item)); touch() }}>“{item}” 지우기</button></li>)}
            <li><button type="button" className="st-tag add" onClick={() => announce(`막을 낱말: ${words.join(', ')}`)}>{words.length}개 모두 보기</button></li>
          </ul>
        </Box>
        <Box title="후원 설정">
          <div className="st-switch-list">
            <SwitchRow title="후원 받기" hint="방송 중에 후원을 받아요" checked={on.donate} onChange={() => flipTouch('donate')} />
            <SwitchRow title="후원 메시지 보여 주기" hint="방송 화면에 메시지를 글로 띄워요" checked={on.show} onChange={() => flipTouch('show')} />
            <SwitchRow title="후원 메시지 읽어 주기" hint="채팅 듣기를 켜면 나에게 읽어 줘요" checked={on.read} onChange={() => flipTouch('read')} />
          </div>
          <label className="st-field" style={{ marginTop: '0.875rem' }}><span>가장 적은 후원 금액</span><input className="st-input" defaultValue="1,000원" onChange={touch} /></label>
          <label className="st-field"><span>가장 많은 후원 금액</span><input className="st-input" defaultValue="100,000원" onChange={touch} /></label>
          <label className="st-field"><span>후원 고마움 인사</span><input className="st-input" defaultValue="후원 고마워요! 덕분에 힘이 나요" onChange={touch} /></label>
          <p className="st-hint">후원이 오면 이 인사가 채팅에 자동으로 올라가요.</p>
        </Box>
        <Box title="시청자를 위한 접근성" className="st-focus">
          <div className="st-callout">
            <p><b>AI 실시간 자막, 장면 해설, 소리 자막은 모든 방송에 자동으로 붙습니다.</b></p>
            <p className="st-hint">자막은 약 3초 늦게 나옵니다. 켜고 끄는 것은 시청자가 정합니다.</p>
          </div>
          <p className="st-hint" style={{ margin: '0.75rem 0' }}>시청자가 켠 지원에 맞춰 보여 줍니다.</p>
          <button type="button" className="button st-outline" onClick={() => announce('시청자 화면 미리 보기는 아직 준비 중입니다.')}>시청자 화면 미리 보기</button>
        </Box>
        <Box title="나를 위한 안내 방식" className="st-outlined">
          <div className="st-switch-list">
            <SwitchRow title="시각 지원" hint="방송 중에 소리 안내 창을 열어요" checked={help.visual} onChange={() => flipAssist('visual')} />
            <SwitchRow title="청각 지원" hint="방송 중에 글자 알림 창을 열어요" checked={help.hearing} onChange={() => flipAssist('hearing')} />
          </div>
          <div className="st-field" style={{ marginTop: '0.875rem' }}>
            <span className="st-label">글자 크기</span>
            <Chips label="글자 크기" options={SIZE} value={help.textSize} onChange={(textSize) => assist.set({ ...help, textSize })} />
          </div>
          <p className="st-hint">누구나 켤 수 있어요. 켜는 이유나 장애 종류는 묻지 않습니다.</p>
          <p className="st-hint"><b className="st-strong">누르면 바로 저장되고, 이 기기에만 남아요.</b></p>
        </Box>
      </div>

      <Box title="단축키" actions={<button type="button" className="button st-outline" onClick={() => { studioKeys.set({}); announce('단축키를 모두 기본값으로 되돌렸습니다.') }}>모두 기본값으로</button>}>
        <div className="st-shortcuts">
          {studioKeys.ids.map((id) => (
            <div key={id}><span>{studioKeys.nameOf(id)}</span><b><ShortcutKey value={studioKeys.keyFor(id)} empty={studioKeys.isEmpty(id)} /></b><ShortcutButtons keys={studioKeys} id={id} say={(text) => announce(text)} /></div>
          ))}
        </div>
        <p className="st-hint" style={{ marginTop: '0.75rem' }}>단축키는 [보조 기능 켜기]에서 [단축키]를 켠 뒤 방송 중 화면에서 쓸 수 있어요. 마이크 끄기와 방송 끝내기는 OBS에서 합니다. 바꾼 키는 이 브라우저에만 저장돼요.</p>
      </Box>
      <div className="st-row" style={{ justifyContent: 'flex-end' }}>{saveButton}</div>
    </Page>
  )
}
