export default function Switch({ label, checked, onChange }: { label: string; checked: boolean; onChange: () => void }) {
  return (
    <button type="button" role="switch" className="switch" aria-checked={checked} aria-label={label} onClick={onChange}>
      {/* 상태는 aria-checked로 읽으므로 이 글자는 스크린 리더에게 숨긴다 */}
      <span aria-hidden="true">{checked ? '켜짐' : '꺼짐'}</span>
    </button>
  )
}
