import { createRoot } from 'react-dom/client'
import { AnnounceRegion } from '../a11y/announce'
import Dashboard from './Dashboard.jsx'
import './admin.css'

createRoot(document.getElementById('root')).render(<><Dashboard /><AnnounceRegion page /></>)
