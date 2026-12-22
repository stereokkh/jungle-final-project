import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { AppStateProvider } from './AppState';
import './styles.css';
import './site-polish.css';
import './platform.css';
import './theme-dark.css';

const root = document.getElementById('root');
if (!root) throw new Error('index.html에 #root가 없습니다');

createRoot(root).render(
  <StrictMode>
    <AppStateProvider>
      <App />
    </AppStateProvider>
  </StrictMode>,
);
