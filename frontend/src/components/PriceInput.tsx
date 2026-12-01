import React, { useRef } from "react";
import type { InputHTMLAttributes } from "react";
import { numberToWords } from "../utils/persian";
import { currencyLabel, useCurrency } from "../lib/money";
import { groupThousands, toLatinDigits } from "./MoneyInput";

/**
 * PriceInput — ورود دقیق مبلغ به واحد پول کسب‌وکار
 *
 * کاربر مبلغ کامل را همان‌طور که هست وارد می‌کند (با جداکنندهٔ
 * هزارگان هنگام تایپ) و همان مقدار عیناً ذخیره می‌شود؛ هیچ منطق
 * «هزار واحد» یا تبدیل واحدی در کار نیست. خط زیر فیلد، مبلغ را به
 * رقم و حروف نشان می‌دهد تا اشتباه تایپی زود دیده شود.
 *
 * Props:
 *   value     — مقدار واقعی به واحد پول کسب‌وکار (مثلاً 200000)
 *   onChange  — callback با مقدار واقعی جدید
 *   placeholder, className, ...rest
 */

const fmt = (n: number | string) =>
  new Intl.NumberFormat("fa-IR").format(Number(n) || 0);

type PriceInputProps = {
  value?: number | string | null;
  onChange: (value: number) => void;
  placeholder?: string;
  className?: string;
  borderColor?: string;
  blankWhenZero?: boolean;
} & Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "value" | "onChange" | "placeholder" | "className"
>;

const PriceInput = ({
  value,
  onChange,
  placeholder = "0",
  className = "",
  borderColor = "",
  blankWhenZero = false,
  ...rest
}: PriceInputProps) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const { unit } = useCurrency();

  const realAmount = Number(value) || 0;
  const shownValue =
    value && !(blankWhenZero && realAmount === 0) ? String(realAmount) : "";
  const label = currencyLabel(unit);

  const baseCls =
    "flex items-center justify-end w-full px-3 py-2 bg-slate-700/50 border border-slate-600/50 rounded-xl text-white text-sm placeholder-slate-500 focus-within:ring-2 focus-within:ring-blue-500/40 transition-all";

  return (
    <div className="space-y-1">
      <div
        ref={containerRef}
        className={`${baseCls} ${borderColor} ${className} cursor-text`}
        onClick={() => inputRef.current?.focus()}
        dir="ltr"
      >
        <span className="text-slate-400 text-xs ml-1.5 font-medium leading-none select-none">
          {label}
        </span>
        <input
          ref={inputRef}
          type="text"
          inputMode="numeric"
          value={shownValue === "" ? "" : groupThousands(shownValue)}
          onChange={(e) => {
            const raw = toLatinDigits(e.target.value).replace(/[^0-9]/g, "");
            onChange(raw === "" ? 0 : Number(raw));
          }}
          placeholder={placeholder}
          className="w-full bg-transparent border-none outline-none text-right text-white text-sm p-0 focus:ring-0 focus:outline-none"
          {...rest}
        />
      </div>

      {/* Persian text preview of the amount, digits and words. The slot
          always exists with a fixed height and never wraps, so typing an
          amount never changes the component's height or shifts the form
          layout; long words are clipped with an ellipsis and the full
          text stays available via the title tooltip. */}
      <p
        className="h-4 overflow-hidden whitespace-nowrap text-ellipsis text-[10px] leading-4 text-emerald-400/70 pr-1 text-right"
        dir="rtl"
        title={
          realAmount > 0
            ? `= ${fmt(realAmount)} ${label} (${numberToWords(realAmount)})`
            : undefined
        }
      >
        {realAmount > 0 && (
          <>
            ={" "}
            <span className="font-semibold text-emerald-400">
              {fmt(realAmount)} {label}
            </span>{" "}
            <span className="text-emerald-400/60">
              ({numberToWords(realAmount)})
            </span>
          </>
        )}
      </p>
    </div>
  );
};

export default PriceInput;
