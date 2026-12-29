/** Parse public UTC timestamps consistently on the server and in the browser. */
const timestampPattern = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:\d{2})?$/;
const beijingDateFormatter = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai',
  year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false,
});

export function parseUtcTimestampMs(input: string | Date | number | null | undefined): number | null {
  if (input instanceof Date) input = input.getTime();
  if (typeof input === 'number') return Number.isFinite(input) ? input : null;
  if (typeof input !== 'string') return null;
  const value = input.trim();
  const match = timestampPattern.exec(value);
  if (!match) {
    // Runtime MySQL rows can contain String(Date). Never let Date.parse guess a local timezone.
    if (!/^[A-Za-z]{3},? .* GMT(?:[+-]\d{4})?(?: \(.*\))?$/.test(value)) return null;
    const ms = Date.parse(value);
    return Number.isFinite(ms) ? ms : null;
  }

  const [, y, m, d, h, min, s, fraction = '', zone] = match;
  const year = Number(y), month = Number(m), day = Number(d);
  if (year < 1 || month < 1 || month > 12 || day < 1 || Number(h) > 23 || Number(min) > 59 || Number(s) > 59) return null;
  const millis = Number(fraction.slice(0, 3).padEnd(3, '0'));
  const date = new Date(Date.UTC(year, month - 1, day, Number(h), Number(min), Number(s), millis));
  // Date.UTC treats years 0..99 as 1900..1999 and rolls excess days into the next month.
  if (year < 100) date.setUTCFullYear(year);
  if (date.getUTCMonth() !== month - 1) return null;
  if (!zone || zone === 'Z') return date.getTime();
  const hours = Number(zone.slice(1, 3)), minutes = Number(zone.slice(4));
  if (hours > 23 || minutes > 59) return null;
  const offsetMinutes = (hours * 60 + minutes) * (zone[0] === '+' ? 1 : -1);
  return date.getTime() - offsetMinutes * 60_000;
}

export function formatBeijingTimeMs(ms: number | null | undefined): string {
  if (typeof ms !== 'number' || !Number.isFinite(ms) || Math.abs(ms) > 8.64e15) return '';
  return beijingDateFormatter.format(ms);
}

export function formatBeijingRefreshTime(input: string | Date | null | undefined): string {
  return formatBeijingTimeMs(parseUtcTimestampMs(input));
}
