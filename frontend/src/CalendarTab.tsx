import { useEffect, useState } from 'react'
import {
  deleteCorporateAction,
  deleteCalendarConfirmation,
  loadPortfolioCalendar,
  type CalendarEvent,
  type PortfolioCalendar,
} from './api/calendar'
import CalendarConfirmationDialog from './CalendarConfirmationDialog'
import { formatDateInput } from './dateTime'
import { formatInstrumentQuantity, formatMoney, toKopecks } from './money'

const monthFormatter = new Intl.DateTimeFormat('ru-RU', {
  month: 'long', year: 'numeric',
})
const monthNameFormatter = new Intl.DateTimeFormat('ru-RU', { month: 'long' })
const monthNames = Array.from({ length: 12 }, (_, index) =>
  monthNameFormatter.format(new Date(2020, index, 1)),
)
const weekdays = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']

type CalendarState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; calendar: PortfolioCalendar }

type Props = {
  portfolioId: number
  initialMonth?: Date | null
  refreshVersion: number
  onChanged: () => void
  onOpenPayments: () => void
}

function eventLabel(kind: CalendarEvent['kind']): string {
  switch (kind) {
    case 'coupon': return 'Купон'
    case 'redemption': return 'Погашение'
    case 'dividend': return 'Дивиденд'
    case 'split': return 'Сплит'
    case 'consolidation': return 'Консолидация'
  }
}

function displayDate(value: string): string {
  return `${value.slice(8, 10)}.${value.slice(5, 7)}.${value.slice(0, 4)}`
}

