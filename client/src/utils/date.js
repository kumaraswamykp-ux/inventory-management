// Parse a YYYY-MM-DD string as a local calendar date. new Date('YYYY-MM-DD') treats it
// as UTC midnight, which shows the previous day in timezones west of UTC.
export function formatIsoDate(isoDate, locale = 'en') {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(isoDate || '')
  if (!match) return '-'
  const [, year, month, day] = match.map(Number)
  const date = new Date(year, month - 1, day)
  return date.toLocaleDateString(locale === 'ja' ? 'ja-JP' : 'en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric'
  })
}
