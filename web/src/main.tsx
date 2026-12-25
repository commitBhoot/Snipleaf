import '@fontsource-variable/vollkorn'
import '@fontsource-variable/vollkorn/wght-italic.css'
import '@fontsource-variable/nunito-sans'
import '@fontsource-variable/spline-sans-mono'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import './css/tokens.css'
import './css/base.css'
import './css/motion.css'

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
