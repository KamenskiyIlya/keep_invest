import { useEffect, useState } from 'react'
import { deleteTrade, loadTrades, type Asset, type Trade } from './api/operations'
import { formatInstrumentQuantity, formatMoney, formatPrice, toKopecks } from './money'

type TradeState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; trades: Trade[] }

const dateFormatter = new Intl.DateTimeFormat('ru-RU', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

type Props = {
  portfolioId: number
  assets: Asset[]
  assetsLoading: boolean
  assetsError: boolean
  refreshVersion: number
  selectedAssetId: number | null
  onSelectAsset: (assetId: number) => void
  onClearAsset: () => void
  onDeleted: () => void
}

export default function TradesList({
  portfolioId,
  assets,
  assetsLoading,
  assetsError,
  refreshVersion,
  selectedAssetId,
  onSelectAsset,
  onClearAsset,
  onDeleted,
}: Props) {
  const [state, setState] = useState<TradeState>({ status: 'loading' })
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  async function handleDelete(trade: Trade, ticker: string) {
    const kind = trade.kind === 'buy' ? 'покупку' : 'продажу'
    if (!window.confirm(`Удалить ${kind} ${ticker} от ${dateFormatter.format(new Date(trade.occurred_at))}?\nЭто действие нельзя отменить.`)) return

    setDeleteError(null)
    setDeletingId(trade.id)
    try {
      await deleteTrade(portfolioId, trade.id)
      onDeleted()
    } catch (error) {
      setDeleteError(error instanceof Error ? error.message : 'Не удалось удалить сделку.')
    } finally {
      setDeletingId(null)
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    setState({ status: 'loading' })
    void loadTrades(portfolioId, controller.signal)
      .then((trades) => {
        if (controller.signal.aborted) return
        trades.sort((a, b) =>
          Date.parse(b.occurred_at) - Date.parse(a.occurred_at) || b.order_key - a.order_key,
        )
        setState({ status: 'ready', trades })
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ status: 'error' })
      })
    return () => controller.abort()
  }, [portfolioId, refreshVersion])

  if (state.status === 'loading' || assetsLoading) {
    return <div className="empty-state" role="status"><p>Загружаем сделки…</p></div>
  }
  if (state.status === 'error') {
    return <div className="empty-state" role="alert"><p>Не удалось загрузить сделки.</p></div>
  }
  const assetsById = new Map(assets.map((asset) => [asset.id, asset]))
  const visibleTrades = selectedAssetId === null
    ? state.trades
    : state.trades.filter((trade) => trade.asset_id === selectedAssetId)
  const selectedAsset = selectedAssetId === null ? null : assetsById.get(selectedAssetId)

  return (
    <div className="trade-list">
      {selectedAssetId !== null && (
        <div className="trade-filter">
          <span>Сделки · {selectedAsset?.ticker ?? `Бумага #${selectedAssetId}`}</span>
          <button type="button" onClick={onClearAsset}>Показать все</button>
        </div>
      )}
      {deleteError && <p className="operation-delete-error" role="alert">{deleteError}</p>}
      {visibleTrades.length === 0 && (
        <div className="empty-state">
          <p>{selectedAssetId === null
            ? 'В этом портфеле пока нет сделок.'
            : 'Сделок с этой бумагой пока нет.'}</p>
        </div>
      )}
      {visibleTrades.map((trade) => {
        const asset = assetsById.get(trade.asset_id)
        return (
          <article className="operation-row" key={trade.id}>
            <button
              className="trade-row trade-row-button"
              type="button"
              onClick={() => onSelectAsset(trade.asset_id)}
            >
              <span className="visually-hidden">Показать все сделки с бумагой.</span>
              <span className="trade-date">
                <span>{dateFormatter.format(new Date(trade.occurred_at))}</span>
                <strong className={`trade-kind trade-kind-${trade.kind}`}>
                  {trade.kind === 'buy' ? 'Покупка' : 'Продажа'}
                </strong>
              </span>
              <span className="trade-asset">
                <strong>{asset?.ticker ?? `Бумага #${trade.asset_id}`}</strong>
                <span>{asset?.name ?? 'Название недоступно'}</span>
              </span>
              <span className="trade-metric">
                <span>Количество бумаг</span>
                <strong>{formatInstrumentQuantity(trade.instrument_quantity)}</strong>
              </span>
              <span className="trade-metric">
                <span>Цена за бумагу</span>
                <strong>{formatPrice(trade.price_per_instrument)}</strong>
              </span>
              <span className="trade-metric">
                <span>Сумма сделки</span>
                <strong>{formatMoney(toKopecks(trade.amount_without_commission))}</strong>
              </span>
              <span className="trade-metric">
                <span>Комиссия</span>
                <strong>{formatMoney(toKopecks(trade.commission))}</strong>
              </span>
              {trade.comment && <span className="trade-comment">{trade.comment}</span>}
            </button>
            <button
              className="delete-operation-button"
              type="button"
              onClick={() => void handleDelete(trade, asset?.ticker ?? `Бумага #${trade.asset_id}`)}
              disabled={deletingId !== null}
              aria-label={`Удалить сделку ${asset?.ticker ?? `Бумага #${trade.asset_id}`}`}
            >
              {deletingId === trade.id ? 'Удаляем…' : 'Удалить'}
            </button>
          </article>
        )
      })}
      {assetsError && <p className="portfolio-detail-note">Не удалось загрузить названия бумаг.</p>}
    </div>
  )
}
