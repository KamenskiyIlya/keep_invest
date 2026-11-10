import { useEffect, useState } from 'react'
import { deleteTrade, loadTrades, type Asset, type Trade } from './api/operations'
import { formatOperationDateTime } from './dateTime'
import { formatInstrumentQuantity, formatMoney, formatPrice, formatQuotePercent, toKopecks } from './money'
import OperationDialog from './OperationDialog'

type TradeState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; trades: Trade[] }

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
  const [editingTrade, setEditingTrade] = useState<Trade | null>(null)

  async function handleDelete(trade: Trade, ticker: string) {
    const kind = trade.kind === 'buy' ? 'покупку' : 'продажу'
    if (!window.confirm(`Удалить ${kind} ${ticker} от ${formatOperationDateTime(new Date(trade.occurred_at))}?\nЭто действие нельзя отменить.`)) return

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
        const isBond = asset?.kind === 'bond' && trade.bond_details !== null
        const gross = toKopecks(trade.amount_without_commission)
        const commission = toKopecks(trade.commission)
        const total = gross === null || commission === null ? null
          : trade.kind === 'buy' ? gross + commission : gross - commission
        return (
          <article className="operation-row" key={trade.id}>
            <button
              className="trade-row trade-row-button"
              type="button"
              onClick={() => onSelectAsset(trade.asset_id)}
            >
              <span className="visually-hidden">Показать все сделки с бумагой.</span>
              <span className="trade-date">
                <span>{formatOperationDateTime(new Date(trade.occurred_at))}</span>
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
                <span>{isBond ? 'Цена от номинала' : 'Цена за бумагу'}</span>
                <strong>{isBond
                  ? formatQuotePercent(trade.bond_details?.clean_price_percent ?? null)
                  : formatPrice(trade.price_per_instrument)}</strong>
                {isBond && <small>НКД: {formatMoney(toKopecks(trade.bond_details?.accrued_interest ?? null))}</small>}
              </span>
              <span className="trade-metric">
                <span>{isBond ? (trade.kind === 'buy' ? 'Списано' : 'Зачислено') : 'Сумма сделки'}</span>
                <strong>{formatMoney(isBond ? total : gross)}</strong>
              </span>
              <span className="trade-metric">
                <span>Комиссия</span>
                <strong>{formatMoney(toKopecks(trade.commission))}</strong>
              </span>
              {trade.comment && <span className="trade-comment">{trade.comment}</span>}
            </button>
            <div className="operation-row-actions">
              <button
                className="edit-operation-button"
                type="button"
                onClick={() => setEditingTrade(trade)}
                disabled={deletingId !== null}
                aria-label={`Изменить сделку ${asset?.ticker ?? `Бумага #${trade.asset_id}`}`}
              >
                Изменить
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
            </div>
          </article>
        )
      })}
      {editingTrade && (
        <OperationDialog
          key={editingTrade.id}
          portfolioId={portfolioId}
          assets={assets}
          positions={null}
          editingTrade={editingTrade}
          onClose={() => setEditingTrade(null)}
          onComplete={() => {
            setEditingTrade(null)
            onDeleted()
          }}
        />
      )}
      {assetsError && <p className="portfolio-detail-note">Не удалось загрузить названия бумаг.</p>}
    </div>
  )
}
