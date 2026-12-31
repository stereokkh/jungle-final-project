import { createRoot } from 'react-dom/client'
import { HashRouter } from 'react-router'
import 'pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css'
import { AnnounceRegion } from '../a11y/announce'
import { SupportProvider } from '../a11y/support'
import '../styles/base.css'
import App from './App.jsx'
import './admin.css'
import './status.css'

createRoot(document.getElementById('root')).render(<SupportProvider><HashRouter><App /></HashRouter><AnnounceRegion page /></SupportProvider>)
