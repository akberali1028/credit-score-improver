const rupees = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

/** 132800 -> "₹1,32,800" (Indian grouping, same as backend/app/money.py). */
export const inr = (amount: number) => `₹${rupees.format(amount)}`;

/** "2026-08" -> "Aug 2026", "2026-08-12" -> "12 Aug 2026". */
export function niceDate(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  if (!y || !m) return iso;
  const date = new Date(y, m - 1, d || 1);
  return date.toLocaleDateString("en-IN", d ? { day: "numeric", month: "short", year: "numeric" } : { month: "short", year: "numeric" });
}

export const accountName = (lender: string, type: string) => `${lender} ${type.toLowerCase()}`;
