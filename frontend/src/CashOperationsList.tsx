import { useEffect, useState } from 'react'
import {
  deleteBondPayment,
  deleteCashOperation,
  loadBondPayments,
  loadCashOperations,
  type Asset,
  type BondPayment,
  type CashOperation,
} from './api/operations'
import { formatOperationDateTime } from './dateTime'
import { formatMoney, toKopecks } from './money'
import OperationDialog from './OperationDialog'

type CashOperationsState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; operations: (CashOperation | BondPayment)[] }

type Props = {
  portfolioId: number
  assets: Asset[]
  refreshVersion: number
  onDeleted: () => void
}

export default function CashOperationsList({ portfolioId, assets, refreshVersion, onDeleted }: Props) {
  const [state, setState] = useState<CashOperationsState>({ status: 'loading' })
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [editingOperation, setEditingOperation] = useState<CashOperation | BondPayment | null>(null)

  async function handleDelete(operation: CashOperation | BondPayment) {
    const kind = operation.kind === 'deposit' ? 'пополнение'
      : operation.kind === 'withdrawal' ? 'вывод'
      : operation.kind === 'coupon' ? 'купон' : 'погашение'
    if (!window.confirm(`Удалить ${kind} на ${formatMoney(toKopecks(operation.amount))} от ${formatOperationDateTime(new Date(operation.occurred_at))}?\nЭто действие нельзя отменить.`)) return

    setDeleteError(null)
    setDeletingId(operation.id)
    try {
      if ('asset_id' in operation) await deleteBondPayment(portfolioId, operation.id)
      else await deleteCashOperation(portfolioId, operation.id)
      onDeleted()
    } catch (error) {
      setDeleteError(error instanceof Error ? error.message : 'Не удалось удалить денежную операцию.')
    } finally {
      setDeletingId(null)
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    setState({ status: 'loading' })
    void Promise.all([
      loadCashOperations(portfolioId, controller.signal),
      loadBondPayments(portfolioId, controller.signal),
    ])
      .then(([cashOperations, bondPayments]) => {
        if (controller.signal.aborted) return
        const operations = [...cashOperations, ...bondPayments]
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
        const isBondPayment = 'asset_id' in operation
        const bond = isBondPayment ? assets.find((asset) => asset.id === operation.asset_id) : null
        const amount = toKopecks(operation.amount)
        const commission = isBondPayment ? 0n : toKopecks(operation.commission)
        const balanceChange = amount === null || commission === null
          ? null
          : operation.kind === 'withdrawal' ? -(amount + commission)
            : isBondPayment ? amount : amount - commission
        return (
          <article className="operation-row" key={`${isBondPayment ? 'bond' : 'cash'}-${operation.id}`}>
            <div className="trade-row cash-row">
              <div className="trade-date">
                <span>{formatOperationDateTime(new Date(operation.occurred_at))}</span>
                <strong className={`trade-kind cash-kind-${operation.kind}`}>
                  {operation.kind === 'deposit' ? 'Пополнение'
                    : operation.kind === 'withdrawal' ? 'Вывод'
                      : operation.kind === 'coupon' ? 'Купон' : 'Погашение'}
                </strong>
                {bond && <small>{bond.ticker} · {bond.name}</small>}
              </div>
              <div className="trade-metric">
                <span>Сумма</span>
                <strong>{formatMoney(amount)}</strong>
              </div>
              {!isBondPayment && <div className="trade-metric">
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
                disabled={deletingId !== null}
                aria-label={`Изменить ${operation.kind === 'deposit' ? 'пополнение'
                  : operation.kind === 'withdrawal' ? 'вывод'
                    : operation.kind === 'coupon' ? 'купон' : 'погашение'} на ${formatMoney(amount)}`}
              >
                Изменить
              </button>
              <button
                className="delete-operation-button"
                type="button"
                onClick={() => void handleDelete(operation)}
                disabled={deletingId !== null}
                aria-label={`Удалить ${operation.kind === 'deposit' ? 'пополнение'
                  : operation.kind === 'withdrawal' ? 'вывод'
                    : operation.kind === 'coupon' ? 'купон' : 'погашение'} на ${formatMoney(amount)}`}
              >
                {deletingId === operation.id ? 'Удаляем…' : 'Удалить'}
              </button>
            </div>
          </article>
        )
      })}
      {editingOperation && (
        <OperationDialog
          key={`${'asset_id' in editingOperation ? 'bond' : 'cash'}-${editingOperation.id}`}
          portfolioId={portfolioId}
          assets={assets}
          positions={null}
          editingPayment={'asset_id' in editingOperation ? editingOperation : undefined}
          editingCashOperation={'asset_id' in editingOperation ? undefined : editingOperation}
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
