import { useEffect, useState } from 'react'
import { loadCashOperations, type CashOperation } from './api/operations'
import { formatMoney, toKopecks } from './money'

type CashOperationsState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; operations: CashOperation[] }

const dateFormatter = new Intl.DateTimeFormat('ru-RU', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

type Props = {
  portfolioId: number
  refreshVersion: number
}

export default function CashOperationsList({ portfolioId, refreshVersion }: Props) {
  const [state, setState] = useState<CashOperationsState>({ status: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    setState({ status: 'loading' })
    void loadCashOperations(portfolioId, controller.signal)
      .then((operations) => {
        if (controller.signal.aborted) return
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
    return <div className="empty-state"><p>В этом портфеле пока нет пополнений и выводов.</p></div>
  }

  return (
    <div className="trade-list">
      {state.operations.map((operation) => {
        const amount = toKopecks(operation.amount)
        const commission = toKopecks(operation.commission)
        const balanceChange = amount === null || commission === null
          ? null
          : operation.kind === 'deposit' ? amount - commission : -(amount + commission)
        return (
          <article className="trade-row cash-row" key={operation.id}>
            <div className="trade-date">
              <span>{dateFormatter.format(new Date(operation.occurred_at))}</span>
              <strong className={`trade-kind cash-kind-${operation.kind}`}>
                {operation.kind === 'deposit' ? 'Пополнение' : 'Вывод'}
              </strong>
            </div>
            <div className="trade-metric">
              <span>Сумма</span>
              <strong>{formatMoney(amount)}</strong>
            </div>
            <div className="trade-metric">
              <span>Комиссия</span>
              <strong>{formatMoney(commission)}</strong>
            </div>
            <div className="trade-metric">
              <span>Изменение остатка</span>
              <strong className={operation.kind === 'deposit' ? 'cash-inflow' : 'cash-outflow'}>
                {balanceChange !== null && balanceChange > 0n ? '+' : ''}{formatMoney(balanceChange)}
              </strong>
            </div>
            {operation.comment && <p className="trade-comment">{operation.comment}</p>}
          </article>
        )
      })}
    </div>
  )
}
