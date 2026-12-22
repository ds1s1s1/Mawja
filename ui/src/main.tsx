import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

import './fonts.css';
import './index.css';
import App from './App';
import { MiniApp } from './MiniApp';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {window.location.hash === '#mini' ? <MiniApp /> : <App />}
  </StrictMode>,
);
