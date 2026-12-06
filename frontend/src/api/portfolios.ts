export type Portfolio = {
  id: number
  name: string
}

type Position = {
  asset_id: number
  lot_quantity: number
}

export type PositionOverview = {
  assetId: number
  lotQuantity: number
  currentPrice: string | null
  averageEntryPrice: string | null
  marketValue: string | null
  unrealizedResult: string | null
  unrealizedResultPercent: string | null
  totalResult: string | null
  totalResultPercent: string | null
  paidCoupons: string
  paidRedemptions: string
  paidDividends: string
  quotePercent: string | null
  accruedInterestPerInstrument: string | null
  priceMissing: boolean
}

export type ClosedPositionOverview = {
  assetId: number
  totalResult: string
  totalResultPercent: string | null
  paidCoupons: string
  paidRedemptions: string
  paidDividends: string
}

type PortfolioState = {
  cash: string
  positions: Position[]
}

type PortfolioValuation = {
  cash: string
  total_value: string | null
  invested_amount: string
  positions: (Position & {
    price_per_instrument: string | null
    market_value: string | null
    average_entry_price: string
    unrealized_result: string | null
    unrealized_result_percent: string | null
    total_result: string | null
    total_result_percent: string | null
    paid_coupons: string
    paid_redemptions: string
    paid_dividends: string
    quote_percent: string | null
    accrued_interest_per_instrument: string | null
    price_missing: boolean
  })[]
  closed_positions: {
    asset_id: number
    total_result: string
    total_result_percent: string | null
    paid_coupons: string
    paid_redemptions: string
    paid_dividends: string
  }[]
  prices_unavailable: boolean
  has_missing_prices: boolean
}

export type PortfolioOverview = {
  portfolio: Portfolio
  cash: string | null
  positionCount: number | null
  positions: PositionOverview[] | null
  closedPositions: ClosedPositionOverview[] | null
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
  const portfolios = await loadPortfolios(signal)
  return Promise.all(portfolios.map((portfolio) => loadPortfolioOverview(portfolio, signal)))
}

export function loadPortfolios(signal?: AbortSignal): Promise<Portfolio[]> {
  return getJson<Portfolio[]>('/api/portfolios', signal)
}

export async function loadPortfolioOverview(
  portfolio: Portfolio,
  signal?: AbortSignal,
): Promise<PortfolioOverview> {
  const baseUrl = `/api/portfolios/${portfolio.id}`

  try {
    const valuation = await getJson<PortfolioValuation>(`${baseUrl}/valuation`, signal)
    return {
      portfolio,
      cash: valuation.cash,
      positionCount: valuation.positions.length,
      positions: valuation.positions.map((position) => ({
        assetId: position.asset_id,
        lotQuantity: position.lot_quantity,
        currentPrice: position.price_per_instrument,
        averageEntryPrice: position.average_entry_price,
        marketValue: position.market_value,
        unrealizedResult: position.unrealized_result,
        unrealizedResultPercent: position.unrealized_result_percent,
        totalResult: position.total_result,
        totalResultPercent: position.total_result_percent,
        paidCoupons: position.paid_coupons,
        paidRedemptions: position.paid_redemptions,
        paidDividends: position.paid_dividends,
        quotePercent: position.quote_percent,
        accruedInterestPerInstrument: position.accrued_interest_per_instrument,
        priceMissing: position.price_missing,
      })),
      closedPositions: valuation.closed_positions.map((position) => ({
        assetId: position.asset_id,
        totalResult: position.total_result,
        totalResultPercent: position.total_result_percent,
        paidCoupons: position.paid_coupons,
        paidRedemptions: position.paid_redemptions,
        paidDividends: position.paid_dividends,
      })),
      totalValue: valuation.total_value,
      investedAmount: valuation.invested_amount,
      priceStatus: valuation.prices_unavailable
        ? 'unavailable'
        : valuation.has_missing_prices ? 'missing' : 'available',
    }
  } catch (error) {
    if (signal?.aborted) throw error

    try {
      const state = await getJson<PortfolioState>(`${baseUrl}/state`, signal)
      return {
        portfolio,
        cash: state.cash,
        positionCount: state.positions.length,
        positions: state.positions.map((position) => ({
          assetId: position.asset_id,
          lotQuantity: position.lot_quantity,
          currentPrice: null,
          averageEntryPrice: null,
          marketValue: null,
          unrealizedResult: null,
          unrealizedResultPercent: null,
          totalResult: null,
          totalResultPercent: null,
          paidCoupons: '0',
          paidRedemptions: '0',
          paidDividends: '0',
          quotePercent: null,
          accruedInterestPerInstrument: null,
          priceMissing: true,
        })),
        closedPositions: null,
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
        positions: null,
        closedPositions: null,
        totalValue: null,
        investedAmount: null,
        priceStatus: 'unavailable',
      }
    }
  }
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

export async function renamePortfolio(portfolioId: number, name: string): Promise<Portfolio> {
  const response = await fetch(`/api/portfolios/${portfolioId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  })
  if (!response.ok) {
    throw new Error(`Не удалось переименовать портфель: ${response.status}`)
  }
  return (await response.json()) as Portfolio
}

export async function deletePortfolio(portfolioId: number): Promise<void> {
  const response = await fetch(`/api/portfolios/${portfolioId}`, { method: 'DELETE' })
  if (!response.ok) {
    throw new Error(`Не удалось удалить портфель: ${response.status}`)
  }
}
