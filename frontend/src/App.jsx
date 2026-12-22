import { useEffect, useState } from 'react'

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export default function App() {
  const [status, setStatus] = useState('확인 중')

  useEffect(() => {
    fetch(`${API}/api/v1/health`)
      .then((res) => res.json())
      .then((body) => setStatus(body.status === 'ok' ? '연결됨' : '연결 안 됨'))
      .catch(() => setStatus('연결 안 됨'))
  }, [])

  return (
    <main>
      <h1>Hello World</h1>
      <p role="status">서버: {status}</p>
    </main>
  )
}
