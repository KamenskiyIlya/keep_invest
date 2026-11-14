import { useEffect, useRef, useState, type FormEvent } from 'react'
import { parseISO } from 'date-fns'
import { DayPicker } from 'react-day-picker'
import { ru } from 'react-day-picker/locale'
import 'react-day-picker/style.css'
import { confirmCalendarEvent, type CalendarEvent } from './api/calendar'
import {
  formatDateInput,
  formatDateTyping,
  formatTimeInput,
  formatTimeTyping,
  parseDateInput,
  parseOperationDateTime,
} from './dateTime'
import { formatInstrumentQuantity, formatMoney, toKopecks, toMoneyInput } from './money'

type Props = {
  portfolioId: number
  event: CalendarEvent
  onClose: () => void
  onSaved: () => void
}

export default function CalendarConfirmationDialog({
  portfolioId, event, onClose, onSaved,
}: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const dateInputRef = useRef<HTMLInputElement>(null)
  const [amount, setAmount] = useState(event.expected_total_amount ?? '')
  const [taxWithheld, setTaxWithheld] = useState('0')
  const [quantity, setQuantity] = useState(
    event.kind === 'redemption' ? String(event.instrument_quantity) : '',
  )
  const [operationDate, setOperationDate] = useState(() => formatDateInput(parseISO(event.payment_date)))
  const [operationTime, setOperationTime] = useState(formatTimeInput(new Date()))
  const [calendarMonth, setCalendarMonth] = useState(() => parseISO(event.payment_date))
  const [calendarOpen, setCalendarOpen] = useState(false)
  const [comment, setComment] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const grossAmount = event.kind === 'dividend' ? toKopecks(amount.trim().replace(',', '.')) : null
  const taxAmount = event.kind === 'dividend' ? toKopecks(taxWithheld.trim().replace(',', '.')) : null
  const netAmount = grossAmount !== null && taxAmount !== null
    ? grossAmount - taxAmount : null

  useEffect(() => {
    const dialog = dialogRef.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])

  async function handleSubmit(submitEvent: FormEvent<HTMLFormElement>) {
    submitEvent.preventDefault()
    setError(null)
    const normalizedAmount = amount.trim().replace(',', '.')
    if (!/^\d+(?:\.\d{1,2})?$/.test(normalizedAmount) ||
      (toKopecks(normalizedAmount) ?? 0n) <= 0n) {
      setError(event.kind === 'dividend'
        ? 'Укажите начисленную сумму в рублях и копейках.'
        : 'Укажите полученную сумму в рублях и копейках.')
      return
    }
    const normalizedTax = taxWithheld.trim().replace(',', '.')
    if (event.kind === 'dividend' && (!/^\d+(?:\.\d{1,2})?$/.test(normalizedTax) || netAmount === null || netAmount <= 0n)) {
      setError('Укажите корректный налог: он должен быть меньше начисленных дивидендов.')
      return
    }
    const occurredAt = parseOperationDateTime(operationDate, operationTime)
    if (!occurredAt) {
      setError('Укажите дату и время в формате ДД.ММ.ГГГГ и ЧЧ:ММ.')
      return
    }
    const instrumentQuantity = Number(quantity)
    if (event.kind === 'redemption' &&
      (!Number.isSafeInteger(instrumentQuantity) || instrumentQuantity <= 0)) {
      setError('Укажите количество погашенных облигаций.')
      return
    }

    setSaving(true)
    try {
      await confirmCalendarEvent(portfolioId, event.id, {
        amount: event.kind === 'dividend' ? toMoneyInput(netAmount) : normalizedAmount,
        tax_withheld: event.kind === 'dividend' ? normalizedTax : '0',
        occurred_at: occurredAt.toISOString(),
        quantity: event.kind === 'redemption' ? instrumentQuantity : null,
        comment: comment.trim() || null,
      })
      onSaved()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Не удалось подтвердить выплату.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <dialog
      className="operation-dialog"
      ref={dialogRef}
      aria-labelledby="calendar-confirm-title"
      onCancel={(cancelEvent) => {
        if (saving || calendarOpen) cancelEvent.preventDefault()
        if (calendarOpen) setCalendarOpen(false)
        else if (!saving) onClose()
      }}
    >
      <div className="operation-dialog-header">
        <h2 id="calendar-confirm-title">Подтвердить выплату</h2>
        <button className="operation-close" type="button" onClick={onClose} disabled={saving} aria-label="Закрыть">×</button>
      </div>
      <form className="operation-form" onSubmit={(submitEvent) => void handleSubmit(submitEvent)}>
        <p className="calendar-confirm-context">
          <strong>{event.ticker}</strong> · {event.name}
          <span>Ожидается: {formatMoney(toKopecks(event.expected_total_amount))}</span>
          <span>Если выплата уже внесена вручную, удалите её перед подтверждением.</span>
        </p>
        <div className="operation-field">
          <label htmlFor="calendar-confirm-amount">{event.kind === 'dividend' ? 'Начислено дивидендов, ₽' : 'Фактически зачислено, ₽'}</label>
          <input
            id="calendar-confirm-amount"
            value={amount}
            onChange={(inputEvent) => setAmount(inputEvent.target.value)}
            inputMode="decimal"
            placeholder="0,00"
            required
            disabled={saving}
          />
        </div>
        {event.kind === 'dividend' && (
          <div className="operation-field">
            <label htmlFor="calendar-confirm-tax">Удержанный налог, ₽</label>
            <input id="calendar-confirm-tax" value={taxWithheld} onChange={(inputEvent) => setTaxWithheld(inputEvent.target.value)} inputMode="decimal" required disabled={saving} />
            {netAmount !== null && netAmount > 0n && <small>Зачислено на счёт: {formatMoney(netAmount)}</small>}
          </div>
        )}
        {event.kind === 'redemption' && (
          <div className="operation-field">
            <label htmlFor="calendar-confirm-quantity">Погашено облигаций</label>
            <input
              id="calendar-confirm-quantity"
              type="number"
              min="1"
              step="1"
              value={quantity}
              onChange={(inputEvent) => setQuantity(inputEvent.target.value)}
              required
              disabled={saving}
            />
            <small>На дату отсечки: {formatInstrumentQuantity(event.instrument_quantity)}</small>
          </div>
        )}
        <div className="operation-fields-row">
          <div className="operation-field">
            <label htmlFor="calendar-confirm-date">Дата поступления</label>
            <div className="operation-date-input">
              <input
                id="calendar-confirm-date"
                ref={dateInputRef}
                value={operationDate}
                onChange={(inputEvent) => {
                  const value = formatDateTyping(inputEvent.target.value)
                  setOperationDate(value)
                  const parsed = parseDateInput(value)
                  if (parsed) setCalendarMonth(parsed)
                }}
                inputMode="numeric"
                placeholder="ДД.ММ.ГГГГ"
                maxLength={10}
                required
                disabled={saving}
              />
              <button
                className="operation-calendar-toggle"
                type="button"
                aria-label="Выбрать дату в календаре"
                aria-expanded={calendarOpen}
                onClick={() => setCalendarOpen((open) => !open)}
                disabled={saving}
              >
                <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <rect x="3" y="5" width="18" height="16" rx="2" />
                  <path d="M7 3v4M17 3v4M3 10h18" />
                </svg>
              </button>
            </div>
          </div>
          <div className="operation-field">
            <label htmlFor="calendar-confirm-time">Время поступления</label>
            <input
              id="calendar-confirm-time"
              value={operationTime}
              onChange={(inputEvent) => setOperationTime(formatTimeTyping(inputEvent.target.value))}
              inputMode="numeric"
              placeholder="ЧЧ:ММ"
              maxLength={5}
              required
              disabled={saving}
            />
          </div>
        </div>
        {calendarOpen && (
          <div className="operation-calendar">
            <DayPicker
              mode="single"
              locale={ru}
              weekStartsOn={1}
              selected={parseDateInput(operationDate) ?? undefined}
              month={calendarMonth}
              onMonthChange={setCalendarMonth}
              captionLayout="dropdown"
              startMonth={new Date(1900, 0)}
              endMonth={new Date(new Date().getFullYear() + 10, 11)}
              reverseYears
              onSelect={(day) => {
                if (!day) return
                setOperationDate(formatDateInput(day))
                setCalendarMonth(day)
                setCalendarOpen(false)
                dateInputRef.current?.focus()
              }}
            />
          </div>
        )}
        <div className="operation-field">
          <label htmlFor="calendar-confirm-comment">Комментарий <span>(необязательно)</span></label>
          <textarea
            id="calendar-confirm-comment"
            rows={2}
            value={comment}
            onChange={(inputEvent) => setComment(inputEvent.target.value)}
            disabled={saving}
          />
        </div>
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="operation-form-actions">
          <button className="secondary-button" type="button" onClick={onClose} disabled={saving}>Отмена</button>
          <button className="primary-button" type="submit" disabled={saving}>
            {saving ? 'Сохраняем…' : 'Подтвердить'}
          </button>
        </div>
      </form>
    </dialog>
  )
}
