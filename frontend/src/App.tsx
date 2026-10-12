import { useCallback, useEffect, useState } from 'react'
import HomePage from './HomePage'
import PortfoliosPage from './PortfoliosPage'
import './App.css'

const sections = [
  { id: 'home', label: 'Главная' },
  { id: 'portfolios', label: 'Портфели' },
] as const

type Section = (typeof sections)[number]['id']

function readLocation(): { section: Section; portfolioId: number | null } {
  const params = new URLSearchParams(window.location.search)
  const rawId = params.get('portfolio')
  const parsedId = rawId === null ? NaN : Number(rawId)
  const portfolioId = Number.isSafeInteger(parsedId) && parsedId > 0 ? parsedId : null
  const view = params.get('view')
  const section = rawId !== null || view === 'portfolios' ? 'portfolios' : 'home'
  return { section, portfolioId }
}

function App() {
  const [{ section, portfolioId }, setLocation] = useState(readLocation)
  const currentSection = sections.find((item) => item.id === section)!

  useEffect(() => {
    const handlePopState = () => setLocation(readLocation())
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  function navigate(nextSection: Section) {
    if (section === nextSection) return
    const url = new URL(window.location.href)
    url.search = ''
    if (nextSection === 'portfolios') {
      if (portfolioId !== null) url.searchParams.set('portfolio', String(portfolioId))
      else url.searchParams.set('view', 'portfolios')
    }
    window.history.pushState(null, '', url)
    setLocation({ section: nextSection, portfolioId })
  }

  const selectPortfolio = useCallback((id: number | null, replace = false) => {
    const url = new URL(window.location.href)
    url.search = ''
    if (id === null) url.searchParams.set('view', 'portfolios')
    else url.searchParams.set('portfolio', String(id))
    window.history[replace ? 'replaceState' : 'pushState'](null, '', url)
    setLocation({ section: 'portfolios', portfolioId: id })
  }, [])

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/" onClick={(event) => {
          event.preventDefault()
          navigate('home')
        }}>
          <span className="brand-icon" aria-hidden="true">KI</span>
          <span className="brand-copy">
            <strong>Keep Invest</strong>
          </span>
        </a>

        <div className="sidebar-content">
          <p className="navigation-heading">Навигация</p>
          <nav className="navigation" aria-label="Главная навигация">
            {sections.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`navigation-link ${section === item.id ? 'navigation-link-active' : ''}`}
                aria-current={section === item.id ? 'page' : undefined}
                onClick={() => navigate(item.id)}
              >
                {item.label}
              </button>
            ))}
          </nav>
        </div>
      </aside>

      <main className="workspace">
        <header className="workspace-header">
          <h1>{currentSection.label}</h1>
        </header>

        {section === 'home' && <HomePage onSelectPortfolio={selectPortfolio} />}

        {section === 'portfolios' && (
          <PortfoliosPage selectedId={portfolioId} onSelect={selectPortfolio} />
        )}

      </main>
    </div>
  )
}

export default App
