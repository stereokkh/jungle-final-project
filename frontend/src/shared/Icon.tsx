const PATHS = {
  menu: 'M4 7h16M4 12h16M4 17h16',
  eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0',
  ear: 'M7 9a5.5 5.5 0 0 1 11 0c0 4-4 5-4 9a3 3 0 0 1-5.5 1.6M10 9.5a2.5 2.5 0 0 1 5 0c0 1.5-1.5 2-2 3',
  search: 'M4 11a7 7 0 1 0 14 0a7 7 0 1 0-14 0M16 16l5 5',
  mic: 'M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0M12 18v3',
  plus: 'M12 5v14M5 12h14',
  bell: 'M6 16v-6a6 6 0 0 1 12 0v6l2 2H4zM10 21h4',
  person: 'M8 8a4 4 0 1 0 8 0a4 4 0 1 0-8 0M4 21a8 8 0 0 1 16 0',
  home: 'M3 11l9-8 9 8v10h-6v-6H9v6H3z',
  subscriptions: 'M3 7h18v13H3zM7 3h10',
  live: 'M9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0M6 6a8.5 8.5 0 0 0 0 12M18 6a8.5 8.5 0 0 1 0 12',
  library: 'M3 7h18v13H3zM3 7l2-3h14l2 3M9 12h6',
  settings: 'M4 7h9M17 7h3M13 7a2 2 0 1 0 4 0a2 2 0 1 0-4 0M4 17h3M11 17h9M7 17a2 2 0 1 0 4 0a2 2 0 1 0-4 0',
  history: 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M12 7v5l3 2',
  playlist: 'M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01',
  saved: 'M6 3h12v18l-6-5-6 5z',
  star: 'M12 3l2.7 5.8 6.3 .8-4.6 4.3 1.2 6.2L12 17l-5.6 3.1 1.2-6.2L3 9.6l6.3-.8z',
  gift: 'M4 11h16v9H4zM3 7h18v4H3zM12 7v13M12 7c-5 0-5-4-2.5-4S12 7 12 7zM12 7c5 0 5-4 2.5-4S12 7 12 7z',
  down: 'M5 9l7 7 7-7',
  up: 'M5 15l7-7 7 7',
  play: 'M7 4l13 8-13 8z',
  pause: 'M8 5v14M16 5v14',
  previous: 'M6 5v14M19 5v14l-10-7z',
  next: 'M18 5v14M5 5v14l10-7z',
  back: 'M4 12a8 8 0 1 0 3-6.2M4 4v5h5',
  forward: 'M20 12a8 8 0 1 1-3-6.2M20 4v5h-5',
  sound: 'M4 9v6h4l5 4V5L8 9zM16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11',
  muted: 'M4 9v6h4l5 4V5L8 9zM17 9l5 6M22 9l-5 6',
  text: 'M4 6h16M4 11h16M4 16h10',
  wide: 'M3 7h18v10H3z',
  fullscreen: 'M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5',
  more: 'M12 5h.01M12 12h.01M12 19h.01',
  flag: 'M5 21V4M5 4h13l-2.5 4.5L18 13H5',
  hide: 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M6 6l12 12',
  share: 'M14 5l7 6-7 6v-4c-6 0-9 2-11 6 0-7 4-11 11-11z',
  close: 'M5 5l14 14M19 5L5 19',
}

export type IconName = keyof typeof PATHS

// 그림은 꾸밈이다. 이름은 그림을 쓰는 버튼이나 링크가 글이나 aria-label로 붙인다.
export default function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  )
}
