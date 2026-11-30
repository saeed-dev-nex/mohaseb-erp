import React, { useEffect, useState } from "react";
import {
  accountingAPI,
  businessesAPI,
  type BalanceSheet,
  type FiscalYear,
  type IncomeStatement,
  type StatementSection,
} from "../services/api";
import { useBusiness } from "../lib/business";

const fmt = (n: number | string | null | undefined) =>
  new Intl.NumberFormat("fa-IR").format(Number(n) || 0);

const inp =
  "px-3 py-2.5 bg-slate-700/50 border border-slate-600/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/40 transition-all";

function SectionTable({ section }: { section: StatementSection }) {
  return (
    <div className="mb-4">
      <div className="flex items-center justify-between px-3 py-2 bg-slate-700/40 rounded-lg">
        <span className="text-sm font-semibold text-slate-200">
          {section.code} — {section.title}
        </span>
        <span className="text-sm font-semibold text-slate-100">
          {fmt(section.total)}
        </span>
      </div>
      <table className="w-full text-sm">
        <tbody>
          {section.rows.map((row, idx) => (
            <tr
              key={`${row.code}-${idx}`}
              className="border-b border-slate-700/30 last:border-0"
            >
              <td className="py-1.5 px-3 text-slate-500 w-20">{row.code}</td>
              <td className="py-1.5 px-3 text-slate-300">{row.title}</td>
              <td className="py-1.5 px-3 text-left text-slate-200">
                {fmt(row.amount)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function FinancialStatements() {
  const { current } = useBusiness();
  const [years, setYears] = useState<FiscalYear[]>([]);
  const [fiscalYear, setFiscalYear] = useState<number | undefined>(undefined);
  const [income, setIncome] = useState<IncomeStatement | null>(null);
  const [sheet, setSheet] = useState<BalanceSheet | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!current) return;
    businessesAPI
      .fiscalYears(current.id)
      .then(({ data }) => {
        setYears(data);
        const currentYear = data.find((y) => y.is_current) ?? data[0];
        if (currentYear) setFiscalYear(currentYear.id);
      })
      .catch(() => setYears([]));
  }, [current]);

  useEffect(() => {
    if (!current) return;
    setLoading(true);
    setError("");
    Promise.all([
      accountingAPI.incomeStatement(fiscalYear),
      accountingAPI.balanceSheet(fiscalYear),
    ])
      .then(([incomeRes, sheetRes]) => {
        setIncome(incomeRes.data);
        setSheet(sheetRes.data);
      })
      .catch(() => setError("خطا در دریافت صورت‌های مالی"))
      .finally(() => setLoading(false));
  }, [current, fiscalYear]);

  if (!current) {
    return (
      <p className="text-slate-500 text-sm text-center py-10">
        ابتدا یک کسب‌وکار انتخاب کنید
      </p>
    );
  }

  const profit = income?.net_profit ?? 0;

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <label className="text-xs text-slate-400">سال مالی</label>
        <select
          className={inp}
          value={fiscalYear ?? ""}
          onChange={(e) =>
            setFiscalYear(e.target.value ? Number(e.target.value) : undefined)
          }
        >
          {years.map((y) => (
            <option key={y.id} value={y.id}>
              {y.title}
              {y.is_closed ? " (بسته)" : ""}
            </option>
          ))}
        </select>
        {loading && (
          <span className="text-xs text-slate-500">در حال بارگذاری…</span>
        )}
      </div>

      {error && (
        <p className="text-sm text-red-400 bg-red-500/10 border border-red-500/30 rounded-xl px-4 py-3">
          {error}
        </p>
      )}

      {/* صورت سود و زیان */}
      <section className="bg-slate-800/50 border border-slate-700/50 rounded-2xl p-5">
        <h3 className="text-lg font-bold text-white mb-4">
          📑 صورت سود و زیان
        </h3>
        {income && (
          <>
            <h4 className="text-sm font-semibold text-emerald-400 mb-2">
              درآمدها
            </h4>
            {income.income_sections.length === 0 && (
              <p className="text-slate-500 text-sm mb-4">درآمدی ثبت نشده است</p>
            )}
            {income.income_sections.map((s) => (
              <SectionTable key={s.code} section={s} />
            ))}
            <h4 className="text-sm font-semibold text-amber-400 mb-2 mt-5">
              هزینه‌ها
            </h4>
            {income.expense_sections.length === 0 && (
              <p className="text-slate-500 text-sm mb-4">
                هزینه‌ای ثبت نشده است
              </p>
            )}
            {income.expense_sections.map((s) => (
              <SectionTable key={s.code} section={s} />
            ))}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-5">
              <div className="bg-slate-700/30 rounded-xl px-4 py-3">
                <div className="text-xs text-slate-400">جمع درآمدها</div>
                <div className="text-base font-bold text-emerald-400">
                  {fmt(income.total_income)}
                </div>
              </div>
              <div className="bg-slate-700/30 rounded-xl px-4 py-3">
                <div className="text-xs text-slate-400">جمع هزینه‌ها</div>
                <div className="text-base font-bold text-amber-400">
                  {fmt(income.total_expenses)}
                </div>
              </div>
              <div className="bg-slate-700/30 rounded-xl px-4 py-3">
                <div className="text-xs text-slate-400">سود (زیان) خالص</div>
                <div
                  className={`text-base font-bold ${profit >= 0 ? "text-emerald-400" : "text-red-400"}`}
                >
                  {fmt(profit)}
                </div>
              </div>
            </div>
          </>
        )}
      </section>

      {/* ترازنامه */}
      <section className="bg-slate-800/50 border border-slate-700/50 rounded-2xl p-5">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-bold text-white">⚖️ ترازنامه</h3>
          {sheet && (
            <span
              className={`text-xs px-3 py-1.5 rounded-full border ${
                sheet.is_balanced
                  ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-400"
                  : "bg-red-500/10 border-red-500/30 text-red-400"
              }`}
            >
              {sheet.is_balanced ? "✓ متوازن است" : "✗ متوازن نیست"}
            </span>
          )}
        </div>
        {sheet && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div>
              <h4 className="text-sm font-semibold text-blue-400 mb-2">
                دارایی‌ها
              </h4>
              {sheet.asset_sections.map((s) => (
                <SectionTable key={s.code} section={s} />
              ))}
              <div className="flex items-center justify-between px-3 py-2 bg-blue-500/10 border border-blue-500/30 rounded-lg">
                <span className="text-sm font-bold text-blue-300">
                  جمع دارایی‌ها
                </span>
                <span className="text-sm font-bold text-blue-200">
                  {fmt(sheet.total_assets)}
                </span>
              </div>
            </div>
            <div>
              <h4 className="text-sm font-semibold text-amber-400 mb-2">
                بدهی‌ها
              </h4>
              {sheet.liability_sections.length === 0 && (
                <p className="text-slate-500 text-sm mb-4">
                  بدهی‌ای ثبت نشده است
                </p>
              )}
              {sheet.liability_sections.map((s) => (
                <SectionTable key={s.code} section={s} />
              ))}
              <h4 className="text-sm font-semibold text-violet-400 mb-2 mt-5">
                حقوق مالکانه
              </h4>
              {sheet.equity_sections.map((s) => (
                <SectionTable key={s.code} section={s} />
              ))}
              <div className="flex items-center justify-between px-3 py-2 bg-violet-500/10 border border-violet-500/30 rounded-lg">
                <span className="text-sm font-bold text-violet-300">
                  جمع بدهی‌ها و حقوق مالکانه
                </span>
                <span className="text-sm font-bold text-violet-200">
                  {fmt(
                    Number(sheet.total_liabilities) +
                      Number(sheet.total_equity),
                  )}
                </span>
              </div>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
