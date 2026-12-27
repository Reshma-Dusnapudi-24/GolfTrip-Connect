export function formatTripDate(
  value: string | null,
): string {
  if (!value) {
    return 'Not scheduled'
  }

  const date = new Date(`${value}T00:00:00Z`)

  if (Number.isNaN(date.getTime())) {
    return 'Invalid date'
  }

  return new Intl.DateTimeFormat('en-US', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(date)
}

export function formatTripDateRange(
  startDate: string | null,
  endDate: string | null,
): string {
  if (!startDate && !endDate) {
    return 'Dates to be decided'
  }

  if (startDate && !endDate) {
    return `From ${formatTripDate(startDate)}`
  }

  if (!startDate && endDate) {
    return `Until ${formatTripDate(endDate)}`
  }

  if (startDate === endDate) {
    return formatTripDate(startDate)
  }

  return `${formatTripDate(startDate)} - ${formatTripDate(endDate)}`
}

export function formatTripCapacity(
  capacity: number | null,
): string {
  return capacity === null
    ? 'Unlimited capacity'
    : `${capacity} player places`
}
