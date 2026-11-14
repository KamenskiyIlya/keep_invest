import { useEffect, useRef, useState, type FormEvent } from 'react'
import { DayPicker } from 'react-day-picker'
import { ru } from 'react-day-picker/locale'
import 'react-day-picker/style.css'
import { createCorporateAction } from './api/calendar'
import {
  createBondPayment,
  createBondTrade,
  createCashOperation,
  createDividend,
  createTrade,
  getOrCreateAsset,
  searchInstruments,
  updateBondPayment,
  updateBondTrade,
  updateCashOperation,
  updateDividend,
  updateTrade,
  type Asset,
  type BondPayment,
  type CashOperation,
  type DividendPayment,
  type InstrumentCandidate,
  type Trade,
} from './api/operations'
import type { PositionOverview } from './api/portfolios'
import {
  formatDateInput,
  formatDateTyping,
  formatTimeInput,
  formatTimeTyping,
  parseDateInput,
  parseOperationDateTime,
} from './dateTime'
import { formatLotQuantity, formatMoney, toKopecks, toMoneyInput } from './money'

type OperationKind = 'buy' | 'sell' | 'deposit' | 'withdrawal' | 'coupon' | 'redemption' | 'dividend' | 'split' | 'consolidation'
type InstrumentOption = {
  uid: string
  assetId?: number
  ticker: string
  name: string
  lot: number
  isin: string | null
  classCode: string | null
  kind: Asset['kind']
}

function isMainTradingMode(classCode: string | null): boolean {
  return classCode === 'TQBR' || classCode === 'TQTF' || classCode === 'TQOB'
}

function tradingModeLabel(classCode: string | null): string {
  if (isMainTradingMode(classCode)) return `Основные торги Мосбиржи · ${classCode}`
  if (classCode) return `Режим торгов · ${classCode}`
  return 'Режим торгов не указан'
}

const kindGroups: { id: OperationKind; label: string }[][] = [
  [
    { id: 'buy', label: 'Покупка' },
    { id: 'sell', label: 'Продажа' },
    { id: 'deposit', label: 'Пополнение' },
    { id: 'withdrawal', label: 'Вывод' },
  ],
  [
    { id: 'dividend', label: 'Дивиденд' },
    { id: 'coupon', label: 'Купон' },
    { id: 'redemption', label: 'Погашение' },
  ],
  [
    { id: 'split', label: 'Сплит' },
    { id: 'consolidation', label: 'Консолидация' },
  ],
]
const kinds = kindGroups.flat()

function normalizedDecimal(value: string): string {
  return value.trim().replace(',', '.')
}

function isValidAmount(value: string, decimalPlaces: number, allowZero = false): boolean {
  const normalized = normalizedDecimal(value)
  if (!new RegExp(`^\\d+(?:\\.\\d{1,${decimalPlaces}})?$`).test(normalized)) return false
  return allowZero ? Number(normalized) >= 0 : Number(normalized) > 0
}

function bondBreakdown(
  nominal: string, quantity: number, percent: string, total: string,
  commission: string, kind: 'buy' | 'sell',
): { clean: bigint; accrued: bigint } | null {
  if (!Number.isSafeInteger(quantity) || quantity <= 0 || !isValidAmount(percent, 6)) return null
  const nominalKopecks = toKopecks(nominal)
  const totalKopecks = toKopecks(normalizedDecimal(total))
  const commissionKopecks = toKopecks(normalizedDecimal(commission))
  if (nominalKopecks === null || totalKopecks === null || commissionKopecks === null) return null
  const [whole, fraction = ''] = normalizedDecimal(percent).split('.')
  const percentUnits = BigInt(whole) * 1_000_000n + BigInt(fraction.padEnd(6, '0'))
  const clean = (nominalKopecks * BigInt(quantity) * percentUnits + 50_000_000n) / 100_000_000n
  const accrued = totalKopecks + (kind === 'buy' ? -commissionKopecks : commissionKopecks) - clean
  return { clean, accrued }
}

