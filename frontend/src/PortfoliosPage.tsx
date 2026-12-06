import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import CashOperationsList from './CashOperationsList'
import CalendarTab from './CalendarTab'
import OperationDialog from './OperationDialog'
import TradesList from './TradesList'
import { loadAssets, type Asset } from './api/operations'
import {
  createPortfolio,
  deletePortfolio,
  loadPortfolioOverview,
  loadPortfolios,
  renamePortfolio,
  type Portfolio,
  type PortfolioOverview,
} from './api/portfolios'
import {
  formatMoney,
  formatInstrumentQuantity,
  formatLotQuantity,
  formatProfit,
  formatProfitPercent,
  formatPrice,
  formatQuotePercent,
  formatSignedPercent,
  integerFormatter,
  toKopecks,
} from './money'

const tabs = [
  { id: 'summary', label: 'Сводка' },
  { id: 'assets', label: 'Активы' },
  { id: 'trades', label: 'Сделки' },
  { id: 'cash', label: 'Движение денег' },
  { id: 'calendar', label: 'Календарь' },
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
  const [calendarFocusDate, setCalendarFocusDate] = useState<Date | null>(null)
  const [createOpen, setCreateOpen] = useState(false)
  const [newPortfolioName, setNewPortfolioName] = useState('')
  const [creating, setCreating] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)
  const [renameOpen, setRenameOpen] = useState(false)
  const [renameName, setRenameName] = useState('')
  const [renaming, setRenaming] = useState(false)
  const [renameError, setRenameError] = useState<string | null>(null)
  const [deletingPortfolio, setDeletingPortfolio] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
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
    setCalendarFocusDate(null)
    setRenameOpen(false)
    setRenameError(null)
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
      const availableWidth = width - 52 // место для кнопки «+» и промежутка
      const withoutMenu = Math.max(1, Math.floor((availableWidth + 6) / 266))
      const withMenu = Math.max(1, Math.floor((availableWidth - 90 + 6) / 266))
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

  async function handleCreatePortfolio(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const name = newPortfolioName.trim()
    if (!name) return

    setCreating(true)
    setCreateError(null)
    try {
      const portfolio = await createPortfolio(name)
      setListState({ status: 'ready', portfolios: [...portfolios, portfolio] })
      setNewPortfolioName('')
      setCreateOpen(false)
      onSelect(portfolio.id)
    } catch {
      setCreateError('Не удалось создать портфель. Попробуйте ещё раз.')
    } finally {
      setCreating(false)
    }
  }

  async function handleDeletePortfolio(portfolio: Portfolio) {
    if (!window.confirm(`Удалить портфель «${portfolio.name}» вместе со всеми его сделками и денежными операциями?\nЭто действие нельзя отменить.`)) return

    setDeletingPortfolio(true)
    setDeleteError(null)
    try {
      await deletePortfolio(portfolio.id)
      const remaining = portfolios.filter((item) => item.id !== portfolio.id)
      setDialogOpen(false)
      setListState({ status: 'ready', portfolios: remaining })
      onSelect(remaining[0]?.id ?? null, true)
    } catch (error) {
      setDeleteError(error instanceof Error ? error.message : 'Не удалось удалить портфель.')
    } finally {
      setDeletingPortfolio(false)
    }
  }

  async function handleRenamePortfolio(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selectedPortfolio) return
    const name = renameName.trim()
    if (!name) {
      setRenameError('Введите название портфеля.')
      return
    }
    if (name === selectedPortfolio.name) {
      setRenameOpen(false)
      return
    }

    setRenaming(true)
    setRenameError(null)
    try {
      const updated = await renamePortfolio(selectedPortfolio.id, name)
      setListState({
        status: 'ready',
        portfolios: portfolios.map((portfolio) => portfolio.id === updated.id ? updated : portfolio),
      })
      setRenameOpen(false)
    } catch (error) {
      setRenameError(error instanceof Error ? error.message : 'Не удалось переименовать портфель.')
    } finally {
      setRenaming(false)
    }
  }

  return (
    <>
      {listState.status === 'loading' && (
        <div className="empty-state" role="status"><p>Загружаем портфели…</p></div>
      )}
      {listState.status === 'error' && (
        <div className="empty-state" role="alert"><p>Не удалось загрузить портфели.</p></div>
      )}
      {listState.status === 'ready' && (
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
            {portfolios.length > 0 && (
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
            )}
            <button
              className="portfolio-switcher-add"
              type="button"
              title="Создать портфель"
              aria-label="Создать портфель"
              aria-expanded={createOpen}
              aria-controls="portfolio-switcher-create-form"
              onClick={() => {
                setCreateOpen((open) => !open)
                setCreateError(null)
                setRenameOpen(false)
              }}
              disabled={creating}
            >
              +
            </button>
          </div>
          {createOpen && (
            <form
              id="portfolio-switcher-create-form"
              className="portfolio-create-form"
              onSubmit={(event) => void handleCreatePortfolio(event)}
            >
              <label htmlFor="portfolio-switcher-create-name">Название портфеля</label>
              <div className="portfolio-create-fields">
                <input
                  id="portfolio-switcher-create-name"
                  autoFocus
                  value={newPortfolioName}
                  onChange={(event) => setNewPortfolioName(event.target.value)}
                  maxLength={100}
                  required
                  disabled={creating}
                />
                <button className="primary-button" type="submit" disabled={creating}>
                  {creating ? 'Сохраняем…' : 'Создать'}
                </button>
                <button className="secondary-button" type="button" disabled={creating} onClick={() => setCreateOpen(false)}>
                  Отмена
                </button>
              </div>
              {createError && <p className="form-error" role="alert">{createError}</p>}
            </form>
          )}
          {portfolios.length === 0 && (
            <div className="empty-state"><p>Портфелей пока нет. Нажмите +, чтобы создать первый.</p></div>
          )}
        </>
      )}
      {selectedPortfolio && (
        <>
          <div className="portfolio-action-bar">
            <div className="portfolio-manage-actions">
              <button
                className="rename-portfolio-button"
                type="button"
                title="Изменить название портфеля"
                aria-label="Изменить название портфеля"
                aria-expanded={renameOpen}
                aria-controls="portfolio-rename-form"
                onClick={() => {
                  setRenameOpen((open) => !open)
                  setRenameName(selectedPortfolio.name)
                  setRenameError(null)
                  setCreateOpen(false)
                }}
                disabled={renaming || deletingPortfolio}
              >
                Редактировать портфель
              </button>
              <button
                className="delete-portfolio-button"
                type="button"
                onClick={() => void handleDeletePortfolio(selectedPortfolio)}
                disabled={deletingPortfolio || renaming}
              >
                {deletingPortfolio ? 'Удаляем…' : 'Удалить портфель'}
              </button>
            </div>
            <button className="add-operation-button" type="button" onClick={() => setDialogOpen(true)}>
              <span aria-hidden="true">+</span>
              Добавить операцию
            </button>
          </div>
          {renameOpen && (
            <form id="portfolio-rename-form" className="portfolio-create-form" onSubmit={(event) => void handleRenamePortfolio(event)}>
              <label htmlFor="portfolio-rename-name">Новое название портфеля</label>
              <div className="portfolio-create-fields">
                <input
                  id="portfolio-rename-name"
                  autoFocus
                  value={renameName}
                  onChange={(event) => setRenameName(event.target.value)}
                  maxLength={100}
                  required
                  disabled={renaming}
                />
                <button className="primary-button" type="submit" disabled={renaming}>
                  {renaming ? 'Сохраняем…' : 'Сохранить'}
                </button>
                <button className="secondary-button" type="button" onClick={() => setRenameOpen(false)} disabled={renaming}>
                  Отмена
                </button>
              </div>
              {renameError && <p className="form-error" role="alert">{renameError}</p>}
            </form>
          )}
          {deleteError && <p className="operation-delete-error" role="alert">{deleteError}</p>}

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
                    {overview && overview.totalValue !== null && overview.priceStatus !== 'available' && (
                      <small>По некоторым бумагам не получены актуальные данные. Их стоимость учтена по цене покупки.</small>
                    )}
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
                {overview?.priceStatus === 'unavailable' && overview.totalValue === null && (
                  <p className="portfolio-detail-note">Не удалось получить оценку портфеля.</p>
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
              ) : overview.positions.length === 0 && overview.closedPositions?.length === 0 ? (
                <div className="empty-state"><p>В этом портфеле пока нет бумаг.</p></div>
              ) : assetListState.status === 'loading' ? (
                <div className="empty-state" role="status"><p>Загружаем названия бумаг…</p></div>
              ) : (
                <div className="asset-list">
                  {overview.positions.map((position) => {
                    const asset = assetsById.get(position.assetId)
                    const positionResult = toKopecks(position.totalResult)
                    const positionResultClass = positionResult === null || positionResult === 0n
                      ? '' : positionResult > 0n ? 'asset-result-positive' : 'asset-result-negative'
                    const unrealizedResult = toKopecks(position.unrealizedResult)
                    const unrealizedResultClass = unrealizedResult === null || unrealizedResult === 0n
                      ? 'asset-change-neutral' : unrealizedResult > 0n ? 'asset-change-positive' : 'asset-change-negative'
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
                          <span>{asset?.kind === 'bond' ? 'Цена от номинала' : 'Цена за бумагу'}</span>
                          <strong>{asset?.kind === 'bond'
                            ? formatQuotePercent(position.quotePercent)
                            : formatPrice(position.currentPrice)}</strong>
                          {asset?.kind === 'bond' && <small>НКД: {formatPrice(position.accruedInterestPerInstrument, 'kopecks')}</small>}
                        </span>
                        <span className="asset-list-metric">
                          <span>Стоимость позиции</span>
                          <strong>{formatMoney(toKopecks(position.marketValue))}</strong>
                          {position.priceMissing && <small>По цене покупки</small>}
                        </span>
                        <span className="asset-list-metric">
                          <span>Количество бумаг</span>
                          <strong>{asset ? formatInstrumentQuantity(position.lotQuantity * asset.lot) : '—'}</strong>
                          <small>{formatLotQuantity(position.lotQuantity)}</small>
                        </span>
                        <span className="asset-list-metric">
                          <span>{asset?.kind === 'bond' ? 'Средняя сумма покупки' : 'Средняя цена входа'}</span>
                          <strong>{formatPrice(position.averageEntryPrice, 'kopecks')}</strong>
                        </span>
                        <span className={`asset-list-metric asset-list-result ${positionResultClass}`}>
                          <span>Общий результат</span>
                          <strong>{formatProfit(positionResult)}</strong>
                          <small>{position.totalResultPercent === null
                            ? '—'
                            : `${formatSignedPercent(position.totalResultPercent)} от суммы покупок`}</small>
                          {position.unrealizedResult !== null && (
                            <small className={unrealizedResultClass}>Изменение стоимости: {formatProfit(unrealizedResult)}</small>
                          )}
                          {asset?.kind === 'bond' && toKopecks(position.paidCoupons) !== 0n && (
                            <small className="asset-paid-income">Купоны: {formatMoney(toKopecks(position.paidCoupons))}</small>
                          )}
                          {asset?.kind === 'stock' && toKopecks(position.paidDividends) !== 0n && (
                            <small className="asset-paid-income">Дивиденды: {formatMoney(toKopecks(position.paidDividends))}</small>
                          )}
                          {asset?.kind === 'bond' && toKopecks(position.paidRedemptions) !== 0n && (
                            <small>Погашения: {formatMoney(toKopecks(position.paidRedemptions))}</small>
                          )}
                        </span>
                      </button>
                    )
                  })}
                  {overview.closedPositions && overview.closedPositions.length > 0 && (
                    <>
                      <h3 className="asset-list-section-title">Закрытые позиции</h3>
                      {overview.closedPositions.map((position) => {
                        const asset = assetsById.get(position.assetId)
                        const positionResult = toKopecks(position.totalResult)
                        const resultClass = positionResult === null || positionResult === 0n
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
                              <span>Количество бумаг</span>
                              <strong>0 шт.</strong>
                              {asset?.kind === 'bond' && toKopecks(position.paidCoupons) !== 0n && (
                                <small className="asset-paid-income">Купоны: {formatMoney(toKopecks(position.paidCoupons))}</small>
                              )}
                              {asset?.kind === 'bond' && <small>Погашения: {formatMoney(toKopecks(position.paidRedemptions))}</small>}
                              {asset?.kind === 'stock' && toKopecks(position.paidDividends) !== 0n && (
                                <small className="asset-paid-income">Дивиденды: {formatMoney(toKopecks(position.paidDividends))}</small>
                              )}
                            </span>
                            <span className={`asset-list-metric asset-list-result ${resultClass}`}>
                              <span>Общий результат</span>
                              <strong>{formatProfit(positionResult)}</strong>
                              <small>{position.totalResultPercent === null
                                ? '—'
                                : `${formatSignedPercent(position.totalResultPercent)} от суммы покупок`}</small>
                            </span>
                          </button>
                        )
                      })}
                    </>
                  )}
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
            ) : tab === 'cash' ? (
              <CashOperationsList
                key={selectedPortfolio.id}
                portfolioId={selectedPortfolio.id}
                assets={assets}
                refreshVersion={refreshVersion}
                onDeleted={() => setRefreshVersion((version) => version + 1)}
              />
            ) : (
              <CalendarTab
                key={selectedPortfolio.id}
                portfolioId={selectedPortfolio.id}
                initialMonth={calendarFocusDate}
                refreshVersion={refreshVersion}
                onChanged={() => setRefreshVersion((version) => version + 1)}
                onOpenPayments={() => setTab('cash')}
              />
            )}
          </section>
          {dialogOpen && (
            <OperationDialog
              key={selectedPortfolio.id}
              portfolioId={selectedPortfolio.id}
              assets={assets}
              positions={overview?.positions ?? null}
              dividendAssetIds={[
                ...(overview?.positions?.map((position) => position.assetId) ?? []),
                ...(overview?.closedPositions?.map((position) => position.assetId) ?? []),
              ]}
              onClose={() => setDialogOpen(false)}
              onComplete={(operationKind, occurredAt) => {
                setDialogOpen(false)
                setRefreshVersion((version) => version + 1)
                if (operationKind === 'split' || operationKind === 'consolidation') {
                  setCalendarFocusDate(occurredAt)
                  setTab('calendar')
                } else {
                  setTab(operationKind === 'buy' || operationKind === 'sell' ? 'assets' : 'cash')
                }
              }}
            />
          )}
        </>
      )}
    </>
  )
}
