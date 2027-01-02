import ShortcutButtons from '../a11y/ShortcutButtons'
import ShortcutKey from '../a11y/ShortcutKey'
import { shortcuts, SHORTCUT_GROUPS, shownKey } from '../a11y/shortcuts'
import { useSupport } from '../a11y/support'
import { useApp } from '../app/AppContext'
import { SettingsSubPage } from './SettingsFrame'

// 설정의 [단축키](#262). 기능마다 지금 쓰는 키를 보여 주고, 바꾸거나 끄거나 기본값으로 되돌린다.
export default function ShortcutSettingsPage() {
  const saved = shortcuts.use()
  const { toast } = useApp()
  const { support } = useSupport()
  // 시각 지원에서는 알림이 사라지기 전에 [실행취소]까지 가기 어려우므로 두지 않는다
  const say = (text: string, undo?: () => void) => toast(text, undo && !support.visual ? { label: '실행취소', run: undo } : undefined)
  function resetAll() {
    if (!shortcuts.ids.some((id) => shortcuts.isChanged(id) || shortcuts.isOff(id))) return toast('바꾸거나 끈 단축키가 없습니다.')
    shortcuts.set({})
    say('단축키를 모두 기본값으로 되돌렸습니다.', () => shortcuts.set(saved))
  }
  return (
    <SettingsSubPage group="shortcuts" hint="바꾼 키는 지금 쓰는 브라우저에만 저장됩니다. 다른 기기나 다른 브라우저에서는 기본값으로 나옵니다.">
      <p className="shortcut-hint">마이크를 뺀 나머지는 플레이어를 누르거나 Tab으로 들어간 뒤에 쓸 수 있습니다. 스페이스바와 화살표, Home, Esc는 플레이어의 기본 키라 바꾸지 않습니다.</p>
      {SHORTCUT_GROUPS.map(({ name, items }) => (
        <section key={name} className="settings listed shortcut-list">
          <div className="settings-head"><h2>{name}</h2></div>
          {items.map((id) => typeof id === 'string' && (
            <div key={id} className="setting">
              <span>{shortcuts.nameOf(id)}{shortcuts.isChanged(id) && <small>기본값: {shownKey(shortcuts.firstOf(id))}</small>}</span>
              <span className="shortcut-now"><ShortcutKey value={shortcuts.keyFor(id)} empty={shortcuts.isEmpty(id)} /></span>
              <ShortcutButtons keys={shortcuts} id={id} say={say} onlyOff={id === 'numbers'} />
            </div>
          ))}
        </section>
      ))}
      <button type="button" className="button shortcut-reset" onClick={resetAll}>모두 기본값으로</button>
    </SettingsSubPage>
  )
}
