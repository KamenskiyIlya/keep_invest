import { useEffect, useState } from 'react'
import { loadTrades, type Asset, type Trade } from './api/operations'
import { formatLotQuantity, formatMoney, formatPrice, toKopecks } from './money'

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
}: Props) {
  const [state, setState] = useState<TradeState>({ status: 'loading' })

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
          <button
            className="trade-row trade-row-button"
            key={trade.id}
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
              <span>Количество</span>
              <strong>{formatLotQuantity(trade.lot_quantity)}</strong>
            </span>
            <span className="trade-metric">
              <span>Цена за лот</span>
              <strong>{formatPrice(trade.price_per_lot)}</strong>
            </span>
            <span className="trade-metric">
              <span>Комиссия</span>
              <strong>{formatMoney(toKopecks(trade.commission))}</strong>
            </span>
            {trade.comment && <span className="trade-comment">{trade.comment}</span>}
          </button>
        )
      })}
      {assetsError && <p className="portfolio-detail-note">Не удалось загрузить названия бумаг.</p>}
    </div>
  )
}
