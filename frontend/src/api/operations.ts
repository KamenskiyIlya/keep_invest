export type Asset = {
  id: number
  ticker: string
  name: string
  kind: 'stock' | 'fund' | 'bond'
  instrument_uid: string
  isin: string | null
  class_code: string | null
  currency: string
  lot: number
  bond: {
    nominal: string
    maturity_date: string | null
    amortization_flag: boolean
    indexed_nominal_flag: boolean
  } | null
}

export type InstrumentCandidate = {
  uid: string
  ticker: string
  name: string
  kind: 'stock' | 'fund' | 'bond'
  isin: string | null
  class_code: string
  lot: number
}

export type Trade = {
  id: number
  order_key: number
  portfolio_id: number
  asset_id: number
  kind: 'buy' | 'sell'
  instrument_quantity: number
  lot_quantity: number
  lot_size: number
  price_per_instrument: string
  amount_without_commission: string
  commission: string
  occurred_at: string
  comment: string | null
  bond_details: {
    clean_price_percent: string
    nominal_at_trade: string
    accrued_interest: string
  } | null
}

export type BondPayment = {
  id: number
  order_key: number
  portfolio_id: number
  asset_id: number
  kind: 'coupon' | 'redemption'
  amount: string
  quantity: number | null
  occurred_at: string
  comment: string | null
}

export type DividendPayment = {
  id: number
  order_key: number
  portfolio_id: number
  asset_id: number
  kind: 'dividend'
  amount: string
  tax_withheld: string
  gross_amount: string
  occurred_at: string
  comment: string | null
}

export type CashOperation = {
  id: number
  order_key: number
  portfolio_id: number
  kind: 'deposit' | 'withdrawal'
  amount: string
  commission: string
  occurred_at: string
  comment: string | null
}

type TradeInput = {
  asset_id: number
  kind: 'buy' | 'sell'
  instrument_quantity: number
  price_per_instrument: string
  commission: string
  occurred_at: string
  comment: string | null
}

type CashOperationInput = {
  kind: 'deposit' | 'withdrawal'
  amount: string
  commission: string
  occurred_at: string
  comment: string | null
}

type BondTradeInput = {
  asset_id: number
  kind: 'buy' | 'sell'
  instrument_quantity: number
  clean_price_percent: string
  total_amount: string
  commission: string
  occurred_at: string
  comment: string | null
}

type BondPaymentInput = {
  asset_id: number
  kind: 'coupon' | 'redemption'
  amount: string
  quantity: number | null
  occurred_at: string
  comment: string | null
}

type DividendPaymentInput = {
  asset_id: number
  amount: string
  tax_withheld: string
  occurred_at: string
  comment: string | null
}

async function requireOk(response: Response): Promise<void> {
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null
    const detail = body?.detail
    throw new Error(typeof detail === 'string' ? detail : `Ошибка запроса: ${response.status}`)
  }
}

async function readJson<T>(response: Response): Promise<T> {
  await requireOk(response)
  return await response.json() as T
}

export async function loadAssets(signal?: AbortSignal): Promise<Asset[]> {
  return readJson<Asset[]>(await fetch('/api/assets', { signal }))
}

export async function loadTrades(portfolioId: number, signal?: AbortSignal): Promise<Trade[]> {
  return readJson<Trade[]>(
    await fetch(`/api/portfolios/${portfolioId}/trades`, { signal }),
  )
}

export async function loadCashOperations(
  portfolioId: number,
  signal?: AbortSignal,
): Promise<CashOperation[]> {
  return readJson<CashOperation[]>(
    await fetch(`/api/portfolios/${portfolioId}/cash-operations`, { signal }),
  )
}

export async function loadBondPayments(
  portfolioId: number, signal?: AbortSignal,
): Promise<BondPayment[]> {
  return readJson<BondPayment[]>(
    await fetch(`/api/portfolios/${portfolioId}/bond-payments`, { signal }),
  )
}

export async function loadDividends(
  portfolioId: number, signal?: AbortSignal,
): Promise<DividendPayment[]> {
  return readJson<DividendPayment[]>(
    await fetch(`/api/portfolios/${portfolioId}/dividends`, { signal }),
  )
}

export async function searchInstruments(
  query: string,
  signal?: AbortSignal,
): Promise<InstrumentCandidate[]> {
  return readJson<InstrumentCandidate[]>(
    await fetch(`/api/assets/search?q=${encodeURIComponent(query)}`, { signal }),
  )
}

export async function getOrCreateAsset(uid: string): Promise<Asset> {
  return readJson<Asset>(await fetch('/api/assets', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ uid }),
  }))
}

export async function createTrade(portfolioId: number, input: TradeInput): Promise<void> {
  await readJson(await fetch(`/api/portfolios/${portfolioId}/trades`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  }))
}

export async function updateTrade(portfolioId: number, tradeId: number, input: TradeInput): Promise<void> {
  await readJson(await fetch(`/api/portfolios/${portfolioId}/trades/${tradeId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  }))
}

export async function createBondTrade(
  portfolioId: number, input: BondTradeInput,
): Promise<void> {
  await readJson(await fetch(`/api/portfolios/${portfolioId}/bond-trades`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  }))
}

export async function updateBondTrade(
  portfolioId: number, tradeId: number, input: BondTradeInput,
): Promise<void> {
  await readJson(await fetch(`/api/portfolios/${portfolioId}/bond-trades/${tradeId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  }))
}

export async function createBondPayment(
  portfolioId: number, input: BondPaymentInput,
): Promise<void> {
  await readJson(await fetch(`/api/portfolios/${portfolioId}/bond-payments`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  }))
}

export async function updateBondPayment(
  portfolioId: number, paymentId: number, input: BondPaymentInput,
): Promise<void> {
  await readJson(await fetch(`/api/portfolios/${portfolioId}/bond-payments/${paymentId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  }))
}

export async function createDividend(
  portfolioId: number, input: DividendPaymentInput,
): Promise<void> {
  await readJson(await fetch(`/api/portfolios/${portfolioId}/dividends`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  }))
}

export async function updateDividend(
  portfolioId: number, paymentId: number, input: DividendPaymentInput,
): Promise<void> {
  await readJson(await fetch(`/api/portfolios/${portfolioId}/dividends/${paymentId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  }))
}

export async function createCashOperation(
  portfolioId: number,
  input: CashOperationInput,
): Promise<void> {
  await readJson(await fetch(`/api/portfolios/${portfolioId}/cash-operations`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  }))
}

export async function updateCashOperation(
  portfolioId: number, operationId: number, input: CashOperationInput,
): Promise<void> {
  await readJson(await fetch(`/api/portfolios/${portfolioId}/cash-operations/${operationId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  }))
}

export async function deleteTrade(portfolioId: number, tradeId: number): Promise<void> {
  await requireOk(await fetch(`/api/portfolios/${portfolioId}/trades/${tradeId}`, {
    method: 'DELETE',
  }))
}

export async function deleteCashOperation(portfolioId: number, operationId: number): Promise<void> {
  await requireOk(await fetch(`/api/portfolios/${portfolioId}/cash-operations/${operationId}`, {
    method: 'DELETE',
  }))
}

export async function deleteBondPayment(portfolioId: number, paymentId: number): Promise<void> {
  await requireOk(await fetch(`/api/portfolios/${portfolioId}/bond-payments/${paymentId}`, {
    method: 'DELETE',
  }))
}

export async function deleteDividend(portfolioId: number, paymentId: number): Promise<void> {
  await requireOk(await fetch(`/api/portfolios/${portfolioId}/dividends/${paymentId}`, {
    method: 'DELETE',
  }))
}
