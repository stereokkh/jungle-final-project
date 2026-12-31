import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter } from 'react-router'
// 라이선스(OFL-1.1): public/licenses/Pretendard-OFL.txt
import 'pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css'
import App from './App'
import CatchErrors from './app/CatchErrors'
import './styles/base.css'
import './styles/layout.css'
import './styles/components.css'
import './styles/caption-fonts.css'
import './styles/player.css'
import './styles/caption-look.css'
import './styles/basic.css'
import './styles/visual.css'
import './styles/broadcast.css'
import './styles/streamer.css'
import './styles/player-basic.css'
import './styles/motion.css'

// 주소에 #이 붙는 방식(HashRouter)을 쓴다. 지금 배포 설정(CloudFront + S3)에는 /live 같은 주소를 index.html로
// 보내는 규칙이 없어서, # 없이 쓰면 새로 고침할 때 오류 화면이 나온다. 규칙이 생기면 BrowserRouter로 바꾼다.
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <HashRouter>
      <CatchErrors><App /></CatchErrors>
    </HashRouter>
  </StrictMode>,
)
