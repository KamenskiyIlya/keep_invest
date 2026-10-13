import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import CashOperationsList from './CashOperationsList'
import OperationDialog from './OperationDialog'
import TradesList from './TradesList'
import { loadAssets, type Asset } from './api/operations'
import {
  loadPortfolioOverview,
  loadPortfolios,
  type Portfolio,
  type PortfolioOverview,
} from './api/portfolios'
import {
  formatMoney,
  formatLotQuantity,
  formatProfit,
  formatProfitPercent,
  formatPrice,
  formatSignedPercent,
  integerFormatter,
  toKopecks,
} from './money'

const tabs = [
  { id: 'summary', label: 'Сводка' },
  { id: 'assets', label: 'Активы' },
  { id: 'trades', label: 'Сделки' },
  { id: 'cash', label: 'Движение денег' },
] as const

type Tab = (typeof tabs)[number]['id']
type PortfolioListState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; portfolios: Portfolio[] }
type OverviewState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; overview: PortfolioOverview }
type AssetListState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; assets: Asset[] }

type Props = {
  selectedId: number | null
  onSelect: (id: number | null, replace?: boolean) => void
}

export default function PortfoliosPage({ selectedId, onSelect }: Props) {
  const [listState, setListState] = useState<PortfolioListState>({ status: 'loading' })
  const [overviewState, setOverviewState] = useState<OverviewState>({ status: 'loading' })
  const [assetListState, setAssetListState] = useState<AssetListState>({ status: 'loading' })
  const [tab, setTab] = useState<Tab>('summary')
  const [selectedAsset, setSelectedAsset] = useState<{ portfolioId: number; assetId: number } | null>(null)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [refreshVersion, setRefreshVersion] = useState(0)
  const [visibleCount, setVisibleCount] = useState(3)
  const switcherRef = useRef<HTMLDivElement>(null)
  const moreRef = useRef<HTMLDetailsElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    void loadPortfolios(controller.signal)
      .then((portfolios) => setListState({ status: 'ready', portfolios }))
      .catch(() => {
        if (!controller.signal.aborted) setListState({ status: 'error' })
      })
    return () => controller.abort()
  }, [])

  const portfolios = listState.status === 'ready' ? listState.portfolios : []
  const selectedPortfolio = portfolios.find((portfolio) => portfolio.id === selectedId)

  useEffect(() => {
    setSelectedAsset(null)
  }, [selectedId])

  useEffect(() => {
    if (listState.status !== 'ready') return
    if (selectedPortfolio) return
    onSelect(listState.portfolios[0]?.id ?? null, true)
  }, [listState, onSelect, selectedPortfolio])

  useLayoutEffect(() => {
    const switcher = switcherRef.current
    if (!switcher) return
    const observer = new ResizeObserver(([entry]) => {
      const width = entry.contentRect.width
      const portfolioCount = listState.status === 'ready' ? listState.portfolios.length : 0
      const withoutMenu = Math.max(1, Math.floor((width + 6) / 266))
      const withMenu = Math.max(1, Math.floor((width - 90 + 6) / 266))
      const count = portfolioCount <= withoutMenu ? portfolioCount : withMenu
      setVisibleCount(count)
    })
    observer.observe(switcher)
    return () => observer.disconnect()
  }, [listState])

  useEffect(() => {
    if (!selectedPortfolio) return
    const controller = new AbortController()
    setOverviewState({ status: 'loading' })
    void loadPortfolioOverview(selectedPortfolio, controller.signal)
      .then((overview) => {
        if (!controller.signal.aborted) setOverviewState({ status: 'ready', overview })
      })
      .catch(() => {
        if (!controller.signal.aborted) setOverviewState({ status: 'error' })
      })
    return () => controller.abort()
  }, [selectedPortfolio, refreshVersion])

  useEffect(() => {
    const controller = new AbortController()
    void loadAssets(controller.signal)
      .then((assets) => setAssetListState({ status: 'ready', assets }))
      .catch(() => {
        if (!controller.signal.aborted) setAssetListState({ status: 'error' })
      })
    return () => controller.abort()
  }, [refreshVersion])

  const visiblePortfolios = portfolios.slice(0, visibleCount)
  if (selectedPortfolio && !visiblePortfolios.some((item) => item.id === selectedPortfolio.id)) {
    visiblePortfolios[visiblePortfolios.length - 1] = selectedPortfolio
  }
  const hiddenPortfolios = portfolios.filter(
    (portfolio) => !visiblePortfolios.some((visible) => visible.id === portfolio.id),
  )

  const overview =
    overviewState.status === 'ready' && overviewState.overview.portfolio.id === selectedId
      ? overviewState.overview
      : null
  const value = toKopecks(overview?.totalValue ?? null)
  const invested = toKopecks(overview?.investedAmount ?? null)
  const profit = value === null || invested === null ? null : value - invested
  const profitClass =
    profit === null ? '' : profit > 0n ? 'profit-positive' : profit < 0n ? 'profit-negative' : ''
  const assets = assetListState.status === 'ready' ? assetListState.assets : []
  const assetsById = new Map(assets.map((asset) => [asset.id, asset]))
  const selectedAssetId = selectedAsset?.portfolioId === selectedId ? selectedAsset.assetId : null

  function showAssetTrades(assetId: number) {
    if (selectedId === null) return
    setSelectedAsset({ portfolioId: selectedId, assetId })
    setTab('trades')
  }

  return (
    <>
      {listState.status === 'loading' && (
        <div className="empty-state" role="status"><p>Загружаем портфели…</p></div>
      )}
      {listState.status === 'error' && (
        <div className="empty-state" role="alert"><p>Не удалось загрузить портфели.</p></div>
      )}
      {listState.status === 'ready' && portfolios.length === 0 && (
        <div className="empty-state"><p>Портфелей пока нет. Создайте первый на главной странице.</p></div>
      )}
      {selectedPortfolio && (
        <>
          <div className="portfolio-switcher" ref={switcherRef}>
            <div className="portfolio-switcher-list" aria-label="Выбор портфеля">
              {visiblePortfolios.map((portfolio) => (
                <button
                  key={portfolio.id}
                  className={`portfolio-switcher-item ${portfolio.id === selectedId ? 'portfolio-switcher-item-active' : ''}`}
                  type="button"
                  title={portfolio.name}
                  aria-pressed={portfolio.id === selectedId}
                  onClick={() => onSelect(portfolio.id)}
                >
                  <span className="portfolio-monogram portfolio-switcher-monogram" aria-hidden="true">
                    {portfolio.name.trim().charAt(0).toUpperCase()}
                  </span>
                  <span className="portfolio-switcher-name">{portfolio.name}</span>
                </button>
              ))}
            </div>
            {hiddenPortfolios.length > 0 && (
              <details className="portfolio-more" ref={moreRef}>
                <summary>Ещё <span aria-hidden="true">⌄</span></summary>
                <div className="portfolio-more-menu">
                  {hiddenPortfolios.map((portfolio) => (
                    <button
                      key={portfolio.id}
                      type="button"
                      onClick={() => {
                        onSelect(portfolio.id)
                        moreRef.current?.removeAttribute('open')
                      }}
                    >
                      {portfolio.name}
                    </button>
                  ))}
                </div>
              </details>
            )}
            <label className="portfolio-mobile-picker">
              <span className="visually-hidden">Выберите портфель</span>
              <select
                value={selectedId ?? ''}
                onChange={(event) => onSelect(Number(event.target.value))}
              >
                {portfolios.map((portfolio) => (
                  <option key={portfolio.id} value={portfolio.id}>{portfolio.name}</option>
                ))}
              </select>
            </label>
          </div>

          <div className="portfolio-action-bar">
            <button className="add-operation-button" type="button" onClick={() => setDialogOpen(true)}>
              <span aria-hidden="true">+</span>
              Добавить операцию
            </button>
          </div>

          <section className="panel portfolio-detail">
            <div className="portfolio-tabs" aria-label="Разделы портфеля">
              {tabs.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`portfolio-tab ${tab === item.id ? 'portfolio-tab-active' : ''}`}
                  aria-pressed={tab === item.id}
                  onClick={() => setTab(item.id)}
                >
                  {item.label}
                </button>
              ))}
            </div>

            {tab === 'summary' ? (
              <>
                <div className="portfolio-summary">
                  <div className="metric-card">
                    <span>Стоимость</span>
                    <strong>{formatMoney(value)}</strong>
                  </div>
                  <div className="metric-card">
                    <span>Деньги</span>
                    <strong>{formatMoney(toKopecks(overview?.cash ?? null))}</strong>
                  </div>
                  <div className={`metric-card summary-card-profit ${profitClass}`}>
                    <span>Результат</span>
                    <strong>{formatProfit(profit)}</strong>
                    <small>{formatProfitPercent(profit, invested)}</small>
                  </div>
                  <div className="metric-card">
                    <span>Позиций</span>
                    <strong>
                      {overview?.positionCount === null || !overview
                        ? '—'
                        : integerFormatter.format(overview.positionCount)}
                    </strong>
                  </div>
                </div>
                {overview?.priceStatus === 'missing' && (
                  <p className="portfolio-detail-note">Не все котировки доступны, поэтому стоимость и результат пока не рассчитаны.</p>
                )}
                {overview?.priceStatus === 'unavailable' && (
                  <p className="portfolio-detail-note">Котировки недоступны. Денежный остаток и позиции показаны без оценки бумаг.</p>
                )}
                {overviewState.status === 'error' && (
                  <p className="portfolio-detail-note">Не удалось загрузить данные портфеля.</p>
                )}
              </>
            ) : tab === 'assets' ? (
              overviewState.status === 'loading' || !overview ? (
                <div className="empty-state" role="status"><p>Загружаем активы…</p></div>
              ) : overview.positions === null ? (
                <div className="empty-state"><p>Не удалось получить позиции портфеля.</p></div>
              ) : overview.positions.length === 0 ? (
                <div className="empty-state"><p>В этом портфеле пока нет бумаг.</p></div>
              ) : assetListState.status === 'loading' ? (
                <div className="empty-state" role="status"><p>Загружаем названия бумаг…</p></div>
              ) : (
                <div className="asset-list">
                  {overview.positions.map((position) => {
                    const asset = assetsById.get(position.assetId)
                    const positionResult = toKopecks(position.unrealizedResult)
                    const positionResultClass = positionResult === null || positionResult === 0n
                      ? '' : positionResult > 0n ? 'asset-result-positive' : 'asset-result-negative'
                    return (
                      <button
                        className="asset-list-row asset-list-button"
                        key={position.assetId}
                        type="button"
                        onClick={() => showAssetTrades(position.assetId)}
                      >
                        <span className="visually-hidden">Показать сделки с бумагой.</span>
                        <span className="asset-list-identity">
                          <span className="portfolio-monogram" aria-hidden="true">
                            {asset?.ticker.slice(0, 1).toUpperCase() ?? 'Б'}
                          </span>
                          <span className="asset-list-name">
                            <strong>{asset?.ticker ?? `Бумага #${position.assetId}`}</strong>
                            <span>{asset?.name ?? 'Название недоступно'}</span>
                          </span>
                        </span>
                        <span className="asset-list-metric">
                          <span>Цена за бумагу</span>
                          <strong>{formatPrice(position.currentPrice)}</strong>
                        </span>
                        <span className="asset-list-metric">
                          <span>Стоимость позиции</span>
                          <strong>{formatMoney(toKopecks(position.marketValue))}</strong>
                        </span>
                        <span className="asset-list-metric">
                          <span>Лотов в позиции</span>
                          <strong>{formatLotQuantity(position.lotQuantity)}</strong>
                          {asset && <small>По {asset.lot} шт. в лоте</small>}
                        </span>
                        <span className="asset-list-metric">
                          <span>Средняя цена входа</span>
                          <strong>{formatPrice(position.averageEntryPrice, 'kopecks')}</strong>
                        </span>
                        <span className={`asset-list-metric asset-list-result ${positionResultClass}`}>
                          <span>Результат позиции</span>
                          <strong>{formatProfit(positionResult)}</strong>
                          <small>{formatSignedPercent(position.unrealizedResultPercent)}</small>
                        </span>
                      </button>
                    )
                  })}
                  {assetListState.status === 'error' && (
                    <p className="portfolio-detail-note">Не удалось загрузить названия бумаг.</p>
                  )}
                </div>
              )
            ) : tab === 'trades' ? (
              <TradesList
                key={selectedPortfolio.id}
                portfolioId={selectedPortfolio.id}
                assets={assets}
                assetsLoading={assetListState.status === 'loading'}
                assetsError={assetListState.status === 'error'}
                refreshVersion={refreshVersion}
                selectedAssetId={selectedAssetId}
                onSelectAsset={showAssetTrades}
                onClearAsset={() => setSelectedAsset(null)}
                onDeleted={() => setRefreshVersion((version) => version + 1)}
              />
            ) : (
              <CashOperationsList
                key={selectedPortfolio.id}
                portfolioId={selectedPortfolio.id}
                refreshVersion={refreshVersion}
                onDeleted={() => setRefreshVersion((version) => version + 1)}
              />
            )}
          </section>
          {dialogOpen && (
            <OperationDialog
              key={selectedPortfolio.id}
              portfolioId={selectedPortfolio.id}
              assets={assets}
              positions={overview?.positions ?? null}
              onClose={() => setDialogOpen(false)}
              onComplete={(operationKind) => {
                setDialogOpen(false)
                setRefreshVersion((version) => version + 1)
                setTab(operationKind === 'buy' || operationKind === 'sell' ? 'assets' : 'cash')
              }}
            />
          )}
        </>
      )}
    </>
  )
}
