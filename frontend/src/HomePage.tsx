import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  createPortfolio,
  loadPortfolioOverviews,
  type PortfolioOverview,
} from './api/portfolios'
import {
  formatMoney,
  formatProfit,
  formatProfitPercent,
  integerFormatter,
  sumMoney,
  toKopecks,
} from './money'

type DashboardState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; portfolios: PortfolioOverview[] }

function priceStatusLabel(status: PortfolioOverview['priceStatus']): string | null {
  if (status === 'missing') return 'По некоторым бумагам не получены актуальные данные'
  if (status === 'unavailable') return 'Котировки недоступны'
  return null
}

type Props = {
  onSelectPortfolio: (id: number) => void
}

export default function HomePage({ onSelectPortfolio }: Props) {
  const [dashboard, setDashboard] = useState<DashboardState>({ status: 'loading' })
  const [formOpen, setFormOpen] = useState(false)
  const [name, setName] = useState('')
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setDashboard({ status: 'loading' })
    try {
      const portfolios = await loadPortfolioOverviews(signal)
      if (!signal?.aborted) setDashboard({ status: 'ready', portfolios })
    } catch {
      if (!signal?.aborted) setDashboard({ status: 'error' })
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void refresh(controller.signal)
    return () => controller.abort()
  }, [refresh])

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!name.trim()) return

    setCreating(true)
    setCreateError(null)
    try {
      await createPortfolio(name.trim())
      setName('')
      setFormOpen(false)
      await refresh()
    } catch {
      setCreateError('Не удалось создать портфель. Попробуйте ещё раз.')
    } finally {
      setCreating(false)
    }
  }

  const portfolios = dashboard.status === 'ready' ? dashboard.portfolios : []
  const totalValue =
    dashboard.status === 'ready'
      ? sumMoney(portfolios.map((item) => item.totalValue))
      : null
  const hasMissingPrices = portfolios.some((item) => item.totalValue !== null && item.priceStatus !== 'available')
  const totalCash =
    dashboard.status === 'ready'
      ? sumMoney(portfolios.map((item) => item.cash))
      : null
  const investedAmount =
    dashboard.status === 'ready'
      ? sumMoney(portfolios.map((item) => item.investedAmount))
      : null
  const profit =
    totalValue === null || investedAmount === null
      ? null
      : totalValue - investedAmount
  const totalPositions =
    dashboard.status === 'ready' &&
    portfolios.every((item) => item.positionCount !== null)
      ? portfolios.reduce((sum, item) => sum + (item.positionCount ?? 0), 0)
      : null
  const profitClass =
    profit === null ? '' : profit > 0n ? 'profit-positive' : profit < 0n ? 'profit-negative' : ''

  return (
    <>
      <div className="summary-grid">
        <div className="summary-card summary-card-main">
          <span>Общая стоимость</span>
          <strong>{formatMoney(totalValue)}</strong>
          {hasMissingPrices && <small>По некоторым бумагам не получены актуальные данные. Их стоимость учтена по цене покупки.</small>}
        </div>
        <div className="summary-card">
          <span>Денежный остаток</span>
          <strong>{formatMoney(totalCash)}</strong>
        </div>
        <div className={`summary-card summary-card-profit ${profitClass}`}>
          <span>Общий результат</span>
          <strong>{formatProfit(profit)}</strong>
          <small>{formatProfitPercent(profit, investedAmount)}</small>
        </div>
        <div className="summary-card">
          <span>Открытые позиции</span>
          <strong>{totalPositions === null ? '—' : integerFormatter.format(totalPositions)}</strong>
        </div>
      </div>

      <section className="panel">
        <div className="panel-header">
          <h2>Портфели</h2>
          <div className="panel-actions">
            <button
              className="primary-button"
              type="button"
              aria-expanded={formOpen}
              aria-controls="home-portfolio-create-form"
              disabled={creating}
              onClick={() => {
                setFormOpen((open) => !open)
                setCreateError(null)
              }}
            >
              Новый портфель
            </button>
          </div>
        </div>

        {formOpen && (
          <form id="home-portfolio-create-form" className="portfolio-create-form" onSubmit={(event) => void handleCreate(event)}>
            <label htmlFor="portfolio-name">Название портфеля</label>
            <div className="portfolio-create-fields">
              <input
                id="portfolio-name"
                autoFocus
                value={name}
                onChange={(event) => setName(event.target.value)}
                maxLength={100}
                required
                disabled={creating}
              />
              <button className="primary-button" type="submit" disabled={creating}>
                {creating ? 'Сохраняем…' : 'Создать'}
              </button>
              <button className="secondary-button" type="button" disabled={creating} onClick={() => setFormOpen(false)}>
                Отмена
              </button>
            </div>
            {createError && <p className="form-error" role="alert">{createError}</p>}
          </form>
        )}

        {dashboard.status === 'loading' && (
          <div className="empty-state" role="status"><p>Загружаем портфели…</p></div>
        )}
        {dashboard.status === 'error' && (
          <div className="empty-state" role="alert">
            <p>Не удалось загрузить портфели. Проверьте, что бэкенд запущен.</p>
          </div>
        )}
        {dashboard.status === 'ready' && portfolios.length === 0 && (
          <div className="empty-state"><p>Портфелей пока нет. Создайте первый портфель.</p></div>
        )}
        {dashboard.status === 'ready' && portfolios.length > 0 && (
          <div className="portfolio-list">
            {portfolios.map((item) => {
              const statusLabel = priceStatusLabel(item.priceStatus)
              return (
                <a
                  className="portfolio-row portfolio-row-link"
                  key={item.portfolio.id}
                  href={`?portfolio=${item.portfolio.id}`}
                  onClick={(event) => {
                    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
                    event.preventDefault()
                    onSelectPortfolio(item.portfolio.id)
                  }}
                >
                  <div className="portfolio-identity">
                    <span className="portfolio-monogram" aria-hidden="true">
                      {item.portfolio.name.slice(0, 1).toUpperCase()}
                    </span>
                    <div>
                      <h3>{item.portfolio.name}</h3>
                      {statusLabel && <p className="portfolio-status">{statusLabel}</p>}
                    </div>
                  </div>
                  <div className="portfolio-metrics">
                    <div>
                      <span>Стоимость</span>
                      <strong>{formatMoney(toKopecks(item.totalValue))}</strong>
                    </div>
                    <div>
                      <span>Деньги</span>
                      <strong>{formatMoney(toKopecks(item.cash))}</strong>
                    </div>
                    <div>
                      <span>Позиций</span>
                      <strong>
                        {item.positionCount === null
                          ? '—'
                          : integerFormatter.format(item.positionCount)}
                      </strong>
                    </div>
                  </div>
                </a>
              )
            })}
          </div>
        )}
      </section>
    </>
  )
}
