import { useEffect, useState } from 'react'
import {
  deleteBondPayment,
  deleteCashOperation,
  deleteDividend,
  loadBondPayments,
  loadCashOperations,
  loadDividends,
  type Asset,
  type BondPayment,
  type CashOperation,
  type DividendPayment,
} from './api/operations'
import { formatOperationDateTime } from './dateTime'
import { formatMoney, toKopecks } from './money'
import OperationDialog from './OperationDialog'

type CashOperationsState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; operations: (CashOperation | BondPayment | DividendPayment)[] }

type MoneyOperation = CashOperation | BondPayment | DividendPayment

function operationLabel(operation: MoneyOperation): string {
  switch (operation.kind) {
    case 'deposit': return 'пополнение'
    case 'withdrawal': return 'вывод'
    case 'coupon': return 'купон'
    case 'redemption': return 'погашение'
    case 'dividend': return 'дивиденд'
  }
}

function operationKey(operation: MoneyOperation): string {
  return `${operation.kind}-${operation.id}`
}

type Props = {
  portfolioId: number
  assets: Asset[]
  refreshVersion: number
  onDeleted: () => void
}

export default function CashOperationsList({ portfolioId, assets, refreshVersion, onDeleted }: Props) {
  const [state, setState] = useState<CashOperationsState>({ status: 'loading' })
  const [deletingKey, setDeletingKey] = useState<string | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [editingOperation, setEditingOperation] = useState<MoneyOperation | null>(null)

  async function handleDelete(operation: MoneyOperation) {
    if (!window.confirm(`Удалить ${operationLabel(operation)} на ${formatMoney(toKopecks(operation.amount))} от ${formatOperationDateTime(new Date(operation.occurred_at))}?\nЭто действие нельзя отменить.`)) return

    setDeleteError(null)
    setDeletingKey(operationKey(operation))
    try {
      if (operation.kind === 'dividend') await deleteDividend(portfolioId, operation.id)
      else if ('asset_id' in operation) await deleteBondPayment(portfolioId, operation.id)
      else await deleteCashOperation(portfolioId, operation.id)
      onDeleted()
    } catch (error) {
      setDeleteError(error instanceof Error ? error.message : 'Не удалось удалить денежную операцию.')
    } finally {
      setDeletingKey(null)
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    setState({ status: 'loading' })
    void Promise.all([
      loadCashOperations(portfolioId, controller.signal),
      loadBondPayments(portfolioId, controller.signal),
      loadDividends(portfolioId, controller.signal),
    ])
      .then(([cashOperations, bondPayments, dividends]) => {
        if (controller.signal.aborted) return
        const operations = [...cashOperations, ...bondPayments, ...dividends]
        operations.sort((a, b) =>
          Date.parse(b.occurred_at) - Date.parse(a.occurred_at) || b.order_key - a.order_key,
        )
        setState({ status: 'ready', operations })
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ status: 'error' })
      })
    return () => controller.abort()
  }, [portfolioId, refreshVersion])

  if (state.status === 'loading') {
    return <div className="empty-state" role="status"><p>Загружаем денежные операции…</p></div>
  }
  if (state.status === 'error') {
    return <div className="empty-state" role="alert"><p>Не удалось загрузить денежные операции.</p></div>
  }
  if (state.operations.length === 0) {
    return <div className="empty-state"><p>В этом портфеле пока нет денежных операций и выплат.</p></div>
  }

  return (
    <div className="trade-list">
      {deleteError && <p className="operation-delete-error" role="alert">{deleteError}</p>}
      {state.operations.map((operation) => {
        const isAssetPayment = 'asset_id' in operation
        const asset = isAssetPayment ? assets.find((item) => item.id === operation.asset_id) : null
        const amount = toKopecks(operation.amount)
        const commission = isAssetPayment ? 0n : toKopecks(operation.commission)
        const balanceChange = amount === null || commission === null
          ? null
          : operation.kind === 'withdrawal' ? -(amount + commission)
            : isAssetPayment ? amount : amount - commission
        return (
          <article className="operation-row" key={operationKey(operation)}>
            <div className="trade-row cash-row">
              <div className="trade-date">
                <span>{formatOperationDateTime(new Date(operation.occurred_at))}</span>
                <strong className={`trade-kind cash-kind-${operation.kind}`}>
                  {operation.kind === 'deposit' ? 'Пополнение'
                    : operation.kind === 'withdrawal' ? 'Вывод'
                      : operation.kind === 'coupon' ? 'Купон'
                        : operation.kind === 'redemption' ? 'Погашение' : 'Дивиденд'}
                </strong>
                {asset && <small>{asset.ticker} · {asset.name}</small>}
              </div>
              <div className="trade-metric">
                <span>{operation.kind === 'dividend' ? 'Зачислено' : 'Сумма'}</span>
                <strong>{formatMoney(amount)}</strong>
                {operation.kind === 'dividend' && toKopecks(operation.tax_withheld) !== 0n && (
                  <small>Начислено: {formatMoney(toKopecks(operation.gross_amount))} · Налог: {formatMoney(toKopecks(operation.tax_withheld))}</small>
                )}
              </div>
              {!isAssetPayment && <div className="trade-metric">
                <span>Комиссия</span>
                <strong>{formatMoney(commission)}</strong>
              </div>}
              <div className="trade-metric">
                <span>Изменение остатка</span>
                <strong className={operation.kind === 'withdrawal' ? 'cash-outflow' : 'cash-inflow'}>
                  {balanceChange !== null && balanceChange > 0n ? '+' : ''}{formatMoney(balanceChange)}
                </strong>
              </div>
              {operation.comment && <p className="trade-comment">{operation.comment}</p>}
            </div>
            <div className="operation-row-actions">
              <button
                className="edit-operation-button"
                type="button"
                onClick={() => setEditingOperation(operation)}
                disabled={deletingKey !== null}
                aria-label={`Изменить ${operationLabel(operation)} на ${formatMoney(amount)}`}
              >
                Изменить
              </button>
              <button
                className="delete-operation-button"
                type="button"
                onClick={() => void handleDelete(operation)}
                disabled={deletingKey !== null}
                aria-label={`Удалить ${operationLabel(operation)} на ${formatMoney(amount)}`}
              >
                {deletingKey === operationKey(operation) ? 'Удаляем…' : 'Удалить'}
              </button>
            </div>
          </article>
        )
      })}
      {editingOperation && (
        <OperationDialog
          key={`${editingOperation.kind}-${editingOperation.id}`}
          portfolioId={portfolioId}
          assets={assets}
          positions={null}
          editingPayment={editingOperation.kind === 'coupon' || editingOperation.kind === 'redemption' ? editingOperation : undefined}
          editingDividend={editingOperation.kind === 'dividend' ? editingOperation : undefined}
          editingCashOperation={editingOperation.kind === 'deposit' || editingOperation.kind === 'withdrawal' ? editingOperation : undefined}
          dividendAssetIds={editingOperation.kind === 'dividend' ? [editingOperation.asset_id] : []}
          onClose={() => setEditingOperation(null)}
          onComplete={() => {
            setEditingOperation(null)
            onDeleted()
          }}
        />
      )}
    </div>
  )
}
