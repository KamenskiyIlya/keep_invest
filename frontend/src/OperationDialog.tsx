import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  createCashOperation,
  createTrade,
  getOrCreateAsset,
  searchInstruments,
  type Asset,
  type InstrumentCandidate,
} from './api/operations'
import type { PositionOverview } from './api/portfolios'

type OperationKind = 'buy' | 'sell' | 'deposit' | 'withdrawal'
type SelectedInstrument = { uid: string; assetId?: number; ticker: string; name: string; lot: number }

const kinds: { id: OperationKind; label: string }[] = [
  { id: 'buy', label: 'Покупка' },
  { id: 'sell', label: 'Продажа' },
  { id: 'deposit', label: 'Пополнение' },
  { id: 'withdrawal', label: 'Вывод' },
]

function localDateTimeNow(): string {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
}

function normalizedDecimal(value: string): string {
  return value.trim().replace(',', '.')
}

function isValidAmount(value: string, decimalPlaces: number, allowZero = false): boolean {
  const normalized = normalizedDecimal(value)
  if (!new RegExp(`^\\d+(?:\\.\\d{1,${decimalPlaces}})?$`).test(normalized)) return false
  return allowZero ? Number(normalized) >= 0 : Number(normalized) > 0
}

type Props = {
  portfolioId: number
  assets: Asset[]
  positions: PositionOverview[] | null
  onClose: () => void
  onComplete: (kind: OperationKind) => void
}

