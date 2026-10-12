import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  createPortfolio,
  loadPortfolioOverviews,
  type PortfolioOverview,
} from './api/portfolios'

type DashboardState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; portfolios: PortfolioOverview[] }

const integerFormatter = new Intl.NumberFormat('ru-RU', {
  maximumFractionDigits: 0,
})

function toKopecks(value: string | null): bigint | null {
  if (value === null) return null
  const parts = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(value)
  if (!parts) return null

  const sign = parts[1] === '-' ? -1n : 1n
  return sign * (BigInt(parts[2]) * 100n + BigInt((parts[3] ?? '').padEnd(2, '0')))
}

function sumMoney(values: (string | null)[]): bigint | null {
  let total = 0n
  for (const value of values) {
    const amount = toKopecks(value)
    if (amount === null) return null
    total += amount
  }
  return total
}

function formatMoney(value: bigint | null): string {
  if (value === null) return '—'
  const absolute = value < 0n ? -value : value
  const sign = value < 0n ? '−' : ''
  const rubles = integerFormatter.format(absolute / 100n)
  const kopecks = (absolute % 100n).toString().padStart(2, '0')
  return `${sign}${rubles},${kopecks} ₽`
}

function formatProfit(value: bigint | null): string {
  if (value === null) return '—'
  return `${value > 0n ? '+' : ''}${formatMoney(value)}`
}

function formatProfitPercent(profit: bigint | null, contributions: bigint | null): string {
  if (profit === null || contributions === null || contributions <= 0n) {
    return '—'
  }

  const absolute = profit < 0n ? -profit : profit
  const hundredths = (absolute * 10000n + contributions / 2n) / contributions
  const sign = profit > 0n ? '+' : profit < 0n ? '−' : ''
  return `${sign}${integerFormatter.format(hundredths / 100n)},${(hundredths % 100n).toString().padStart(2, '0')}%`
}

function priceStatusLabel(status: PortfolioOverview['priceStatus']): string | null {
  if (status === 'missing') return 'Не все котировки доступны'
  if (status === 'unavailable') return 'Котировки недоступны'
  return null
}

export default function HomePage() {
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
              className="secondary-button"
              type="button"
              onClick={() => void refresh()}
              disabled={dashboard.status === 'loading'}
            >
              Обновить
            </button>
            <button
              className="primary-button"
              type="button"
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
          <form className="portfolio-create-form" onSubmit={(event) => void handleCreate(event)}>
            <label htmlFor="portfolio-name">Название портфеля</label>
            <div className="portfolio-create-fields">
              <input
                id="portfolio-name"
                autoFocus
                value={name}
                onChange={(event) => setName(event.target.value)}
                maxLength={100}
                required
              />
              <button className="primary-button" type="submit" disabled={creating}>
                {creating ? 'Сохраняем…' : 'Создать'}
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
                <article className="portfolio-row" key={item.portfolio.id}>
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
                </article>
              )
            })}
          </div>
        )}
      </section>
    </>
  )
}
