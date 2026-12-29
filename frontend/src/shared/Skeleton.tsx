// 불러오는 동안 목록 자리에 보이는 회색 모양. 스크린 리더에는 숨기고, 상태는 옆에 글로 알린다.
const COUNTS = { grid: 12, rows: 5, compact: 8 }
export type Shape = keyof typeof COUNTS

export default function Skeleton({ shape }: { shape: Shape }) {
  return (
    <div className={`skeleton skeleton-${shape}`} aria-hidden="true">
      {Array.from({ length: COUNTS[shape] }, (_, index) => <div key={index}><i /><div><b /><b /><b /></div></div>)}
    </div>
  )
}

// 시청 화면을 불러오는 동안의 모양
export const WatchSkeleton = () => (
  <div className="watch skeleton" aria-hidden="true">
    <div className="watch-player"><i /></div>
    <div className="watch-info"><b /><b /><b /></div>
    <div className="watch-next"><Skeleton shape="compact" /></div>
  </div>
)