export default function OperationDialog({ portfolioId, assets, positions, onClose, onComplete }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [kind, setKind] = useState<OperationKind>('buy')
  const [query, setQuery] = useState('')
  const [selectedInstrument, setSelectedInstrument] = useState<SelectedInstrument | null>(null)
  const [remoteMatches, setRemoteMatches] = useState<InstrumentCandidate[]>([])
  const [searching, setSearching] = useState(false)
  const [searchError, setSearchError] = useState(false)
  const [sellAssetId, setSellAssetId] = useState('')
  const [quantity, setQuantity] = useState('')
  const [pricePerLot, setPricePerLot] = useState('')
  const [amount, setAmount] = useState('')
  const [commission, setCommission] = useState('0')
  const [occurredAt, setOccurredAt] = useState(localDateTimeNow)
  const [comment, setComment] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    const dialog = dialogRef.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])

  useEffect(() => {
    if (kind !== 'buy' || selectedInstrument || query.trim().length < 2) {
      setRemoteMatches([])
      setSearching(false)
      setSearchError(false)
      return
    }
    const controller = new AbortController()
    setSearching(true)
    setSearchError(false)
    const timer = window.setTimeout(() => {
      void searchInstruments(query.trim(), controller.signal)
        .then((matches) => setRemoteMatches(matches.slice(0, 10)))
        .catch(() => {
          if (!controller.signal.aborted) {
            setRemoteMatches([])
            setSearchError(true)
          }
        })
        .finally(() => {
          if (!controller.signal.aborted) setSearching(false)
        })
    }, 300)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [kind, query, selectedInstrument])

  const localMatches = kind === 'buy' && !selectedInstrument && query.trim().length >= 2
    ? assets.filter((asset) =>
        asset.kind !== 'bond' &&
        `${asset.ticker} ${asset.name}`.toLocaleLowerCase('ru-RU')
          .includes(query.trim().toLocaleLowerCase('ru-RU')),
      ).slice(0, 5)
    : []
  const localUids = new Set(localMatches.map((asset) => asset.instrument_uid))
  const suggestions = remoteMatches.filter((candidate) => !localUids.has(candidate.uid))
  const ownedAssets = assets.filter((asset) =>
    asset.kind !== 'bond' && positions?.some((position) => position.assetId === asset.id),
  )
  const isTrade = kind === 'buy' || kind === 'sell'

  function changeKind(nextKind: OperationKind) {
    setKind(nextKind)
    setError(null)
    setQuery('')
    setSelectedInstrument(null)
    setSellAssetId('')
  }

  function selectInstrument(instrument: SelectedInstrument) {
    setSelectedInstrument(instrument)
    setQuery(`${instrument.ticker} — ${instrument.name}`)
    setRemoteMatches([])
    setError(null)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)

    if (!isValidAmount(commission, 2, true)) {
      setError('Укажите корректную комиссию в рублях.')
      return
    }
    if (isTrade && (!Number.isSafeInteger(Number(quantity)) || Number(quantity) <= 0)) {
      setError('Количество лотов должно быть целым положительным числом.')
      return
    }
    if (isTrade && !isValidAmount(pricePerLot, 8)) {
      setError('Укажите корректную цену за один лот.')
      return
    }
    if (!isTrade && !isValidAmount(amount, 2)) {
      setError('Укажите корректную сумму в рублях.')
      return
    }
    if (kind === 'buy' && !selectedInstrument) {
      setError('Выберите бумагу из подсказок.')
      return
    }
    if (kind === 'sell' && !sellAssetId) {
      setError('Выберите бумагу из портфеля.')
      return
    }

    setSaving(true)
    try {
      const timestamp = new Date(occurredAt).toISOString()
      const common = {
        commission: normalizedDecimal(commission),
        occurred_at: timestamp,
        comment: comment.trim() || null,
      }

      if (kind === 'buy' || kind === 'sell') {
        const assetId = kind === 'buy'
          ? selectedInstrument!.assetId ?? (await getOrCreateAsset(selectedInstrument!.uid)).id
          : Number(sellAssetId)
        await createTrade(portfolioId, {
          ...common,
          asset_id: assetId,
          kind,
          lot_quantity: Number(quantity),
          price_per_lot: normalizedDecimal(pricePerLot),
        })
      } else {
        await createCashOperation(portfolioId, {
          ...common,
          kind,
          amount: normalizedDecimal(amount),
        })
      }
      onComplete(kind)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Не удалось сохранить операцию.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <dialog
      className="operation-dialog"
      ref={dialogRef}
      aria-labelledby="operation-dialog-title"
      onCancel={(event) => {
        if (saving) event.preventDefault()
        else onClose()
      }}
    >
      <div className="operation-dialog-header">
        <h2 id="operation-dialog-title">Добавить операцию</h2>
        <button className="operation-close" type="button" onClick={onClose} disabled={saving} aria-label="Закрыть">×</button>
      </div>
      <form className="operation-form" onSubmit={(event) => void handleSubmit(event)}>
        <div className="operation-kind-picker" aria-label="Вид операции">
          {kinds.map((item) => (
            <button
              key={item.id}
              type="button"
              className={kind === item.id ? 'operation-kind-active' : ''}
              aria-pressed={kind === item.id}
              onClick={() => changeKind(item.id)}
              disabled={saving}
            >
              {item.label}
            </button>
          ))}
        </div>

        {kind === 'buy' && (
          <div className="operation-field">
            <label htmlFor="operation-instrument">Бумага</label>
            <input
              id="operation-instrument"
              autoComplete="off"
              placeholder="Тикер или название"
              value={query}
              onChange={(event) => {
                setQuery(event.target.value)
                setSelectedInstrument(null)
              }}
              disabled={saving}
              required
            />
            {!selectedInstrument && query.trim().length >= 2 && (
              <div className="instrument-suggestions">
                {localMatches.map((asset) => (
                  <button
                    key={asset.instrument_uid}
                    type="button"
                    onClick={() => selectInstrument({
                      uid: asset.instrument_uid,
                      assetId: asset.id,
                      ticker: asset.ticker,
                      name: asset.name,
                      lot: asset.lot,
                    })}
                  >
                    <strong>{asset.ticker}</strong> {asset.name} <small>Лот: {asset.lot}</small>
                  </button>
                ))}
                {suggestions.map((candidate) => (
                  <button
                    key={candidate.uid}
                    type="button"
                    onClick={() => selectInstrument({
                      uid: candidate.uid,
                      ticker: candidate.ticker,
                      name: candidate.name,
                      lot: candidate.lot,
                    })}
                  >
                    <strong>{candidate.ticker}</strong> {candidate.name}
                    <small>{candidate.class_code} · лот: {candidate.lot}</small>
                  </button>
                ))}
                {searching && <p>Ищем бумаги…</p>}
                {searchError && <p>Не удалось выполнить поиск. Попробуйте ещё раз.</p>}
                {!searching && !searchError && localMatches.length === 0 && suggestions.length === 0 && <p>Бумаги не найдены.</p>}
              </div>
            )}
            {selectedInstrument && <small>Размер лота: {selectedInstrument.lot}</small>}
          </div>
        )}

        {kind === 'sell' && (
          <div className="operation-field">
            <label htmlFor="operation-sell-asset">Бумага</label>
            <select id="operation-sell-asset" value={sellAssetId} onChange={(event) => setSellAssetId(event.target.value)} required disabled={saving}>
              <option value="">Выберите бумагу из портфеля</option>
              {ownedAssets.map((asset) => (
                <option key={asset.id} value={asset.id}>{asset.ticker} — {asset.name}</option>
              ))}
            </select>
            {ownedAssets.length === 0 && (
              <small>{positions === null ? 'Загружаем позиции портфеля…' : 'В портфеле нет бумаг для продажи.'}</small>
            )}
          </div>
        )}

        {isTrade ? (
          <div className="operation-fields-row">
            <div className="operation-field">
              <label htmlFor="operation-quantity">Количество лотов</label>
              <input id="operation-quantity" type="number" min="1" step="1" value={quantity} onChange={(event) => setQuantity(event.target.value)} required disabled={saving} />
            </div>
            <div className="operation-field">
              <label htmlFor="operation-price">Цена за один лот, ₽</label>
              <input id="operation-price" inputMode="decimal" placeholder="0,00" value={pricePerLot} onChange={(event) => setPricePerLot(event.target.value)} required disabled={saving} />
            </div>
          </div>
        ) : (
          <div className="operation-field">
            <label htmlFor="operation-amount">Сумма, ₽</label>
            <input id="operation-amount" inputMode="decimal" placeholder="0,00" value={amount} onChange={(event) => setAmount(event.target.value)} required disabled={saving} />
          </div>
        )}

        <div className="operation-fields-row">
          <div className="operation-field">
            <label htmlFor="operation-commission">Комиссия, ₽</label>
            <input id="operation-commission" inputMode="decimal" value={commission} onChange={(event) => setCommission(event.target.value)} required disabled={saving} />
          </div>
          <div className="operation-field">
            <label htmlFor="operation-date">Дата и время</label>
            <input id="operation-date" type="datetime-local" value={occurredAt} onChange={(event) => setOccurredAt(event.target.value)} required disabled={saving} />
          </div>
        </div>

        <div className="operation-field">
          <label htmlFor="operation-comment">Комментарий <span>(необязательно)</span></label>
          <textarea id="operation-comment" rows={2} value={comment} onChange={(event) => setComment(event.target.value)} disabled={saving} />
        </div>

        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="operation-form-actions">
          <button className="secondary-button" type="button" onClick={onClose} disabled={saving}>Отмена</button>
          <button className="primary-button" type="submit" disabled={saving || (kind === 'sell' && ownedAssets.length === 0)}>
            {saving ? 'Сохраняем…' : 'Сохранить'}
          </button>
        </div>
      </form>
    </dialog>
  )
}
