import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import '../wthrsys/weather/weather.css'
import App from './App.jsx'

const weather = 'winter' // 'summer' | 'winter' | 'rain'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
    <div className="wthrsys-layer app-weather" data-weather={weather} aria-hidden="true" />
  </StrictMode>,
)