export default function CalendarTab({
  portfolioId, initialMonth, refreshVersion, onChanged, onOpenPayments,
}: Props) {
  const [month, setMonth] = useState(() => {
    const date = initialMonth ?? new Date()
    return new Date(date.getFullYear(), date.getMonth(), 1)
  })
  const [selectedDay, setSelectedDay] = useState<number | null>(null)
  const [state, setState] = useState<CalendarState>({ status: 'loading' })
  const [confirming, setConfirming] = useState<CalendarEvent | null>(null)
  const [removingId, setRemovingId] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const firstYear = Math.min(1900, month.getFullYear())
  const lastYear = Math.max(2100, month.getFullYear())
  const years = Array.from({ length: lastYear - firstYear + 1 }, (_, index) => firstYear + index)

  useEffect(() => {
    if (!initialMonth) return
    setMonth(new Date(initialMonth.getFullYear(), initialMonth.getMonth(), 1))
    setSelectedDay(initialMonth.getDate())
  }, [initialMonth])

  useEffect(() => {
    const controller = new AbortController()
    setState({ status: 'loading' })
    void loadPortfolioCalendar(portfolioId, month, controller.signal)
      .then((calendar) => {
        if (!controller.signal.aborted) setState({ status: 'ready', calendar })
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ status: 'error' })
      })
    return () => controller.abort()
  }, [portfolioId, month, refreshVersion])

  function changeMonth(offset: number) {
    setMonth(new Date(month.getFullYear(), month.getMonth() + offset, 1))
    setSelectedDay(null)
    setActionError(null)
  }

  function selectMonth(year: number, monthIndex: number) {
    if (year === month.getFullYear() && monthIndex === month.getMonth()) return
    setMonth(new Date(year, monthIndex, 1))
    setSelectedDay(null)
    setActionError(null)
  }

  async function removeConfirmation(event: CalendarEvent) {
    if (!window.confirm(
      `Отменить подтверждение выплаты по ${event.ticker}? Связанная денежная операция будет удалена, даже если её сумма редактировалась вручную.`,
    )) return
    setRemovingId(`payment-${event.id}`)
    setActionError(null)
    try {
      await deleteCalendarConfirmation(portfolioId, event.id)
      onChanged()
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : 'Не удалось отменить подтверждение.')
    } finally {
      setRemovingId(null)
    }
  }

  async function removeAction(event: CalendarEvent) {
    if (!window.confirm(
      `Удалить ${eventLabel(event.kind).toLowerCase()} по ${event.ticker}? Количество бумаг будет пересчитано.`,
    )) return
    setRemovingId(`action-${event.id}`)
    setActionError(null)
    try {
      await deleteCorporateAction(portfolioId, event.id)
      onChanged()
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : 'Не удалось удалить событие.')
    } finally {
      setRemovingId(null)
    }
  }

  const events = state.status === 'ready' ? state.calendar.events : []
  const daysInMonth = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate()
  const firstWeekday = (month.getDay() + 6) % 7
  const eventDays = new Map<number, number>()
  for (const event of events) {
    const day = Number(event.payment_date.slice(8, 10))
    eventDays.set(day, (eventDays.get(day) ?? 0) + 1)
  }
  const visibleEvents = selectedDay === null
    ? events
    : events.filter((event) => Number(event.payment_date.slice(8, 10)) === selectedDay)

  return (
    <div className="portfolio-calendar-view">
      <div className="calendar-month-header">
        <div className="calendar-month-pickers">
          <select
            aria-label="Месяц календаря"
            value={month.getMonth()}
            onChange={(event) => selectMonth(month.getFullYear(), Number(event.target.value))}
          >
            {monthNames.map((name, index) => (
              <option value={index} key={name}>{name}</option>
            ))}
          </select>
          <select
            aria-label="Год календаря"
            value={month.getFullYear()}
            onChange={(event) => selectMonth(Number(event.target.value), month.getMonth())}
          >
            {years.map((year) => <option value={year} key={year}>{year}</option>)}
          </select>
        </div>
        <div className="calendar-month-actions">
          <button type="button" onClick={() => changeMonth(-1)} aria-label="Предыдущий месяц">‹</button>
          <button type="button" onClick={() => changeMonth(1)} aria-label="Следующий месяц">›</button>
        </div>
      </div>

      {state.status === 'loading' && (
        <div className="empty-state" role="status"><p>Загружаем события…</p></div>
      )}
      {state.status === 'error' && (
        <div className="empty-state" role="alert"><p>Не удалось загрузить календарь.</p></div>
      )}
      {state.status === 'ready' && (
        <>
          {state.calendar.schedule_status === 'cached' && (
            <p className="portfolio-detail-note" role="status">
              Расписание T‑Invest сейчас недоступно. Показаны сохранённые события.
            </p>
          )}
          <div className="calendar-month-grid" aria-label={`Календарь: ${monthFormatter.format(month)}`}>
            {weekdays.map((day) => <span className="calendar-weekday" key={day}>{day}</span>)}
            {Array.from({ length: firstWeekday }, (_, index) => (
              <span className="calendar-empty-day" key={`empty-${index}`} />
            ))}
            {Array.from({ length: daysInMonth }, (_, index) => {
              const day = index + 1
              const count = eventDays.get(day) ?? 0
              const date = new Date(month.getFullYear(), month.getMonth(), day)
              return (
                <button
                  className={`calendar-day${count ? ' calendar-day-has-events' : ''}${selectedDay === day ? ' calendar-day-selected' : ''}`}
                  key={day}
                  type="button"
                  aria-label={`${formatDateInput(date)}${count ? `, событий: ${count}` : ''}`}
                  aria-pressed={selectedDay === day}
                  onClick={() => setSelectedDay(selectedDay === day ? null : day)}
                >
                  <span>{day}</span>
                  {count > 0 && <small>{count}</small>}
                </button>
              )
            })}
          </div>
          <div className="calendar-events-header">
            <h3>{selectedDay === null ? 'События месяца' : `События ${formatDateInput(new Date(month.getFullYear(), month.getMonth(), selectedDay))}`}</h3>
            {selectedDay !== null && (
              <button className="secondary-button" type="button" onClick={() => setSelectedDay(null)}>
                Показать все
              </button>
            )}
          </div>
          {actionError && <p className="operation-delete-error" role="alert">{actionError}</p>}
          {visibleEvents.length === 0 ? (
            <div className="empty-state"><p>На выбранный период событий нет.</p></div>
          ) : (
            <div className="calendar-event-list">
              {visibleEvents.map((event) => (
                <article className="calendar-event" key={`${event.status}-${event.kind}-${event.id}`}>
                  <div className="calendar-event-date">
                    <strong>{displayDate(event.payment_date)}</strong>
                    <span className={`trade-kind cash-kind-${event.kind}`}>{eventLabel(event.kind)}</span>
                  </div>
                  <div className="calendar-event-main">
                    <strong>{event.ticker} · {event.name}</strong>
                    <small>
                      {event.status === 'applied'
                        ? `Коэффициент: ${event.before_quantity} → ${event.after_quantity} · После события: ${formatInstrumentQuantity(event.instrument_quantity)}`
                        : `${event.record_date ? `Дата отсечки: ${displayDate(event.record_date)} · ` : ''}${formatInstrumentQuantity(event.instrument_quantity)}`}
                    </small>
                  </div>
                  <div className="calendar-event-amount">
                    {event.status === 'applied' ? (
                      <strong>{event.before_quantity} → {event.after_quantity}</strong>
                    ) : (
                      <strong>{formatMoney(toKopecks(event.status === 'received' ? event.received_amount : event.expected_total_amount))}</strong>
                    )}
                    <small>{event.status === 'applied' ? 'Применено' : event.status === 'received' ? 'Получено' : 'Ожидается'}</small>
                    {event.kind === 'dividend' && toKopecks(event.tax_withheld) !== null && toKopecks(event.tax_withheld) !== 0n && (
                      <small>Налог: {formatMoney(toKopecks(event.tax_withheld))}</small>
                    )}
                  </div>
                  <div className="calendar-event-actions">
                    {event.status === 'applied' ? (
                      <button className="delete-operation-button" type="button" onClick={() => void removeAction(event)} disabled={removingId !== null}>
                        {removingId === `action-${event.id}` ? 'Удаляем…' : 'Удалить'}
                      </button>
                    ) : event.status === 'received' ? (
                      <>
                        <button className="edit-operation-button" type="button" onClick={onOpenPayments}>
                          К выплате
                        </button>
                        <button
                          className="delete-operation-button"
                          type="button"
                          onClick={() => void removeConfirmation(event)}
                          disabled={removingId !== null}
                        >
                          {removingId === `payment-${event.id}` ? 'Отменяем…' : 'Отменить'}
                        </button>
                      </>
                    ) : event.kind === 'coupon' || event.kind === 'redemption' || event.kind === 'dividend' ? (
                      <button className="primary-button" type="button" onClick={() => setConfirming(event)}>
                        Подтвердить
                      </button>
                    ) : null}
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      )}
      {confirming && (
        <CalendarConfirmationDialog
          key={confirming.id}
          portfolioId={portfolioId}
          event={confirming}
          onClose={() => setConfirming(null)}
          onSaved={() => {
            setConfirming(null)
            onChanged()
          }}
        />
      )}
    </div>
  )
}
