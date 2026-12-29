import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import { ReviewProvider } from './features/reviews/ReviewProvider'
import './index.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ReviewProvider><App /></ReviewProvider>
  </StrictMode>,
)