function instrumentFromAsset(asset: Asset | undefined): InstrumentOption | null {
  if (!asset) return null
  return {
    uid: asset.instrument_uid,
    assetId: asset.id,
    ticker: asset.ticker,
    name: asset.name,
    lot: asset.lot,
    isin: asset.isin,
    classCode: asset.class_code,
    kind: asset.kind,
  }
}

type Props = {
  portfolioId: number
  assets: Asset[]
  positions: PositionOverview[] | null
  editingPayment?: BondPayment
  editingTrade?: Trade
  editingCashOperation?: CashOperation
  editingDividend?: DividendPayment
  dividendAssetIds?: number[]
  onClose: () => void
  onComplete: (kind: OperationKind, occurredAt: Date) => void
}

export default function OperationDialog({ portfolioId, assets, positions, editingPayment, editingTrade, editingCashOperation, editingDividend, dividendAssetIds = [], onClose, onComplete }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const datePickerRef = useRef<HTMLDivElement>(null)
  const dateInputRef = useRef<HTMLInputElement>(null)
  const tradeAsset = editingTrade ? assets.find((asset) => asset.id === editingTrade.asset_id) : undefined
  const originalTradeIsBond = editingTrade?.bond_details != null
  const initialInstrument = instrumentFromAsset(tradeAsset)
  const tradeGross = editingTrade ? toKopecks(editingTrade.amount_without_commission) : null
  const tradeCommission = editingTrade ? toKopecks(editingTrade.commission) : null
  const [initialDateTime] = useState(() =>
    new Date(editingPayment?.occurred_at ?? editingDividend?.occurred_at ?? editingTrade?.occurred_at ?? editingCashOperation?.occurred_at ?? Date.now()),
  )
  const [kind, setKind] = useState<OperationKind>(editingPayment?.kind ?? (editingDividend ? 'dividend' : undefined) ?? editingTrade?.kind ?? editingCashOperation?.kind ?? 'buy')
  const [query, setQuery] = useState(initialInstrument ? `${initialInstrument.ticker} — ${initialInstrument.name}` : '')
  const [selectedInstrument, setSelectedInstrument] = useState<InstrumentOption | null>(initialInstrument)
  const [selectedBondAsset, setSelectedBondAsset] = useState<Asset | null>(tradeAsset?.bond ? tradeAsset : null)
  const [bondLoading, setBondLoading] = useState(false)
  const [bondError, setBondError] = useState<string | null>(null)
  const [remoteMatches, setRemoteMatches] = useState<InstrumentCandidate[]>([])
  const [searching, setSearching] = useState(false)
  const [searchError, setSearchError] = useState(false)
  const [sellAssetId, setSellAssetId] = useState(editingTrade ? String(editingTrade.asset_id) : '')
  const [paymentAssetId, setPaymentAssetId] = useState(
    editingPayment ? String(editingPayment.asset_id) : editingDividend ? String(editingDividend.asset_id) : '',
  )
  const [corporateAssetId, setCorporateAssetId] = useState('')
  const [beforeQuantity, setBeforeQuantity] = useState('1')
  const [afterQuantity, setAfterQuantity] = useState('2')
  const [quantity, setQuantity] = useState(editingPayment?.quantity?.toString() ?? editingTrade?.instrument_quantity.toString() ?? '')
  const [pricePerInstrument, setPricePerInstrument] = useState(editingTrade?.bond_details ? '' : editingTrade?.price_per_instrument ?? '')
  const [cleanPricePercent, setCleanPricePercent] = useState(editingTrade?.bond_details?.clean_price_percent ?? '')
  const [totalAmount, setTotalAmount] = useState(
    tradeGross !== null && tradeCommission !== null && editingTrade?.bond_details
      ? toMoneyInput(editingTrade.kind === 'buy' ? tradeGross + tradeCommission : tradeGross - tradeCommission)
      : '',
  )
  const [amount, setAmount] = useState(() => editingDividend
    ? toMoneyInput((toKopecks(editingDividend.amount) ?? 0n) + (toKopecks(editingDividend.tax_withheld) ?? 0n))
    : editingPayment?.amount ?? editingCashOperation?.amount ?? '')
  const [taxWithheld, setTaxWithheld] = useState(editingDividend?.tax_withheld ?? '0')
  const [commission, setCommission] = useState(editingTrade?.commission ?? editingCashOperation?.commission ?? '0')
  const [operationDate, setOperationDate] = useState(() => formatDateInput(initialDateTime))
  const [operationTime, setOperationTime] = useState(() => formatTimeInput(initialDateTime))
  const [calendarMonth, setCalendarMonth] = useState(initialDateTime)
  const [calendarOpen, setCalendarOpen] = useState(false)
  const [comment, setComment] = useState(editingPayment?.comment ?? editingDividend?.comment ?? editingTrade?.comment ?? editingCashOperation?.comment ?? '')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    const dialog = dialogRef.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])

  useEffect(() => {
    if (!calendarOpen) return
    function closeOnOutsideClick(event: PointerEvent) {
      if (!datePickerRef.current?.contains(event.target as Node)) setCalendarOpen(false)
    }
    document.addEventListener('pointerdown', closeOnOutsideClick)
    return () => document.removeEventListener('pointerdown', closeOnOutsideClick)
  }, [calendarOpen])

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

  useEffect(() => {
    if (kind !== 'buy' || selectedInstrument?.kind !== 'bond') {
      setSelectedBondAsset(null)
      setBondLoading(false)
      setBondError(null)
      return
    }
    const instrument = selectedInstrument
    const saved = assets.find((asset) => asset.instrument_uid === instrument.uid)
    if (saved?.bond) {
      setSelectedBondAsset(saved)
      setBondLoading(false)
      return
    }
    let active = true
    setSelectedBondAsset(null)
    setBondLoading(true)
    setBondError(null)
    void getOrCreateAsset(instrument.uid)
      .then((asset) => {
        if (active) setSelectedBondAsset(asset)
      })
      .catch((caught) => {
        if (active) setBondError(caught instanceof Error ? caught.message : 'Не удалось загрузить облигацию.')
      })
      .finally(() => {
        if (active) setBondLoading(false)
      })
    return () => { active = false }
  }, [kind, selectedInstrument, assets])

  const localMatches = kind === 'buy' && !selectedInstrument && query.trim().length >= 2
    ? assets.filter((asset) =>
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
      kind: asset.kind,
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
      kind: candidate.kind,
    })
  }
  const options = Array.from(optionsByUid.values()).filter((option) =>
    !editingTrade || (option.kind === 'bond') === originalTradeIsBond,
  )
  const mainOptions = options.filter((option) => isMainTradingMode(option.classCode))
  const otherOptions = options.filter((option) => !isMainTradingMode(option.classCode))
  const ownedAssets = assets.filter((asset) =>
    positions?.some((position) => position.assetId === asset.id),
  )
  const sellableAssets = editingTrade
    ? assets.filter((asset) => (asset.kind === 'bond') === originalTradeIsBond)
    : ownedAssets
  const bondAssets = assets.filter((asset) => asset.kind === 'bond')
  const dividendAssets = assets.filter((asset) => asset.kind === 'stock' && dividendAssetIds.includes(asset.id))
  const isTrade = kind === 'buy' || kind === 'sell'
  const isCorporateAction = kind === 'split' || kind === 'consolidation'
  const dividendGross = kind === 'dividend' ? toKopecks(normalizedDecimal(amount)) : null
  const dividendTax = kind === 'dividend' ? toKopecks(normalizedDecimal(taxWithheld)) : null
  const dividendNet = dividendGross !== null && dividendTax !== null
    ? dividendGross - dividendTax : null
  const selectedAsset = kind === 'buy'
    ? selectedBondAsset
    : assets.find((asset) => asset.id === Number(sellAssetId)) ?? null
  const isBondTrade = isTrade && (
    kind === 'buy' ? selectedInstrument?.kind === 'bond' : selectedAsset?.kind === 'bond'
  )
  const selectedLotSize = kind === 'buy'
    ? selectedInstrument?.lot
    : kind === 'sell' ? selectedAsset?.lot : undefined
  const instrumentQuantity = Number(quantity)
  const lotQuantity = selectedLotSize && Number.isSafeInteger(instrumentQuantity)
    && instrumentQuantity > 0 && instrumentQuantity % selectedLotSize === 0
    ? instrumentQuantity / selectedLotSize : null
  const breakdown = isBondTrade && selectedAsset?.bond && (kind === 'buy' || kind === 'sell')
    ? bondBreakdown(
        selectedAsset.bond.nominal, instrumentQuantity, cleanPricePercent,
        totalAmount, commission, kind,
      )
    : null

  function changeKind(nextKind: OperationKind) {
    setKind(nextKind)
    setError(null)
    if (nextKind === 'split' || nextKind === 'consolidation') {
      setBeforeQuantity(nextKind === 'split' ? '1' : '2')
      setAfterQuantity(nextKind === 'split' ? '2' : '1')
    }
    if (!editingTrade) {
      setQuery('')
      setSelectedInstrument(null)
      setSellAssetId('')
    }
    if (!editingPayment && !editingDividend) setPaymentAssetId('')
    setSelectedBondAsset(null)
    setBondError(null)
  }

  function renderKindButton(item: { id: OperationKind; label: string }) {
    return (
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
    )
  }

  const editingKinds = editingPayment
    ? kinds.filter((item) => item.id === 'coupon' || item.id === 'redemption')
    : editingDividend ? kinds.filter((item) => item.id === 'dividend')
      : editingTrade ? kinds.filter((item) => item.id === 'buy' || item.id === 'sell')
        : editingCashOperation ? kinds.filter((item) => item.id === 'deposit' || item.id === 'withdrawal')
          : null

  function selectInstrument(instrument: InstrumentOption) {
    setSelectedInstrument(instrument)
    if (editingTrade) setSellAssetId(instrument.assetId ? String(instrument.assetId) : '')
    setQuery(`${instrument.ticker} — ${instrument.name}`)
    setRemoteMatches([])
    setError(null)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)

    if (kind !== 'coupon' && kind !== 'redemption' && kind !== 'dividend' && !isCorporateAction && !isValidAmount(commission, 2, true)) {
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
    if (isTrade && !isBondTrade && !isValidAmount(pricePerInstrument, 20)) {
      setError('Укажите корректную цену за одну бумагу.')
      return
    }
    if (isBondTrade && (!isValidAmount(cleanPricePercent, 6) || !isValidAmount(totalAmount, 2))) {
      setError('Укажите цену облигации в процентах и итоговую сумму в рублях.')
      return
    }
    if (isBondTrade && (!selectedAsset?.bond || bondLoading || bondError)) {
      setError(bondError ?? 'Дождитесь загрузки параметров облигации.')
      return
    }
    if (isBondTrade && breakdown && breakdown.accrued < 0n) {
      setError('Итоговая сумма меньше чистой цены с учётом комиссии.')
      return
    }
    if (!isTrade && !isCorporateAction && !isValidAmount(amount, 2)) {
      setError('Укажите корректную сумму в рублях.')
      return
    }
    if (kind === 'dividend' && (!isValidAmount(taxWithheld, 2, true) || dividendNet === null || dividendNet <= 0n)) {
      setError('Укажите корректный налог: он должен быть меньше начисленных дивидендов.')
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
    if (editingTrade && isTrade && isBondTrade !== originalTradeIsBond) {
      setError('При редактировании нельзя заменить облигацию на акцию или фонд и наоборот.')
      return
    }
    if ((kind === 'coupon' || kind === 'redemption') && !paymentAssetId) {
      setError('Выберите облигацию.')
      return
    }
    if (kind === 'dividend' && !dividendAssets.some((asset) => asset.id === Number(paymentAssetId))) {
      setError('Выберите акцию, которая была в портфеле.')
      return
    }
    if (isCorporateAction) {
      const before = Number(beforeQuantity)
      const after = Number(afterQuantity)
      if (!dividendAssets.some((asset) => asset.id === Number(corporateAssetId))) {
        setError('Выберите акцию, которая была в портфеле.')
        return
      }
      if (!Number.isSafeInteger(before) || !Number.isSafeInteger(after) || before <= 0 || after <= 0) {
        setError('Укажите целые положительные числа в коэффициенте.')
        return
      }
      if ((kind === 'split' && after <= before) || (kind === 'consolidation' && after >= before)) {
        setError('Коэффициент не соответствует виду операции.')
        return
      }
    }
    if (kind === 'redemption') {
      const paymentAsset = bondAssets.find((asset) => asset.id === Number(paymentAssetId))
      if (!paymentAsset || !Number.isSafeInteger(instrumentQuantity) || instrumentQuantity <= 0
        || instrumentQuantity % paymentAsset.lot !== 0) {
        setError('Укажите количество облигаций, кратное размеру лота.')
        return
      }
    }
    if (!parseDateInput(operationDate)) {
      setError('Укажите существующую дату в формате ДД.ММ.ГГГГ.')
      return
    }
    const occurredAt = parseOperationDateTime(operationDate, operationTime)
    if (!occurredAt) {
      setError('Укажите время в 24-часовом формате ЧЧ:ММ.')
      return
    }

    setSaving(true)
    try {
      const common = {
        commission: normalizedDecimal(commission),
        occurred_at: occurredAt.toISOString(),
        comment: comment.trim() || null,
      }

      if (isCorporateAction) {
        await createCorporateAction(portfolioId, {
          asset_id: Number(corporateAssetId),
          kind,
          before_quantity: Number(beforeQuantity),
          after_quantity: Number(afterQuantity),
          occurred_at: common.occurred_at,
          comment: common.comment,
        })
      } else if (kind === 'buy' || kind === 'sell') {
        const assetId = kind === 'buy'
          ? selectedInstrument!.assetId ?? selectedBondAsset?.id ?? (await getOrCreateAsset(selectedInstrument!.uid)).id
          : Number(sellAssetId)
        if (isBondTrade) {
          const tradeInput = {
            ...common,
            asset_id: assetId,
            kind,
            instrument_quantity: instrumentQuantity,
            clean_price_percent: normalizedDecimal(cleanPricePercent),
            total_amount: normalizedDecimal(totalAmount),
          }
          if (editingTrade) await updateBondTrade(portfolioId, editingTrade.id, tradeInput)
          else await createBondTrade(portfolioId, tradeInput)
        } else {
          const tradeInput = {
            ...common,
            asset_id: assetId,
            kind,
            instrument_quantity: instrumentQuantity,
            price_per_instrument: normalizedDecimal(pricePerInstrument),
          }
          if (editingTrade) await updateTrade(portfolioId, editingTrade.id, tradeInput)
          else await createTrade(portfolioId, tradeInput)
        }
      } else if (kind === 'coupon' || kind === 'redemption') {
        const paymentInput = {
          asset_id: Number(paymentAssetId),
          kind,
          amount: normalizedDecimal(amount),
          quantity: kind === 'redemption' ? instrumentQuantity : null,
          occurred_at: common.occurred_at,
          comment: common.comment,
        }
        if (editingPayment) {
          await updateBondPayment(portfolioId, editingPayment.id, paymentInput)
        } else {
          await createBondPayment(portfolioId, paymentInput)
        }
      } else if (kind === 'dividend') {
        const dividendInput = {
          asset_id: Number(paymentAssetId),
          amount: toMoneyInput(dividendNet),
          tax_withheld: normalizedDecimal(taxWithheld),
          occurred_at: common.occurred_at,
          comment: common.comment,
        }
        if (editingDividend) await updateDividend(portfolioId, editingDividend.id, dividendInput)
        else await createDividend(portfolioId, dividendInput)
      } else {
        const cashInput = {
          ...common,
          kind,
          amount: normalizedDecimal(amount),
        }
        if (editingCashOperation) await updateCashOperation(portfolioId, editingCashOperation.id, cashInput)
        else await createCashOperation(portfolioId, cashInput)
      }
      onComplete(kind, occurredAt)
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
        if (saving || calendarOpen) event.preventDefault()
        if (calendarOpen) setCalendarOpen(false)
        else if (!saving) onClose()
      }}
    >
      <div className="operation-dialog-header">
        <h2 id="operation-dialog-title">
          {editingPayment ? 'Изменить выплату' : editingDividend ? 'Изменить дивиденд' : editingTrade ? 'Изменить сделку' : editingCashOperation ? 'Изменить денежную операцию' : 'Добавить операцию'}
        </h2>
        <button className="operation-close" type="button" onClick={onClose} disabled={saving} aria-label="Закрыть">×</button>
      </div>
      <form className="operation-form" onSubmit={(event) => void handleSubmit(event)}>
        <div className={`operation-kind-picker${editingKinds ? ' operation-kind-picker-payment' : ''}`} aria-label="Вид операции">
          {editingKinds ? editingKinds.map(renderKindButton) : kindGroups.map((group, index) => (
            <div className="operation-kind-column" key={index}>
              {group.map(renderKindButton)}
            </div>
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
                          {option.kind === 'bond' ? 'Облигация · ' : ''}{tradingModeLabel(option.classCode)}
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
                {selectedInstrument.kind === 'bond' ? 'Облигация · ' : ''}{tradingModeLabel(selectedInstrument.classCode)}
                {selectedInstrument.isin && ` · ISIN ${selectedInstrument.isin}`}
                {' · '}
                Лот: {selectedInstrument.lot} шт.
              </small>
            )}
            {bondLoading && <small>Загружаем номинал облигации…</small>}
            {bondError && <small className="form-error" role="alert">{bondError}</small>}
          </div>
        )}

        {kind === 'sell' && (
          <div className="operation-field">
            <label htmlFor="operation-sell-asset">Бумага</label>
            <select id="operation-sell-asset" value={sellAssetId} onChange={(event) => {
              const assetId = event.target.value
              setSellAssetId(assetId)
              if (editingTrade) {
                const instrument = instrumentFromAsset(assets.find((asset) => asset.id === Number(assetId)))
                setSelectedInstrument(instrument)
                setQuery(instrument ? `${instrument.ticker} — ${instrument.name}` : '')
              }
            }} required disabled={saving}>
              <option value="">Выберите бумагу из портфеля</option>
              {sellableAssets.map((asset) => (
                <option key={asset.id} value={asset.id}>
                  {asset.ticker} — {asset.name} · {tradingModeLabel(asset.class_code)}
                  {asset.isin && ` · ISIN ${asset.isin}`}
                </option>
              ))}
            </select>
            {sellableAssets.length === 0 && (
              <small>{editingTrade ? 'Нет подходящих бумаг для этой сделки.'
                : positions === null ? 'Загружаем позиции портфеля…' : 'В портфеле нет бумаг для продажи.'}</small>
            )}
          </div>
        )}

        {(kind === 'coupon' || kind === 'redemption') && (
          <div className="operation-field">
            <label htmlFor="operation-payment-asset">Облигация</label>
            <select id="operation-payment-asset" value={paymentAssetId} onChange={(event) => setPaymentAssetId(event.target.value)} required disabled={saving}>
              <option value="">Выберите облигацию</option>
              {bondAssets.map((asset) => (
                <option key={asset.id} value={asset.id}>{asset.ticker} — {asset.name}</option>
              ))}
            </select>
            {bondAssets.length === 0 && <small>Сначала добавьте сделку с облигацией.</small>}
          </div>
        )}

        {kind === 'dividend' && (
          <div className="operation-field">
            <label htmlFor="operation-payment-asset">Акция</label>
            <select id="operation-payment-asset" value={paymentAssetId} onChange={(event) => setPaymentAssetId(event.target.value)} required disabled={saving}>
              <option value="">Выберите акцию</option>
              {dividendAssets.map((asset) => (
                <option key={asset.id} value={asset.id}>{asset.ticker} — {asset.name}</option>
              ))}
            </select>
            {dividendAssets.length === 0 && <small>Сначала добавьте покупку акции в портфель.</small>}
          </div>
        )}

        {isCorporateAction && (
          <>
            <div className="operation-field">
              <label htmlFor="operation-corporate-asset">Акция</label>
              <select id="operation-corporate-asset" value={corporateAssetId} onChange={(event) => setCorporateAssetId(event.target.value)} required disabled={saving}>
                <option value="">Выберите акцию</option>
                {dividendAssets.map((asset) => (
                  <option key={asset.id} value={asset.id}>{asset.ticker} — {asset.name}</option>
                ))}
              </select>
              {dividendAssets.length === 0 && <small>Сначала добавьте покупку акции в портфель.</small>}
            </div>
            <div className="operation-fields-row">
              <div className="operation-field">
                <label htmlFor="operation-before-quantity">Было бумаг</label>
                <input id="operation-before-quantity" type="number" min="1" step="1" value={beforeQuantity} onChange={(event) => setBeforeQuantity(event.target.value)} required disabled={saving} />
              </div>
              <div className="operation-field">
                <label htmlFor="operation-after-quantity">Стало бумаг</label>
                <input id="operation-after-quantity" type="number" min="1" step="1" value={afterQuantity} onChange={(event) => setAfterQuantity(event.target.value)} required disabled={saving} />
              </div>
            </div>
            <small className="corporate-action-hint">Коэффициент для каждой бумаги: например, 1 → 10 при сплите. Сумма покупки не изменится.</small>
          </>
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
              <label htmlFor="operation-price">{isBondTrade ? 'Цена от номинала, %' : 'Цена за одну бумагу, ₽'}</label>
              <input
                id="operation-price"
                inputMode="decimal"
                placeholder={isBondTrade ? '92,55' : '0,00'}
                value={isBondTrade ? cleanPricePercent : pricePerInstrument}
                onChange={(event) => isBondTrade
                  ? setCleanPricePercent(event.target.value)
                  : setPricePerInstrument(event.target.value)}
                required
                disabled={saving}
              />
            </div>
          </div>
        ) : !isCorporateAction && (
          <div className="operation-field">
            <label htmlFor="operation-amount">{kind === 'dividend' ? 'Начислено дивидендов, ₽' : kind === 'coupon' || kind === 'redemption' ? 'Зачислено на счёт, ₽' : 'Сумма, ₽'}</label>
            <input id="operation-amount" inputMode="decimal" placeholder="0,00" value={amount} onChange={(event) => setAmount(event.target.value)} required disabled={saving} />
          </div>
        )}

        {kind === 'dividend' && (
          <div className="operation-field">
            <label htmlFor="operation-dividend-tax">Удержанный налог, ₽</label>
            <input id="operation-dividend-tax" inputMode="decimal" value={taxWithheld} onChange={(event) => setTaxWithheld(event.target.value)} required disabled={saving} />
            {dividendNet !== null && dividendNet > 0n && <small>Зачислено на счёт: {formatMoney(dividendNet)}</small>}
          </div>
        )}

        {kind === 'redemption' && (
          <div className="operation-field">
            <label htmlFor="operation-quantity">Количество погашенных облигаций</label>
            <input id="operation-quantity" type="number" min="1" step="1" value={quantity} onChange={(event) => setQuantity(event.target.value)} required disabled={saving} />
          </div>
        )}

        {isBondTrade && (
          <div className="operation-field">
            <label htmlFor="operation-total-amount">{kind === 'buy' ? 'Списано со счёта, включая комиссию, ₽' : 'Зачислено на счёт, после комиссии, ₽'}</label>
            <input id="operation-total-amount" inputMode="decimal" placeholder="0,00" value={totalAmount} onChange={(event) => setTotalAmount(event.target.value)} required disabled={saving} />
            {selectedAsset?.bond && <small>Номинал: {formatMoney(toKopecks(selectedAsset.bond.nominal))}</small>}
            {breakdown && <small>
              Чистая цена: {formatMoney(breakdown.clean)} · Расчётный НКД: {formatMoney(breakdown.accrued)}
            </small>}
          </div>
        )}

        {kind !== 'coupon' && kind !== 'redemption' && kind !== 'dividend' && !isCorporateAction && (
          <div className="operation-fields-row">
            <div className="operation-field">
              <label htmlFor="operation-commission">Комиссия, ₽</label>
              <input id="operation-commission" inputMode="decimal" value={commission} onChange={(event) => setCommission(event.target.value)} required disabled={saving} />
            </div>
          </div>
        )}

        <div className="operation-date-time" ref={datePickerRef}>
          <div className="operation-fields-row">
            <div className="operation-field">
              <label htmlFor="operation-date">Дата</label>
              <div className="operation-date-input">
                <input
                  id="operation-date"
                  ref={dateInputRef}
                  type="text"
                  inputMode="numeric"
                  placeholder="ДД.ММ.ГГГГ"
                  value={operationDate}
                  maxLength={10}
                  onChange={(event) => {
                    const value = formatDateTyping(event.target.value)
                    setOperationDate(value)
                    const parsed = parseDateInput(value)
                    if (parsed) setCalendarMonth(parsed)
                  }}
                  required
                  disabled={saving}
                />
                <button
                  className="operation-calendar-toggle"
                  type="button"
                  aria-label="Выбрать дату в календаре"
                  aria-expanded={calendarOpen}
                  aria-controls="operation-calendar"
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
              <label htmlFor="operation-time">Время</label>
              <input
                id="operation-time"
                type="text"
                inputMode="numeric"
                placeholder="ЧЧ:ММ"
                value={operationTime}
                onChange={(event) => setOperationTime(formatTimeTyping(event.target.value))}
                maxLength={5}
                required
                disabled={saving}
              />
            </div>
          </div>
          {calendarOpen && (
            <div className="operation-calendar" id="operation-calendar">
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
                onSelect={(date) => {
                  if (!date) return
                  setOperationDate(formatDateInput(date))
                  setCalendarMonth(date)
                  setCalendarOpen(false)
                  dateInputRef.current?.focus()
                }}
              />
            </div>
          )}
        </div>

        <div className="operation-field">
          <label htmlFor="operation-comment">Комментарий <span>(необязательно)</span></label>
          <textarea id="operation-comment" rows={2} value={comment} onChange={(event) => setComment(event.target.value)} disabled={saving} />
        </div>

        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="operation-form-actions">
          <button className="secondary-button" type="button" onClick={onClose} disabled={saving}>Отмена</button>
          <button className="primary-button" type="submit" disabled={saving || bondLoading || (kind === 'sell' && sellableAssets.length === 0) || (isCorporateAction && dividendAssets.length === 0)}>
            {saving ? 'Сохраняем…' : 'Сохранить'}
          </button>
        </div>
      </form>
    </dialog>
  )
}
