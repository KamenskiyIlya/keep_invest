export const integerFormatter = new Intl.NumberFormat('ru-RU', {
  maximumFractionDigits: 0,
})

export function formatInstrumentQuantity(quantity: number): string {
  return `${integerFormatter.format(quantity)} шт.`
}

export function formatLotQuantity(quantity: number): string {
  const lastTwo = quantity % 100
  const lastOne = quantity % 10
  const word = lastTwo >= 11 && lastTwo <= 14
    ? 'лотов'
    : lastOne === 1 ? 'лот' : lastOne >= 2 && lastOne <= 4 ? 'лота' : 'лотов'
  return `${integerFormatter.format(quantity)} ${word}`
}

export function toKopecks(value: string | null): bigint | null {
  if (value === null) return null
  const parts = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(value)
  if (!parts) return null

  const sign = parts[1] === '-' ? -1n : 1n
  return sign * (BigInt(parts[2]) * 100n + BigInt((parts[3] ?? '').padEnd(2, '0')))
}

export function toMoneyInput(value: bigint | null): string {
  if (value === null) return ''
  return `${value / 100n}.${(value % 100n).toString().padStart(2, '0')}`
}

export function sumMoney(values: (string | null)[]): bigint | null {
  let total = 0n
  for (const value of values) {
    const amount = toKopecks(value)
    if (amount === null) return null
    total += amount
  }
  return total
}

export function formatMoney(value: bigint | null): string {
  if (value === null) return '—'
  const absolute = value < 0n ? -value : value
  const sign = value < 0n ? '−' : ''
  const rubles = integerFormatter.format(absolute / 100n)
  const kopecks = (absolute % 100n).toString().padStart(2, '0')
  return `${sign}${rubles},${kopecks} ₽`
}

export function formatPrice(value: string | null, precision: 'full' | 'kopecks' = 'full'): string {
  if (value === null) return '—'
  const parts = /^(-?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/.exec(value)
  if (!parts) return '—'
  const exponent = Number(parts[4] ?? 0)
  if (!Number.isSafeInteger(exponent) || Math.abs(exponent) > 100) return '—'
  const digits = parts[2] + (parts[3] ?? '')
  const decimalPoint = parts[2].length + exponent
  const rubles = decimalPoint <= 0
    ? '0'
    : decimalPoint >= digits.length
      ? digits + '0'.repeat(decimalPoint - digits.length)
      : digits.slice(0, decimalPoint)
  const kopecks = decimalPoint <= 0
    ? '0'.repeat(-decimalPoint) + digits
    : digits.slice(decimalPoint)
  if (precision === 'kopecks') {
    const rounded = BigInt(rubles) * 100n
      + BigInt(kopecks.slice(0, 2).padEnd(2, '0'))
      + (kopecks.length > 2 && kopecks[2] >= '5' ? 1n : 0n)
    return formatMoney(parts[1] === '-' ? -rounded : rounded)
  }
  const fraction = kopecks.replace(/0+$/, '').padEnd(2, '0')
  return `${parts[1] === '-' ? '−' : ''}${integerFormatter.format(BigInt(rubles))},${fraction} ₽`
}

export function formatSignedPercent(value: string | null): string {
  const hundredths = toKopecks(value)
  if (hundredths === null) return '—'
  const absolute = hundredths < 0n ? -hundredths : hundredths
  const sign = hundredths > 0n ? '+' : hundredths < 0n ? '−' : ''
  return `${sign}${integerFormatter.format(absolute / 100n)},${(absolute % 100n).toString().padStart(2, '0')}%`
}

export function formatQuotePercent(value: string | null): string {
  if (value === null) return '—'
  const parts = /^(\d+)(?:\.(\d+))?$/.exec(value)
  if (!parts) return '—'
  const fraction = (parts[2] ?? '').replace(/0+$/, '').padEnd(2, '0')
  return `${integerFormatter.format(BigInt(parts[1]))},${fraction}%`
}

export function formatProfit(value: bigint | null): string {
  if (value === null) return '—'
  return `${value > 0n ? '+' : ''}${formatMoney(value)}`
}

export function formatProfitPercent(profit: bigint | null, contributions: bigint | null): string {
  if (profit === null || contributions === null || contributions <= 0n) {
    return '—'
  }

  const absolute = profit < 0n ? -profit : profit
  const hundredths = (absolute * 10000n + contributions / 2n) / contributions
  const sign = profit > 0n ? '+' : profit < 0n ? '−' : ''
  return `${sign}${integerFormatter.format(hundredths / 100n)},${(hundredths % 100n).toString().padStart(2, '0')}%`
}
