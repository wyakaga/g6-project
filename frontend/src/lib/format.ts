/**
 * Indonesian currency formatter utility.
 *
 * Implements strict format: Rp prefix, dot thousands, comma decimals.
 * Follows design.md section 5.
 */

/**
 * Format a number or string into Indonesian Rupiah string with tabular numerals.
 *
 * @param amount - The numeric nominal value to format
 * @param includeDecimals - Whether to format fractional decimals
 * @returns Formatted Rupiah string, e.g. "Rp12.500.750"
 */
export function formatRupiah(amount: number | string, includeDecimals = false): string {
  const num = typeof amount === "string" ? parseFloat(amount) : amount;
  if (isNaN(num)) {
    return "Rp0";
  }

  const isNegative = num < 0;
  const absNum = Math.abs(num);

  const parts = absNum.toFixed(includeDecimals ? 2 : 0).split(".");
  const integerPart = parts[0] ?? "0";
  const decimalPart = parts[1];

  // Group thousands by dots
  const withDots = integerPart.replace(/\B(?=(\d{3})+(?!\d))/g, ".");

  const formatted =
    includeDecimals && decimalPart && decimalPart !== "00"
      ? `Rp${withDots},${decimalPart}`
      : `Rp${withDots}`;

  return isNegative ? `-${formatted}` : formatted;
}
