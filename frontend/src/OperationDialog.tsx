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
import { formatLotQuantity } from './money'

type OperationKind = 'buy' | 'sell' | 'deposit' | 'withdrawal'
type InstrumentOption = {
  uid: string
  assetId?: number
  ticker: string
  name: string
  lot: number
  isin: string | null
  classCode: string | null
}

function isMainTradingMode(classCode: string | null): boolean {
  return classCode === 'TQBR' || classCode === 'TQTF'
}

function tradingModeLabel(classCode: string | null): string {
  if (isMainTradingMode(classCode)) return `Основные торги Мосбиржи · ${classCode}`
  if (classCode) return `Режим торгов · ${classCode}`
  return 'Режим торгов не указан'
}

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
  const [selectedInstrument, setSelectedInstrument] = useState<InstrumentOption | null>(null)
  const [remoteMatches, setRemoteMatches] = useState<InstrumentCandidate[]>([])
  const [searching, setSearching] = useState(false)
  const [searchError, setSearchError] = useState(false)
  const [sellAssetId, setSellAssetId] = useState('')
  const [quantity, setQuantity] = useState('')
  const [pricePerInstrument, setPricePerInstrument] = useState('')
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
    setRemoteMatches([])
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
  const optionsByUid = new Map<string, InstrumentOption>()
  for (const asset of localMatches) {
    optionsByUid.set(asset.instrument_uid, {
      uid: asset.instrument_uid,
      assetId: asset.id,
      ticker: asset.ticker,
      name: asset.name,
      lot: asset.lot,
      isin: asset.isin,
      classCode: asset.class_code,
    })
  }
  for (const candidate of remoteMatches) {
    const saved = optionsByUid.get(candidate.uid)
    optionsByUid.set(candidate.uid, {
      uid: candidate.uid,
      assetId: saved?.assetId,
      ticker: candidate.ticker,
      name: candidate.name,
      lot: candidate.lot,
      isin: candidate.isin ?? saved?.isin ?? null,
      classCode: candidate.class_code || saved?.classCode || null,
    })
  }
  const options = Array.from(optionsByUid.values())
  const mainOptions = options.filter((option) => isMainTradingMode(option.classCode))
  const otherOptions = options.filter((option) => !isMainTradingMode(option.classCode))
  const ownedAssets = assets.filter((asset) =>
    asset.kind !== 'bond' && positions?.some((position) => position.assetId === asset.id),
  )
  const isTrade = kind === 'buy' || kind === 'sell'
  const selectedLotSize = kind === 'buy'
    ? selectedInstrument?.lot
    : kind === 'sell' ? ownedAssets.find((asset) => asset.id === Number(sellAssetId))?.lot : undefined
  const instrumentQuantity = Number(quantity)
  const lotQuantity = selectedLotSize && Number.isSafeInteger(instrumentQuantity)
    && instrumentQuantity > 0 && instrumentQuantity % selectedLotSize === 0
    ? instrumentQuantity / selectedLotSize : null

  function changeKind(nextKind: OperationKind) {
    setKind(nextKind)
    setError(null)
    setQuery('')
    setSelectedInstrument(null)
    setSellAssetId('')
  }

  function selectInstrument(instrument: InstrumentOption) {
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
    if (isTrade && (!Number.isSafeInteger(instrumentQuantity) || instrumentQuantity <= 0)) {
      setError('Количество бумаг должно быть целым положительным числом.')
      return
    }
    if (isTrade && selectedLotSize && lotQuantity === null) {
      setError(`Количество бумаг должно быть кратно размеру лота (${selectedLotSize} шт.).`)
      return
    }
    if (isTrade && !isValidAmount(pricePerInstrument, 20)) {
      setError('Укажите корректную цену за одну бумагу.')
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
          instrument_quantity: instrumentQuantity,
          price_per_instrument: normalizedDecimal(pricePerInstrument),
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
                {[
                  { title: 'Основные торги', options: mainOptions },
                  { title: 'Другие режимы торгов', options: otherOptions },
                ].filter((group) => group.options.length > 0).map((group) => (
                  <div key={group.title} className="instrument-suggestion-group">
                    <div className="instrument-suggestion-group-title">{group.title}</div>
                    {group.options.map((option) => (
                      <button key={option.uid} type="button" onClick={() => selectInstrument(option)}>
                        <strong>{option.ticker}</strong> {option.name}
                        <small>
                          {tradingModeLabel(option.classCode)}
                          {option.isin && ` · ISIN ${option.isin}`}
                          {' · '}
                          Лот: {option.lot} шт.
                        </small>
                      </button>
                    ))}
                  </div>
                ))}
                {searching && <p>Ищем бумаги…</p>}
                {searchError && <p>Не удалось выполнить поиск. Попробуйте ещё раз.</p>}
                {!searching && !searchError && options.length === 0 && <p>Бумаги не найдены.</p>}
              </div>
            )}
            {selectedInstrument && (
              <small>
                {tradingModeLabel(selectedInstrument.classCode)}
                {selectedInstrument.isin && ` · ISIN ${selectedInstrument.isin}`}
                {' · '}
                Лот: {selectedInstrument.lot} шт.
              </small>
            )}
          </div>
        )}

        {kind === 'sell' && (
          <div className="operation-field">
            <label htmlFor="operation-sell-asset">Бумага</label>
            <select id="operation-sell-asset" value={sellAssetId} onChange={(event) => setSellAssetId(event.target.value)} required disabled={saving}>
              <option value="">Выберите бумагу из портфеля</option>
              {ownedAssets.map((asset) => (
                <option key={asset.id} value={asset.id}>
                  {asset.ticker} — {asset.name} · {tradingModeLabel(asset.class_code)}
                  {asset.isin && ` · ISIN ${asset.isin}`}
                </option>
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
              <label htmlFor="operation-quantity">Количество бумаг</label>
              <input id="operation-quantity" type="number" min="1" step="1" value={quantity} onChange={(event) => setQuantity(event.target.value)} required disabled={saving} />
              {selectedLotSize && <small>
                {lotQuantity === null
                  ? `В одном лоте ${selectedLotSize} шт. Укажите количество, кратное размеру лота.`
                  : `${formatLotQuantity(lotQuantity)} · по ${selectedLotSize} шт. в лоте`}
              </small>}
            </div>
            <div className="operation-field">
              <label htmlFor="operation-price">Цена за одну бумагу, ₽</label>
              <input id="operation-price" inputMode="decimal" placeholder="0,00" value={pricePerInstrument} onChange={(event) => setPricePerInstrument(event.target.value)} required disabled={saving} />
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
