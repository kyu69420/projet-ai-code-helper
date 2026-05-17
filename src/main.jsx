import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'

const storedTheme = localStorage.getItem('code-helper-theme')
if (storedTheme) document.documentElement.dataset.theme = storedTheme
const storedAccent = localStorage.getItem('code-helper-accent')
if (storedAccent) document.documentElement.dataset.accent = storedAccent

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
