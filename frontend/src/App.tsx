import { useState } from 'react'
import HomePage from './HomePage'
import './App.css'

const sections = [
  { id: 'home', label: 'Главная' },
  { id: 'portfolios', label: 'Портфели' },
  { id: 'reference', label: 'Справочник' },
] as const

const portfolioTabs = [
  { id: 'summary', label: 'Сводка' },
  { id: 'assets', label: 'Активы' },
  { id: 'trades', label: 'Сделки' },
  { id: 'cash', label: 'Деньги' },
] as const

type Section = (typeof sections)[number]['id']
type PortfolioTab = (typeof portfolioTabs)[number]['id']

function Placeholder({ children }: { children: string }) {
  return (
    <div className="empty-state">
      <p>{children}</p>
    </div>
  )
}

function App() {
  const [section, setSection] = useState<Section>('home')
  const [portfolioTab, setPortfolioTab] = useState<PortfolioTab>('summary')
  const currentSection = sections.find((item) => item.id === section)!

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/" onClick={(event) => {
          event.preventDefault()
          setSection('home')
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
                onClick={() => setSection(item.id)}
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

        {section === 'home' && <HomePage />}

        {section === 'portfolios' && (
          <section className="panel">
            <div className="panel-header">
              <h2>Просмотр портфеля</h2>
            </div>

            <div className="portfolio-tabs" aria-label="Разделы портфеля">
              {portfolioTabs.map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  className={`portfolio-tab ${portfolioTab === tab.id ? 'portfolio-tab-active' : ''}`}
                  aria-pressed={portfolioTab === tab.id}
                  onClick={() => setPortfolioTab(tab.id)}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            {portfolioTab === 'summary' ? (
              <div className="portfolio-summary">
                <div className="metric-card">
                  <span>Стоимость портфеля</span>
                  <strong>—</strong>
                  <small>По последним доступным котировкам</small>
                </div>
                <div className="metric-card">
                  <span>Деньги</span>
                  <strong>—</strong>
                  <small>Свободный остаток</small>
                </div>
                <div className="metric-card">
                  <span>Активы</span>
                  <strong>—</strong>
                  <small>Открытые позиции</small>
                </div>
              </div>
            ) : (
              <Placeholder>
                {portfolioTab === 'assets'
                  ? 'Здесь будет список бумаг и их текущая стоимость.'
                  : portfolioTab === 'trades'
                    ? 'Здесь появится история покупок и продаж.'
                    : 'Здесь появятся пополнения и выводы средств.'}
              </Placeholder>
            )}
          </section>
        )}

        {section === 'reference' && (
          <section className="panel">
            <div className="panel-header">
              <h2>Справочник бумаг</h2>
            </div>
          </section>
        )}
      </main>
    </div>
  )
}

export default App
