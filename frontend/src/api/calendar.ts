import { format } from 'date-fns'

export type CalendarEvent = {
  id: number
  asset_id: number
  ticker: string
  name: string
  kind: 'coupon' | 'redemption' | 'dividend' | 'split' | 'consolidation'
  payment_date: string
  record_date: string | null
  expected_amount_per_instrument: string | null
  instrument_quantity: number
  expected_total_amount: string | null
  status: 'pending' | 'received' | 'applied'
  payment_id: number | null
  received_amount: string | null
  tax_withheld: string | null
  before_quantity: number | null
  after_quantity: number | null
}

export type PortfolioCalendar = {
  schedule_status: 'fresh' | 'cached'
  events: CalendarEvent[]
}

export type CalendarConfirmationInput = {
  amount: string
  tax_withheld: string
  occurred_at: string
  quantity: number | null
  comment: string | null
}

export type CorporateActionInput = {
  asset_id: number
  kind: 'split' | 'consolidation'
  before_quantity: number
  after_quantity: number
  occurred_at: string
  comment: string | null
}

async function requireOk(response: Response): Promise<void> {
  if (response.ok) return
  const payload: unknown = await response.json().catch(() => null)
  const detail = payload && typeof payload === 'object' && 'detail' in payload
    ? payload.detail
    : null
  throw new Error(typeof detail === 'string' ? detail : `Ошибка запроса: ${response.status}`)
}

export async function loadPortfolioCalendar(
  portfolioId: number,
  month: Date,
  signal?: AbortSignal,
): Promise<PortfolioCalendar> {
  const from = new Date(month.getFullYear(), month.getMonth(), 1)
  const to = new Date(month.getFullYear(), month.getMonth() + 1, 1)
  const params = new URLSearchParams({
    from: format(from, 'yyyy-MM-dd'),
    to: format(to, 'yyyy-MM-dd'),
  })
  const response = await fetch(
    `/api/portfolios/${portfolioId}/calendar?${params}`,
    { signal },
  )
  await requireOk(response)
  return (await response.json()) as PortfolioCalendar
}

export async function confirmCalendarEvent(
  portfolioId: number,
  eventId: number,
  input: CalendarConfirmationInput,
): Promise<void> {
  const response = await fetch(
    `/api/portfolios/${portfolioId}/calendar/${eventId}/confirm`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(input),
    },
  )
  await requireOk(response)
}

export async function deleteCalendarConfirmation(
  portfolioId: number,
  eventId: number,
): Promise<void> {
  const response = await fetch(
    `/api/portfolios/${portfolioId}/calendar/${eventId}/confirmation`,
    { method: 'DELETE' },
  )
  await requireOk(response)
}

export async function createCorporateAction(
  portfolioId: number,
  input: CorporateActionInput,
): Promise<void> {
  const response = await fetch(`/api/portfolios/${portfolioId}/corporate-actions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  })
  await requireOk(response)
}

export async function deleteCorporateAction(
  portfolioId: number,
  actionId: number,
): Promise<void> {
  const response = await fetch(
    `/api/portfolios/${portfolioId}/corporate-actions/${actionId}`,
    { method: 'DELETE' },
  )
  await requireOk(response)
}
