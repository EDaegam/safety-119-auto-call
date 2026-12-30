import { createRoot } from 'react-dom/client'
import App from './App'
import './styles/tokens.css'
import './styles/control.css'
import './styles/stats.css'

const server = document.querySelector('meta[name=server-url]')?.content
if (server && top !== self) location.replace(server + '/?v=' + Date.now())
else createRoot(document.getElementById('root')).render(<App />)
