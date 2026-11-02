import { format } from 'date-fns'

const operationDateTimeFormatter = new Intl.DateTimeFormat('ru-RU', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

export function formatOperationDateTime(date: Date): string {
  return operationDateTimeFormatter.format(date)
}

export function formatDateInput(date: Date): string {
  return format(date, 'dd.MM.yyyy')
}

export function formatTimeInput(date: Date): string {
  return format(date, 'HH:mm')
}

export function formatDateTyping(value: string): string {
  const digits = value.replace(/\D/g, '').slice(0, 8)
  if (digits.length <= 2) return digits
  if (digits.length <= 4) return `${digits.slice(0, 2)}.${digits.slice(2)}`
  return `${digits.slice(0, 2)}.${digits.slice(2, 4)}.${digits.slice(4)}`
}

export function formatTimeTyping(value: string): string {
  const digits = value.replace(/\D/g, '').slice(0, 4)
  if (digits.length <= 2) return digits
  return `${digits.slice(0, 2)}:${digits.slice(2)}`
}

export function parseDateInput(value: string): Date | null {
  const match = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec(value.trim())
  if (!match) return null

  const day = Number(match[1])
  const month = Number(match[2])
  const year = Number(match[3])
  if (year < 1000) return null

  const date = new Date(year, month - 1, day)
  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) {
    return null
  }
  return date
}

export function parseOperationDateTime(dateValue: string, timeValue: string): Date | null {
  const date = parseDateInput(dateValue)
  const time = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(timeValue.trim())
  if (!date || !time) return null

  const hours = Number(time[1])
  const minutes = Number(time[2])
  const timestamp = new Date(date.getFullYear(), date.getMonth(), date.getDate(), hours, minutes)
  if (timestamp.getHours() !== hours || timestamp.getMinutes() !== minutes) return null
  return timestamp
}
