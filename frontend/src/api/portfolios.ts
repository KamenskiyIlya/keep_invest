export type Portfolio = {
  id: number
  name: string
}

type Position = {
  asset_id: number
  lot_quantity: number
}

type PortfolioState = {
  cash: string
  positions: Position[]
}

type PortfolioValuation = PortfolioState & {
  total_value: string | null
  invested_amount: string
}

export type PortfolioOverview = {
  portfolio: Portfolio
  cash: string | null
  positionCount: number | null
  totalValue: string | null
  investedAmount: string | null
  priceStatus: 'available' | 'missing' | 'unavailable'
}

async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal })
  if (!response.ok) {
    throw new Error(`Ошибка запроса: ${response.status}`)
  }
  return (await response.json()) as T
}

export async function loadPortfolioOverviews(
  signal?: AbortSignal,
): Promise<PortfolioOverview[]> {
  const portfolios = await getJson<Portfolio[]>('/api/portfolios', signal)

  return Promise.all(
    portfolios.map(async (portfolio): Promise<PortfolioOverview> => {
      const baseUrl = `/api/portfolios/${portfolio.id}`

      try {
        const valuation = await getJson<PortfolioValuation>(
          `${baseUrl}/valuation`,
          signal,
        )
        return {
          portfolio,
          cash: valuation.cash,
          positionCount: valuation.positions.length,
          totalValue: valuation.total_value,
          investedAmount: valuation.invested_amount,
          priceStatus: valuation.total_value === null ? 'missing' : 'available',
        }
      } catch (error) {
        if (signal?.aborted) throw error

        try {
          const state = await getJson<PortfolioState>(`${baseUrl}/state`, signal)
          return {
            portfolio,
            cash: state.cash,
            positionCount: state.positions.length,
            totalValue: null,
            investedAmount: null,
            priceStatus: 'unavailable',
          }
        } catch (stateError) {
          if (signal?.aborted) throw stateError
          return {
            portfolio,
            cash: null,
            positionCount: null,
            totalValue: null,
            investedAmount: null,
            priceStatus: 'unavailable',
          }
        }
      }
    }),
  )
}

export async function createPortfolio(name: string): Promise<Portfolio> {
  const response = await fetch('/api/portfolios', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  })
  if (!response.ok) {
    throw new Error(`Не удалось создать портфель: ${response.status}`)
  }
  return (await response.json()) as Portfolio
}
