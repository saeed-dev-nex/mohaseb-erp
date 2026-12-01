import React, { useEffect, useRef, useState } from "react";
import { numberToWords } from "../utils/persian";
import { currencyLabel, toDisplayAmount, useCurrency } from "../lib/money";

/**
 * MoneyInput — ورود مبلغ کامل (تومان) با جداکنندهٔ هزارگان و معادل
 * فارسی مبلغ. برخلاف PriceInput که مبلغ را «به هزار واحد» می‌گیرد،
 * این کامپوننت خودِ مبلغ کامل را ویرایش می‌کند و برای فیلدهایی است
 * که مقدارشان خام ذخیره می‌شود (قیمت خرید، حقوق، اقساط و …).
 *
 * هنگام تایپ، ارقام با جداکنندهٔ سه‌تایی نمایش داده می‌شوند تا
 * خواندن و وارد کردن مبلغ راحت و خطا کمتر شود، و زیر فیلد معادل
 * مبلغ به حروف نوشته می‌شود.
 */

export const toLatinDigits = (s: string) =>
  s
    .replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)))
    .replace(/[٠-٩]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)));

export const groupThousands = (digits: string) =>
  digits.replace(/\B(?=(\d{3})+(?!\d))/g, "٬");

const fmt = (n: number) => new Intl.NumberFormat("fa-IR").format(n || 0);

type MoneyInputProps = {
  value?: number | string | null;
  onChange: (value: number) => void;
  placeholder?: string;
  className?: string;
  disabled?: boolean;
  /** Dense grids (payslip cells): separators only, no words line. */
  compact?: boolean;
  /** Fire onChange on blur instead of every keystroke (cells whose
   * change triggers a server recalculation). */
  commitOnBlur?: boolean;
};

const MoneyInput = ({
  value,
  onChange,
  placeholder = "۰",
  className = "",
  disabled = false,
  compact = false,
  commitOnBlur = false,
}: MoneyInputProps) => {
  const { unit } = useCurrency();
  const amount = Number(value) || 0;
  const [text, setText] = useState(() =>
    amount > 0 ? groupThousands(String(amount)) : "",
  );
  const focusedRef = useRef(false);

  // Keep the text in sync with external value changes (form resets,
  // picking a catalog row, …) without fighting the typist.
  useEffect(() => {
    if (!focusedRef.current) {
      setText(amount > 0 ? groupThousands(String(amount)) : "");
    }
  }, [amount]);

  const displayAmount = toDisplayAmount(amount);
  const label = currencyLabel(unit);

  return (
    <div className="space-y-1">
      <input
        type="text"
        inputMode="numeric"
        dir="ltr"
        disabled={disabled}
        value={text}
        placeholder={placeholder}
        onFocus={() => {
          focusedRef.current = true;
        }}
        onBlur={() => {
          focusedRef.current = false;
          if (commitOnBlur) {
            const digits = toLatinDigits(text).replace(/[^0-9]/g, "");
            onChange(digits ? Number(digits) : 0);
          }
          setText(amount > 0 ? groupThousands(String(amount)) : "");
        }}
        onChange={(e) => {
          const digits = toLatinDigits(e.target.value).replace(/[^0-9]/g, "");
          setText(digits ? groupThousands(digits) : "");
          if (!commitOnBlur) onChange(digits ? Number(digits) : 0);
        }}
        className={
          className ||
          "w-full px-3 py-2 bg-slate-700/50 border border-slate-600/50 rounded-xl text-white text-sm text-left placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500/40 transition-all"
        }
      />
      {!compact && (
        <p
          className="h-4 overflow-hidden whitespace-nowrap text-ellipsis text-[10px] leading-4 text-emerald-400/70 pr-1 text-right"
          dir="rtl"
          title={
            amount > 0
              ? `= ${fmt(displayAmount)} ${label} (${numberToWords(displayAmount)})`
              : undefined
          }
        >
          {amount > 0 && (
            <>
              ={" "}
              <span className="font-semibold text-emerald-400">
                {fmt(displayAmount)} {label}
              </span>{" "}
              <span className="text-emerald-400/60">
                ({numberToWords(displayAmount)})
              </span>
            </>
          )}
        </p>
      )}
    </div>
  );
};

export default MoneyInput;
