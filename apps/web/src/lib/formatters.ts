const MONTH_ABBR = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
] as const;

export const TABULAR_NUMS_CLASS = "tabular-nums" as const;

export interface FormatInrOptions {
  readonly decimals?: number;
}

function formatIndianGrouping(absRounded: number, decimals: number): string {
  const fixed = absRounded.toFixed(decimals);
  const parts = fixed.split(".");
  const intPart = parts[0] ?? "0";
  const decPart = parts[1];

  let groupedInt = intPart;
  if (intPart.length > 3) {
    const lastThree = intPart.slice(-3);
    const leading = intPart.slice(0, -3);
    const leadingPairs = leading.replace(/\B(?=(\d{2})+(?!\d))/g, ",");
    groupedInt = `${leadingPairs},${lastThree}`;
  }

  return decPart !== undefined ? `${groupedInt}.${decPart}` : groupedInt;
}

export function formatInr(amountInr: number, options?: FormatInrOptions): string {
  if (!Number.isFinite(amountInr)) {
    return "₹0";
  }
  const decimals = options?.decimals ?? 0;
  const factor = 10 ** decimals;
  const rounded = Math.round(amountInr * factor) / factor;
  const isNegative = rounded < 0;
  const formatted = formatIndianGrouping(Math.abs(rounded), decimals);
  return isNegative ? `-₹${formatted}` : `₹${formatted}`;
}

export function formatSignedInr(amountInr: number, options?: FormatInrOptions): string {
  if (!Number.isFinite(amountInr)) {
    return "+₹0";
  }
  const decimals = options?.decimals ?? 0;
  const factor = 10 ** decimals;
  const rounded = Math.round(amountInr * factor) / factor;
  const sign = rounded < 0 ? "-" : "+";
  const formatted = formatIndianGrouping(Math.abs(rounded), decimals);
  return `${sign}₹${formatted}`;
}

export function pnlColorClass(
  val: number,
): "text-ink-muted" | "text-severity-verified-ink" | "text-severity-critical-ink" {
  if (!Number.isFinite(val) || Math.abs(val) < 0.5) {
    return "text-ink-muted";
  }
  return val >= 0.5 ? "text-severity-verified-ink" : "text-severity-critical-ink";
}

export function formatPnlInr(amountInr: number, options?: FormatInrOptions): string {
  if (!Number.isFinite(amountInr) || Math.abs(amountInr) < 0.5) {
    return "₹0";
  }
  return formatSignedInr(amountInr, options);
}

export function formatSignedPct(pct: number, decimals = 1): string {
  if (!Number.isFinite(pct)) {
    return `+${(0).toFixed(decimals)}%`;
  }
  const factor = 10 ** decimals;
  const rounded = Math.round(pct * factor) / factor;
  const sign = rounded < 0 ? "-" : "+";
  return `${sign}${Math.abs(rounded).toFixed(decimals)}%`;
}

export function formatUnsignedPct(pct: number, decimals = 1): string {
  if (!Number.isFinite(pct)) {
    return `${(0).toFixed(decimals)}%`;
  }
  return `${Math.abs(pct).toFixed(decimals)}%`;
}

export function formatIstDateTime(isoIst: string): string {
  const trimmed = isoIst.trim();
  if (trimmed.startsWith("9999-")) {
    return "3:45 PM today";
  }
  const match =
    /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?/.exec(trimmed);
  if (match !== null) {
    const year = match[1] ?? "1970";
    const monthIdx = Number.parseInt(match[2] ?? "1", 10) - 1;
    const day = match[3] ?? "01";
    const monthName = MONTH_ABBR[monthIdx] ?? "Jan";
    const hour = match[4];
    const minute = match[5];
    if (hour !== undefined && minute !== undefined) {
      return `${day} ${monthName} ${year}, ${hour}:${minute} IST`;
    }
    return `${day} ${monthName} ${year}`;
  }
  return isoIst;
}

export function formatIstTime12h(isoIst: string): string {
  const trimmed = isoIst.trim();
  if (trimmed.startsWith("9999-")) {
    return "3:45 PM";
  }
  const match = /[T ](\d{2}):(\d{2})/.exec(trimmed);
  if (match !== null) {
    const h24 = Number.parseInt(match[1] ?? "0", 10);
    const min = match[2] ?? "00";
    const suffix = h24 >= 12 ? "PM" : "AM";
    const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
    return `${h12}:${min} ${suffix}`;
  }
  return formatIstDateTime(isoIst);
}

export function formatIstShortDate(isoDateOrTs: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(isoDateOrTs.trim());
  if (match !== null) {
    const monthIdx = Number.parseInt(match[2] ?? "1", 10) - 1;
    const day = match[3] ?? "01";
    const monthName = MONTH_ABBR[monthIdx] ?? "Jan";
    return `${day} ${monthName}`;
  }
  return isoDateOrTs;
}

export function shortenSha256(hashHex: string): string {
  const trimmed = hashHex.trim();
  if (trimmed.length <= 12) {
    return trimmed;
  }
  return `${trimmed.slice(0, 4)}...${trimmed.slice(-4)}`;
}
