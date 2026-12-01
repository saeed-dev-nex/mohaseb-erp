import { useEffect, useState } from "react";

/**
 * Money unit (واحد پول). Each BUSINESS denominates all of its
 * amounts in its own unit («تومان» or «ریال», Business.currency_unit):
 * amounts are stored, entered and shown in that unit directly —
 * whole units, exact digits, no thousands-entry and no ×10 display
 * conversion anywhere. The active unit here follows the currently
 * selected business (set from Layout/business switching); it only
 * drives the label and formatting, never a conversion.
 */

export type CurrencyUnit = "toman" | "rial";

let current: CurrencyUnit = "toman";
const listeners = new Set<() => void>();

export function setCurrencyUnit(unit: string | null | undefined): void {
  const next: CurrencyUnit = unit === "rial" ? "rial" : "toman";
  if (next === current) return;
  current = next;
  listeners.forEach((fn) => fn());
}

export function getCurrencyUnit(): CurrencyUnit {
  return current;
}

export function currencyLabel(unit: CurrencyUnit = current): string {
  return unit === "rial" ? "ریال" : "تومان";
}

/**
 * Stored → display. Identity since the storage unit IS the display
 * unit; kept so call sites read clearly and a future conversion has
 * exactly one home.
 */
export function toDisplayAmount(stored: number): number {
  return stored;
}

/** Display → stored. Identity — see toDisplayAmount. */
export function fromDisplayAmount(display: number): number {
  return display;
}

const faNum = new Intl.NumberFormat("fa-IR");

/** «۱۲٬۰۰۰» — the amount formatted with Persian digits, no label. */
export function formatAmount(
  value: number | string | null | undefined,
): string {
  return faNum.format(Math.round(Number(value) || 0));
}

/** «۱۲٬۰۰۰ تومان» — formatted amount with the active unit label. */
export function formatMoney(
  stored: number | string | null | undefined,
): string {
  return `${formatAmount(stored)} ${currencyLabel()}`;
}

export function useCurrency() {
  const [, setTick] = useState(0);
  useEffect(() => {
    const fn = () => setTick((t) => t + 1);
    listeners.add(fn);
    return () => {
      listeners.delete(fn);
    };
  }, []);
  return {
    unit: current,
    label: currencyLabel(),
    toDisplay: toDisplayAmount,
    fromDisplay: fromDisplayAmount,
    formatMoney,
    formatAmount,
  };
}
