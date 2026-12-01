import React, { useCallback, useEffect, useState } from "react";
import {
  employeeLoansAPI,
  payrollAPI,
  staffAPI,
  type EmployeeLoan,
  type EmploymentProfile,
  type PayrollPeriod,
  type Payslip,
} from "../services/api";
import MoneyInput from "../components/MoneyInput";
import { useBusiness } from "../lib/business";
import JalaliDatePicker from "../components/JalaliDatePicker";
import { Button, EmptyState, Spinner } from "../components/ui";
import { Section } from "../components/FormSection";

const fmt = (n: number | string | null | undefined) =>
  new Intl.NumberFormat("fa-IR").format(Number(n) || 0);

const inp =
  "w-full px-3 py-2.5 bg-slate-700/50 border border-slate-600/50 rounded-xl text-white text-sm placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500/40 transition-all";

const MONTHS = [
  "فروردین",
  "اردیبهشت",
  "خرداد",
  "تیر",
  "مرداد",
  "شهریور",
  "مهر",
  "آبان",
  "آذر",
  "دی",
  "بهمن",
  "اسفند",
];

type Tab = "employees" | "periods";
type StaffOption = { id: number; name: string; photo_url?: string };

const emptyProfileForm = {
  staff: "" as number | "",
  personnel_code: "",
  national_id: "",
  insurance_number: "",
  bank_iban: "",
  contract_type: "contract",
  hire_date: "",
  contract_end_date: "",
  father_name: "",
  birth_date: "",
  education: "",
  marital_status: "single",
  military_status: "na",
  job_title: "",
  department: "",
  address: "",
  emergency_name: "",
  emergency_phone: "",
  base_salary: "",
  housing_allowance: "",
  food_allowance: "",
  child_allowance_each: "",
  children_count: 0,
  is_insured: true,
};

const emptyLoanForm = {
  kind: "loan",
  title: "",
  total_amount: "",
  installment_amount: "",
  installments_count: 1,
  start_year: 1405,
  start_month: 1,
  note: "",
};

const PAYSLIP_PRINT_CSS = `
  @media print {
    @page { size: A5; margin: 10mm; }
    body * { visibility: hidden !important; }
    #payslip-print-area, #payslip-print-area * { visibility: visible !important; }
    #payslip-print-area {
      position: absolute; top: 0; left: 0; right: 0;
      background: white; color: #111; padding: 0;
      font-family: Vazirmatn, sans-serif;
    }
  }
`;

type PayslipModalProps = {
  slip: Payslip;
  period: PayrollPeriod;
  businessName: string;
  onClose: () => void;
};

const PayslipModal = ({
  slip,
  period,
  businessName,
  onClose,
}: PayslipModalProps) => {
  const earnings: [string, number][] = [
    ["حقوق پایه", slip.base_pay],
    ["حق مسکن", slip.housing],
    ["بن کارگری", slip.food],
    ["حق اولاد", slip.child],
    ["اضافه‌کاری", slip.overtime_pay],
    ["سایر مزایا", slip.other_additions],
  ];
  const deductions: [string, number][] = [
    ["بیمه سهم کارمند", slip.insurance_employee],
    ["مالیات", slip.tax],
    ...slip.loan_payments.map(
      (lp) =>
        [
          `قسط ${lp.loan_kind === "advance" ? "مساعده" : "وام"} — ${lp.loan_title}`,
          lp.amount,
        ] as [string, number],
    ),
    ["سایر کسورات", slip.other_deductions],
  ];
  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
      <style>{PAYSLIP_PRINT_CSS}</style>
      <div className="bg-slate-800 border border-slate-700/60 rounded-2xl shadow-2xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
        <div id="payslip-print-area" className="p-6">
          <div className="text-center border-b border-slate-600 print:border-slate-300 pb-3 mb-4">
            <p className="text-white print:text-black font-bold">
              فیش حقوقی — {businessName}
            </p>
            <p className="text-slate-400 print:text-slate-600 text-xs mt-1">
              {MONTHS[period.month - 1]} {fmt(period.year)} · {slip.staff_name}
              {slip.personnel_code
                ? ` · کد پرسنلی ${slip.personnel_code}`
                : ""}{" "}
              · کارکرد {fmt(slip.days_worked)} روز
              {Number(slip.unpaid_leave_days) > 0
                ? ` · مرخصی بدون حقوق ${fmt(slip.unpaid_leave_days)} روز`
                : ""}
              {Number(slip.overtime_hours) > 0
                ? ` · اضافه‌کاری ${fmt(slip.overtime_hours)} ساعت`
                : ""}
            </p>
          </div>
          <div className="grid grid-cols-2 gap-4 text-sm">
            <div>
              <p className="text-slate-300 print:text-black font-semibold mb-2">
                مزایا و دریافتی‌ها
              </p>
              {earnings.map(([label, value]) => (
                <div
                  key={label}
                  className="flex justify-between py-1 border-b border-slate-700/40 print:border-slate-200 text-slate-300 print:text-slate-700"
                >
                  <span>{label}</span>
                  <span>{fmt(value)}</span>
                </div>
              ))}
              <div className="flex justify-between py-1.5 font-bold text-white print:text-black">
                <span>جمع ناخالص</span>
                <span>{fmt(slip.gross)}</span>
              </div>
            </div>
            <div>
              <p className="text-slate-300 print:text-black font-semibold mb-2">
                کسورات
              </p>
              {deductions.map(([label, value]) => (
                <div
                  key={label}
                  className="flex justify-between py-1 border-b border-slate-700/40 print:border-slate-200 text-slate-300 print:text-slate-700"
                >
                  <span>{label}</span>
                  <span>{fmt(value)}</span>
                </div>
              ))}
              <div className="flex justify-between py-1.5 font-bold text-white print:text-black">
                <span>جمع کسورات</span>
                <span>{fmt(Number(slip.gross) - Number(slip.net))}</span>
              </div>
            </div>
          </div>
          <div className="flex justify-between items-center mt-4 px-4 py-3 rounded-xl bg-blue-600/15 border border-blue-500/30 print:bg-slate-100 print:border-slate-300">
            <span className="text-white print:text-black font-bold">
              خالص پرداختی
            </span>
            <span className="text-white print:text-black font-bold text-lg">
              {fmt(slip.net)} تومان
            </span>
          </div>
          <p className="text-[11px] text-slate-500 print:text-slate-500 mt-3">
            مبنای بیمه: {fmt(slip.insurance_base)} · بیمه سهم کارفرما (۲۳٪):{" "}
            {fmt(slip.insurance_employer)} · درآمد مشمول مالیات:{" "}
            {fmt(slip.taxable_income)}
          </p>
        </div>
        <div className="flex gap-3 justify-end p-4 border-t border-slate-700/50 print:hidden">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-xl border border-slate-600 text-slate-300 text-sm hover:bg-slate-700 transition-all"
          >
            بستن
          </button>
          <button
            onClick={() => window.print()}
            className="px-5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm transition-all"
          >
            🖨️ چاپ فیش
          </button>
        </div>
      </div>
    </div>
  );
};

export default function PayrollPage() {
  const { current } = useBusiness();
  const [tab, setTab] = useState<Tab>("periods");
  const [profiles, setProfiles] = useState<EmploymentProfile[]>([]);
  const [staffOptions, setStaffOptions] = useState<StaffOption[]>([]);
  const [periods, setPeriods] = useState<PayrollPeriod[]>([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");
  const [profileForm, setProfileForm] = useState(emptyProfileForm);
  const [editingProfile, setEditingProfile] =
    useState<EmploymentProfile | null>(null);
  const [loanProfile, setLoanProfile] = useState<EmploymentProfile | null>(
    null,
  );
  const [loans, setLoans] = useState<EmployeeLoan[]>([]);
  const [loanForm, setLoanForm] = useState(emptyLoanForm);
  const [slipDetail, setSlipDetail] = useState<Payslip | null>(null);
  const [periodForm, setPeriodForm] = useState({ year: 1405, month: 1 });
  const [selectedPeriod, setSelectedPeriod] = useState<PayrollPeriod | null>(
    null,
  );
  const [slips, setSlips] = useState<Payslip[]>([]);

  const load = useCallback(async () => {
    if (!current) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [profilesRes, periodsRes, staffRes] = await Promise.all([
        payrollAPI.profiles(),
        payrollAPI.periods(),
        staffAPI.list(),
      ]);
      setProfiles(profilesRes.data);
      const pdata = periodsRes.data as unknown as
        PayrollPeriod[] | { results: PayrollPeriod[] };
      setPeriods(Array.isArray(pdata) ? pdata : pdata.results);
      const sdata = staffRes.data as unknown as
        StaffOption[] | { results: StaffOption[] };
      setStaffOptions(Array.isArray(sdata) ? sdata : sdata.results);
    } catch {
      setMessage("خطا در دریافت اطلاعات حقوق");
    } finally {
      setLoading(false);
    }
  }, [current]);

  useEffect(() => {
    load();
  }, [load]);

  const loadSlips = async (period: PayrollPeriod) => {
    setSelectedPeriod(period);
    try {
      const res = await payrollAPI.payslips(period.id);
      setSlips(res.data);
    } catch {
      setMessage("خطا در دریافت فیش‌ها");
    }
  };

  const profilePayload = () => ({
    personnel_code: profileForm.personnel_code,
    national_id: profileForm.national_id,
    insurance_number: profileForm.insurance_number,
    bank_iban: profileForm.bank_iban,
    contract_type: profileForm.contract_type,
    hire_date: profileForm.hire_date || null,
    contract_end_date: profileForm.contract_end_date || null,
    father_name: profileForm.father_name,
    birth_date: profileForm.birth_date || null,
    education: profileForm.education,
    marital_status: profileForm.marital_status,
    military_status: profileForm.military_status,
    job_title: profileForm.job_title,
    department: profileForm.department,
    address: profileForm.address,
    emergency_name: profileForm.emergency_name,
    emergency_phone: profileForm.emergency_phone,
    base_salary: Number(profileForm.base_salary) || 0,
    housing_allowance: Number(profileForm.housing_allowance) || 0,
    food_allowance: Number(profileForm.food_allowance) || 0,
    child_allowance_each: Number(profileForm.child_allowance_each) || 0,
    children_count: profileForm.children_count,
    is_insured: profileForm.is_insured,
  });

  const createProfile = async () => {
    try {
      if (editingProfile) {
        await payrollAPI.updateProfile(editingProfile.id, profilePayload());
        setMessage("پروندهٔ استخدامی به‌روزرسانی شد.");
      } else {
        if (profileForm.staff === "") return;
        await payrollAPI.createProfile({
          staff: profileForm.staff,
          ...profilePayload(),
        });
        setMessage("پروندهٔ استخدامی ساخته شد.");
      }
      setProfileForm(emptyProfileForm);
      setEditingProfile(null);
      load();
    } catch {
      setMessage(
        editingProfile
          ? "خطا در به‌روزرسانی پرونده"
          : "خطا در ساخت پرونده (برای این شخص قبلاً پرونده ساخته شده؟)",
      );
    }
  };

  const startEditProfile = (p: EmploymentProfile) => {
    setEditingProfile(p);
    setProfileForm({
      staff: p.staff,
      personnel_code: p.personnel_code ?? "",
      national_id: p.national_id ?? "",
      insurance_number: p.insurance_number ?? "",
      bank_iban: p.bank_iban ?? "",
      contract_type: p.contract_type ?? "contract",
      hire_date: p.hire_date ?? "",
      contract_end_date: p.contract_end_date ?? "",
      father_name: p.father_name ?? "",
      birth_date: p.birth_date ?? "",
      education: p.education ?? "",
      marital_status: p.marital_status ?? "single",
      military_status: p.military_status ?? "na",
      job_title: p.job_title ?? "",
      department: p.department ?? "",
      address: p.address ?? "",
      emergency_name: p.emergency_name ?? "",
      emergency_phone: p.emergency_phone ?? "",
      base_salary: p.base_salary ? String(p.base_salary) : "",
      housing_allowance: p.housing_allowance ? String(p.housing_allowance) : "",
      food_allowance: p.food_allowance ? String(p.food_allowance) : "",
      child_allowance_each: p.child_allowance_each
        ? String(p.child_allowance_each)
        : "",
      children_count: p.children_count ?? 0,
      is_insured: p.is_insured,
    });
  };

  const uploadPhoto = async (staffId: number, file: File) => {
    try {
      await staffAPI.uploadPhoto(staffId, file);
      setMessage("عکس پرسنلی بارگذاری شد.");
      load();
    } catch {
      setMessage("خطا در بارگذاری عکس");
    }
  };

  const openLoans = async (p: EmploymentProfile) => {
    setLoanProfile(p);
    try {
      const res = await employeeLoansAPI.list({ profile: p.id });
      setLoans(res.data);
    } catch {
      setLoans([]);
    }
  };

  const createLoan = async () => {
    if (!loanProfile || !loanForm.title.trim()) return;
    try {
      await employeeLoansAPI.create({
        profile: loanProfile.id,
        kind: loanForm.kind,
        title: loanForm.title.trim(),
        total_amount: Number(loanForm.total_amount) || 0,
        installment_amount: Number(loanForm.installment_amount) || 0,
        installments_count: loanForm.installments_count,
        start_year: loanForm.start_year,
        start_month: loanForm.start_month,
        note: loanForm.note,
      });
      setLoanForm(emptyLoanForm);
      setMessage("وام/مساعده ثبت شد؛ قسط آن از فیش‌های بعدی کسر می‌شود.");
      openLoans(loanProfile);
    } catch {
      setMessage("خطا در ثبت وام/مساعده");
    }
  };

  const toggleLoan = async (loan: EmployeeLoan) => {
    await employeeLoansAPI.update(loan.id, { is_active: !loan.is_active });
    if (loanProfile) openLoans(loanProfile);
  };

  const deleteLoan = async (loan: EmployeeLoan) => {
    await employeeLoansAPI.delete(loan.id);
    if (loanProfile) openLoans(loanProfile);
  };

  const createPeriod = async () => {
    try {
      await payrollAPI.createPeriod(periodForm);
      setMessage("دوره ساخته شد؛ حالا فیش‌ها را تولید کنید.");
      load();
    } catch {
      setMessage("خطا در ساخت دوره (دورهٔ این ماه قبلاً ساخته شده؟)");
    }
  };

  const actOnPeriod = async (
    period: PayrollPeriod,
    kind: "generate" | "finalize" | "unfinalize" | "delete",
  ) => {
    try {
      if (kind === "generate") await payrollAPI.generate(period.id);
      if (kind === "finalize") await payrollAPI.finalize(period.id);
      if (kind === "unfinalize") await payrollAPI.unfinalize(period.id);
      if (kind === "delete") await payrollAPI.deletePeriod(period.id);
    } catch {
      setMessage("خطا در انجام عملیات روی دوره");
      return;
    }
    setMessage("انجام شد.");
    // The action already succeeded on the server; a failed refresh
    // must not rebrand it as a failure (it invites a duplicate retry
    // against, e.g., an already-finalized period).
    try {
      if (kind === "delete" && selectedPeriod?.id === period.id) {
        setSelectedPeriod(null);
        setSlips([]);
      }
      load();
      if (selectedPeriod?.id === period.id && kind !== "delete") {
        const fresh = (await payrollAPI.periods())
          .data as unknown as PayrollPeriod[];
        const updated = fresh.find((p) => p.id === period.id);
        if (updated) loadSlips(updated);
      }
    } catch {
      /* refresh best-effort */
    }
  };

  const patchSlip = async (slip: Payslip, field: string, value: string) => {
    try {
      const res = await payrollAPI.updatePayslip(slip.id, {
        [field]: field === "days_worked" ? Number(value) || 0 : value,
      });
      setSlips(slips.map((s) => (s.id === slip.id ? res.data : s)));
    } catch {
      setMessage("خطا در بازحساب فیش");
    }
  };

  const download = async (
    kind: "bank" | "insurance",
    period: PayrollPeriod,
  ) => {
    try {
      const res =
        kind === "bank"
          ? await payrollAPI.exportBank(period.id)
          : await payrollAPI.exportInsurance(period.id);
      const url = URL.createObjectURL(res.data as Blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${kind}-${period.year}-${String(period.month).padStart(2, "0")}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setMessage("خطا در دریافت خروجی");
    }
  };

  if (!current) {
    return (
      <EmptyState
        icon="💵"
        title="کسب‌وکاری انتخاب نشده است"
        description="برای کار با حقوق و دستمزد، ابتدا از نوبار یک کسب‌وکار انتخاب کنید."
      />
    );
  }
  if (loading) return <Spinner />;

  const editable = selectedPeriod?.status === "draft";

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold text-white">
          حقوق و دستمزد — {current.name}
        </h1>
        <div className="flex gap-2">
          {(
            [
              ["periods", "دوره‌ها و فیش‌ها"],
              ["employees", "پرونده‌های استخدامی"],
            ] as [Tab, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`px-4 py-2 rounded-xl text-sm transition-all ${
                tab === key
                  ? "bg-blue-600 text-white"
                  : "bg-slate-700/60 text-slate-300 hover:bg-slate-700"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {message && (
        <p
          className={`text-sm rounded-xl px-3 py-2 border ${
            message.startsWith("خطا")
              ? "text-rose-300 bg-rose-500/10 border-rose-500/20"
              : "text-emerald-300 bg-emerald-500/10 border-emerald-500/20"
          }`}
        >
          {message}
        </p>
      )}

      {tab === "employees" && (
        <Section title="پرونده‌های استخدامی" icon="🗂️">
          <div className="overflow-x-auto mb-5">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-slate-400 text-right border-b border-slate-700">
                  <th className="py-2 px-2">نام</th>
                  <th className="py-2 px-2">کد پرسنلی</th>
                  <th className="py-2 px-2">حقوق پایه</th>
                  <th className="py-2 px-2">مسکن</th>
                  <th className="py-2 px-2">بن</th>
                  <th className="py-2 px-2">اولاد (هر فرزند)</th>
                  <th className="py-2 px-2">فرزند</th>
                  <th className="py-2 px-2">بیمه</th>
                  <th className="py-2 px-2">عملیات</th>
                </tr>
              </thead>
              <tbody>
                {profiles.map((p) => (
                  <tr
                    key={p.id}
                    className="border-b border-slate-800 text-slate-200"
                  >
                    <td className="py-2 px-2">
                      <span className="flex items-center gap-2">
                        {(() => {
                          const photo = staffOptions.find(
                            (s) => s.id === p.staff,
                          )?.photo_url;
                          return photo ? (
                            <img
                              src={photo}
                              alt=""
                              className="w-8 h-8 rounded-full object-cover"
                            />
                          ) : (
                            <span className="w-8 h-8 rounded-full bg-slate-700 flex items-center justify-center text-xs">
                              👤
                            </span>
                          );
                        })()}
                        {p.staff_name}
                        {p.job_title && (
                          <span className="text-[11px] text-slate-500">
                            {p.job_title}
                            {p.department ? ` — ${p.department}` : ""}
                          </span>
                        )}
                      </span>
                    </td>
                    <td className="py-2 px-2">{p.personnel_code || "—"}</td>
                    <td className="py-2 px-2">{fmt(p.base_salary)}</td>
                    <td className="py-2 px-2">{fmt(p.housing_allowance)}</td>
                    <td className="py-2 px-2">{fmt(p.food_allowance)}</td>
                    <td className="py-2 px-2">{fmt(p.child_allowance_each)}</td>
                    <td className="py-2 px-2">{fmt(p.children_count)}</td>
                    <td className="py-2 px-2">
                      {p.is_insured ? "مشمول" : "—"}
                    </td>
                    <td className="py-2 px-2">
                      <span className="flex gap-2 text-xs">
                        <button
                          type="button"
                          className="text-blue-300 hover:text-blue-200"
                          onClick={() => startEditProfile(p)}
                        >
                          ویرایش پرونده
                        </button>
                        <button
                          type="button"
                          className="text-amber-300 hover:text-amber-200"
                          onClick={() => openLoans(p)}
                        >
                          وام و مساعده
                        </button>
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="grid sm:grid-cols-3 gap-2">
            <select
              className={inp}
              value={profileForm.staff}
              disabled={Boolean(editingProfile)}
              onChange={(e) =>
                setProfileForm({
                  ...profileForm,
                  staff: e.target.value ? Number(e.target.value) : "",
                })
              }
            >
              <option value="">انتخاب شخص (از پرسنل)…</option>
              {staffOptions.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
            <input
              className={inp}
              placeholder="کد پرسنلی"
              value={profileForm.personnel_code}
              onChange={(e) =>
                setProfileForm({
                  ...profileForm,
                  personnel_code: e.target.value,
                })
              }
            />
            <input
              className={inp}
              placeholder="کد ملی"
              value={profileForm.national_id}
              onChange={(e) =>
                setProfileForm({ ...profileForm, national_id: e.target.value })
              }
            />
            <input
              className={inp}
              placeholder="شماره بیمه"
              value={profileForm.insurance_number}
              onChange={(e) =>
                setProfileForm({
                  ...profileForm,
                  insurance_number: e.target.value,
                })
              }
            />
            <input
              className={inp}
              placeholder="شماره شبا"
              value={profileForm.bank_iban}
              onChange={(e) =>
                setProfileForm({ ...profileForm, bank_iban: e.target.value })
              }
            />
            <MoneyInput
              value={Number(profileForm.base_salary) || 0}
              onChange={(v) =>
                setProfileForm({
                  ...profileForm,
                  base_salary: v ? String(v) : "",
                })
              }
              placeholder="حقوق پایه ماهانه"
            />
            <MoneyInput
              value={Number(profileForm.housing_allowance) || 0}
              onChange={(v) =>
                setProfileForm({
                  ...profileForm,
                  housing_allowance: v ? String(v) : "",
                })
              }
              placeholder="حق مسکن"
            />
            <MoneyInput
              value={Number(profileForm.food_allowance) || 0}
              onChange={(v) =>
                setProfileForm({
                  ...profileForm,
                  food_allowance: v ? String(v) : "",
                })
              }
              placeholder="بن کارگری"
            />
            <MoneyInput
              value={Number(profileForm.child_allowance_each) || 0}
              onChange={(v) =>
                setProfileForm({
                  ...profileForm,
                  child_allowance_each: v ? String(v) : "",
                })
              }
              placeholder="حق اولاد هر فرزند"
            />
            <input
              className={inp}
              type="number"
              min={0}
              placeholder="تعداد فرزند"
              value={profileForm.children_count}
              onChange={(e) =>
                setProfileForm({
                  ...profileForm,
                  children_count: Number(e.target.value) || 0,
                })
              }
            />
            <label className="flex items-center gap-2 text-sm text-slate-300 px-1">
              <input
                type="checkbox"
                checked={profileForm.is_insured}
                onChange={(e) =>
                  setProfileForm({
                    ...profileForm,
                    is_insured: e.target.checked,
                  })
                }
              />
              مشمول بیمه
            </label>
            <Button type="button" variant="primary" onClick={createProfile}>
              {editingProfile ? "ذخیرهٔ تغییرات پرونده" : "ساخت پرونده"}
            </Button>
            {editingProfile && (
              <Button
                type="button"
                onClick={() => {
                  setEditingProfile(null);
                  setProfileForm(emptyProfileForm);
                }}
              >
                انصراف ویرایش
              </Button>
            )}
          </div>

          {/* Detailed employment file */}
          <div className="grid sm:grid-cols-3 gap-2 mt-2">
            <input
              className={inp}
              placeholder="نام پدر"
              value={profileForm.father_name}
              onChange={(e) =>
                setProfileForm({ ...profileForm, father_name: e.target.value })
              }
            />
            <input
              className={inp}
              placeholder="تحصیلات"
              value={profileForm.education}
              onChange={(e) =>
                setProfileForm({ ...profileForm, education: e.target.value })
              }
            />
            <input
              className={inp}
              placeholder="عنوان شغلی"
              value={profileForm.job_title}
              onChange={(e) =>
                setProfileForm({ ...profileForm, job_title: e.target.value })
              }
            />
            <input
              className={inp}
              placeholder="واحد / دپارتمان"
              value={profileForm.department}
              onChange={(e) =>
                setProfileForm({ ...profileForm, department: e.target.value })
              }
            />
            <select
              className={inp}
              value={profileForm.contract_type}
              onChange={(e) =>
                setProfileForm({
                  ...profileForm,
                  contract_type: e.target.value,
                })
              }
            >
              <option value="official">قرارداد رسمی</option>
              <option value="contract">قراردادی</option>
              <option value="daily">روزمزد</option>
            </select>
            <select
              className={inp}
              value={profileForm.marital_status}
              onChange={(e) =>
                setProfileForm({
                  ...profileForm,
                  marital_status: e.target.value,
                })
              }
            >
              <option value="single">مجرد</option>
              <option value="married">متأهل</option>
            </select>
            <select
              className={inp}
              value={profileForm.military_status}
              onChange={(e) =>
                setProfileForm({
                  ...profileForm,
                  military_status: e.target.value,
                })
              }
            >
              <option value="completed">نظام وظیفه: پایان خدمت</option>
              <option value="exempt">نظام وظیفه: معاف</option>
              <option value="student">نظام وظیفه: دانشجو / مشمول</option>
              <option value="na">نظام وظیفه: نامشمول</option>
            </select>
            <label className="block">
              <span className="text-[11px] text-slate-500 block mb-1">
                تاریخ تولد
              </span>
              <JalaliDatePicker
                value={profileForm.birth_date}
                onChange={(v) =>
                  setProfileForm({ ...profileForm, birth_date: v })
                }
              />
            </label>
            <label className="block">
              <span className="text-[11px] text-slate-500 block mb-1">
                تاریخ استخدام
              </span>
              <JalaliDatePicker
                value={profileForm.hire_date}
                onChange={(v) =>
                  setProfileForm({ ...profileForm, hire_date: v })
                }
              />
            </label>
            <label className="block">
              <span className="text-[11px] text-slate-500 block mb-1">
                پایان قرارداد
              </span>
              <JalaliDatePicker
                value={profileForm.contract_end_date}
                onChange={(v) =>
                  setProfileForm({ ...profileForm, contract_end_date: v })
                }
              />
            </label>
            <input
              className={inp}
              placeholder="تماس اضطراری — نام"
              value={profileForm.emergency_name}
              onChange={(e) =>
                setProfileForm({
                  ...profileForm,
                  emergency_name: e.target.value,
                })
              }
            />
            <input
              className={inp}
              placeholder="تماس اضطراری — تلفن"
              value={profileForm.emergency_phone}
              onChange={(e) =>
                setProfileForm({
                  ...profileForm,
                  emergency_phone: e.target.value,
                })
              }
            />
            <input
              className={inp}
              placeholder="نشانی"
              value={profileForm.address}
              onChange={(e) =>
                setProfileForm({ ...profileForm, address: e.target.value })
              }
            />
          </div>
          {editingProfile && (
            <label className="flex items-center gap-3 mt-3 text-sm text-slate-300">
              <span>عکس پرسنلی:</span>
              <input
                type="file"
                accept="image/*"
                className="text-xs"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) uploadPhoto(editingProfile.staff, file);
                }}
              />
            </label>
          )}
          <p className="text-xs text-slate-500 mt-3">
            شخص را می‌توانید از صفحهٔ «پرسنل» یا تب «پرسنل و پرونده‌ها» در صفحهٔ
            «منابع انسانی» بسازید. نرخ‌های بیمه (۷٪/۲۳٪) و پلکان مالیات از
            تنظیمات حقوق خوانده می‌شوند (پیش‌فرض پلکان ۱۴۰۴).
          </p>
        </Section>
      )}

      {tab === "employees" && loanProfile && (
        <Section title={`وام و مساعده — ${loanProfile.staff_name}`} icon="🏦">
          {loans.length === 0 ? (
            <p className="text-sm text-slate-400 mb-4">
              برای این شخص وام یا مساعده‌ای ثبت نشده است.
            </p>
          ) : (
            <div className="overflow-x-auto mb-4">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-slate-400 text-right border-b border-slate-700">
                    <th className="py-2 px-2">عنوان</th>
                    <th className="py-2 px-2">نوع</th>
                    <th className="py-2 px-2">مبلغ کل</th>
                    <th className="py-2 px-2">قسط ماهانه</th>
                    <th className="py-2 px-2">شروع کسر</th>
                    <th className="py-2 px-2">پرداخت‌شده</th>
                    <th className="py-2 px-2">مانده</th>
                    <th className="py-2 px-2">وضعیت</th>
                    <th className="py-2 px-2">عملیات</th>
                  </tr>
                </thead>
                <tbody>
                  {loans.map((loan) => (
                    <tr
                      key={loan.id}
                      className="border-b border-slate-800 text-slate-200"
                    >
                      <td className="py-2 px-2">{loan.title}</td>
                      <td className="py-2 px-2">{loan.kind_display}</td>
                      <td className="py-2 px-2">{fmt(loan.total_amount)}</td>
                      <td className="py-2 px-2">
                        {fmt(loan.installment_amount)} ×{" "}
                        {fmt(loan.installments_count)}
                      </td>
                      <td className="py-2 px-2">
                        {MONTHS[loan.start_month - 1]} {fmt(loan.start_year)}
                      </td>
                      <td className="py-2 px-2">
                        {fmt(loan.paid_amount)} ({fmt(loan.paid_installments)}{" "}
                        قسط)
                      </td>
                      <td className="py-2 px-2">
                        {fmt(loan.remaining_amount)}
                      </td>
                      <td className="py-2 px-2">
                        {loan.is_active ? "فعال" : "متوقف"}
                      </td>
                      <td className="py-2 px-2">
                        <span className="flex gap-2 text-xs">
                          <button
                            type="button"
                            className="text-amber-300"
                            onClick={() => toggleLoan(loan)}
                          >
                            {loan.is_active ? "توقف کسر" : "ادامهٔ کسر"}
                          </button>
                          <button
                            type="button"
                            className="text-rose-300"
                            onClick={() => deleteLoan(loan)}
                          >
                            حذف
                          </button>
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="grid sm:grid-cols-3 gap-2">
            <select
              className={inp}
              value={loanForm.kind}
              onChange={(e) =>
                setLoanForm({ ...loanForm, kind: e.target.value })
              }
            >
              <option value="loan">وام</option>
              <option value="advance">مساعده</option>
            </select>
            <input
              className={inp}
              placeholder="عنوان *"
              value={loanForm.title}
              onChange={(e) =>
                setLoanForm({ ...loanForm, title: e.target.value })
              }
            />
            <MoneyInput
              value={Number(loanForm.total_amount) || 0}
              onChange={(v) =>
                setLoanForm({
                  ...loanForm,
                  total_amount: v ? String(v) : "",
                })
              }
              placeholder="مبلغ کل"
            />
            <MoneyInput
              value={Number(loanForm.installment_amount) || 0}
              onChange={(v) =>
                setLoanForm({
                  ...loanForm,
                  installment_amount: v ? String(v) : "",
                })
              }
              placeholder="مبلغ هر قسط"
            />
            <input
              className={inp}
              type="number"
              min={1}
              placeholder="تعداد اقساط"
              value={loanForm.installments_count}
              onChange={(e) =>
                setLoanForm({
                  ...loanForm,
                  installments_count: Number(e.target.value) || 1,
                })
              }
            />
            <div className="flex gap-2">
              <input
                className={inp}
                type="number"
                placeholder="سال شروع"
                value={loanForm.start_year}
                onChange={(e) =>
                  setLoanForm({
                    ...loanForm,
                    start_year: Number(e.target.value) || 1405,
                  })
                }
              />
              <select
                className={inp}
                value={loanForm.start_month}
                onChange={(e) =>
                  setLoanForm({
                    ...loanForm,
                    start_month: Number(e.target.value),
                  })
                }
              >
                {MONTHS.map((m, i) => (
                  <option key={m} value={i + 1}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="flex gap-2 mt-3">
            <Button type="button" variant="primary" onClick={createLoan}>
              ثبت وام/مساعده
            </Button>
            <Button type="button" onClick={() => setLoanProfile(null)}>
              بستن
            </Button>
          </div>
          <p className="text-xs text-slate-500 mt-3">
            قسط از فیش دورهٔ شروع به بعد به‌صورت خودکار کسر می‌شود و قسط آخر
            به‌اندازهٔ ماندهٔ بدهی است.
          </p>
        </Section>
      )}

      {tab === "periods" && (
        <div className="space-y-5">
          <Section title="دوره‌های حقوق" icon="💵">
            <div className="flex flex-wrap gap-2 items-end mb-4">
              <input
                className={`${inp} w-28`}
                type="number"
                value={periodForm.year}
                onChange={(e) =>
                  setPeriodForm({
                    ...periodForm,
                    year: Number(e.target.value) || 1405,
                  })
                }
              />
              <select
                className={`${inp} w-36`}
                value={periodForm.month}
                onChange={(e) =>
                  setPeriodForm({
                    ...periodForm,
                    month: Number(e.target.value),
                  })
                }
              >
                {MONTHS.map((name, i) => (
                  <option key={i + 1} value={i + 1}>
                    {name}
                  </option>
                ))}
              </select>
              <Button type="button" variant="primary" onClick={createPeriod}>
                ساخت دوره
              </Button>
            </div>
            <div className="space-y-2">
              {periods.map((period) => (
                <div
                  key={period.id}
                  className={`flex flex-wrap items-center gap-3 rounded-xl border px-4 py-3 text-sm cursor-pointer transition-all ${
                    selectedPeriod?.id === period.id
                      ? "border-blue-500/50 bg-blue-500/10"
                      : "border-slate-700/60 bg-slate-800/40 hover:bg-slate-800"
                  }`}
                  onClick={() => loadSlips(period)}
                >
                  <span className="text-white font-bold">
                    {MONTHS[period.month - 1]} {fmt(period.year)}
                  </span>
                  <span
                    className={
                      period.status === "finalized"
                        ? "text-emerald-300"
                        : "text-amber-300"
                    }
                  >
                    {period.status_display}
                  </span>
                  <span className="text-slate-400">
                    {fmt(period.payslip_count)} فیش
                  </span>
                  <span className="text-slate-300">
                    ناخالص: {fmt(period.totals.gross)}
                  </span>
                  <span className="text-slate-300">
                    خالص: {fmt(period.totals.net)}
                  </span>
                  <span
                    className="flex gap-2 text-xs mr-auto"
                    onClick={(e) => e.stopPropagation()}
                  >
                    {period.status === "draft" && (
                      <>
                        <button
                          type="button"
                          className="text-blue-300"
                          onClick={() => actOnPeriod(period, "generate")}
                        >
                          تولید/بازحساب فیش‌ها
                        </button>
                        <button
                          type="button"
                          className="text-emerald-300"
                          onClick={() => actOnPeriod(period, "finalize")}
                        >
                          نهایی‌کردن + سند
                        </button>
                        <button
                          type="button"
                          className="text-rose-300"
                          onClick={() => actOnPeriod(period, "delete")}
                        >
                          حذف
                        </button>
                      </>
                    )}
                    {period.status === "finalized" && (
                      <button
                        type="button"
                        className="text-amber-300"
                        onClick={() => actOnPeriod(period, "unfinalize")}
                      >
                        برگرداندن به پیش‌نویس
                      </button>
                    )}
                    <button
                      type="button"
                      className="text-slate-300"
                      onClick={() => download("bank", period)}
                    >
                      خروجی بانک
                    </button>
                    <button
                      type="button"
                      className="text-slate-300"
                      onClick={() => download("insurance", period)}
                    >
                      خروجی بیمه
                    </button>
                  </span>
                </div>
              ))}
            </div>
          </Section>

          {selectedPeriod && (
            <Section
              title={`فیش‌های ${MONTHS[selectedPeriod.month - 1]} ${fmt(selectedPeriod.year)}`}
              icon="🧾"
            >
              {slips.length === 0 ? (
                <EmptyState
                  icon="🧾"
                  title="فیشی تولید نشده است"
                  description="از دکمهٔ «تولید/بازحساب فیش‌ها» استفاده کنید."
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-slate-400 text-right border-b border-slate-700">
                        <th className="py-2 px-2">نام</th>
                        <th className="py-2 px-2">روز کارکرد</th>
                        <th className="py-2 px-2">اضافه‌کاری (ساعت)</th>
                        <th className="py-2 px-2">سایر کسورات</th>
                        <th className="py-2 px-2">قسط وام</th>
                        <th className="py-2 px-2">ناخالص</th>
                        <th className="py-2 px-2">بیمه کارمند</th>
                        <th className="py-2 px-2">مالیات</th>
                        <th className="py-2 px-2">خالص</th>
                        <th className="py-2 px-2">فیش</th>
                      </tr>
                    </thead>
                    <tbody>
                      {slips.map((slip) => (
                        <tr
                          key={slip.id}
                          className="border-b border-slate-800 text-slate-200"
                        >
                          <td className="py-2 px-2">{slip.staff_name}</td>
                          <td className="py-2 px-2">
                            <input
                              className="w-16 bg-slate-700/50 border border-slate-600/50 rounded-lg px-2 py-1 text-white disabled:opacity-50"
                              type="number"
                              min={0}
                              max={31}
                              disabled={!editable}
                              defaultValue={slip.days_worked}
                              onBlur={(e) =>
                                patchSlip(slip, "days_worked", e.target.value)
                              }
                            />
                            {Number(slip.unpaid_leave_days) > 0 && (
                              <span className="block text-[11px] text-amber-300 mt-1">
                                شامل {fmt(slip.unpaid_leave_days)} روز مرخصی
                                بدون حقوق
                              </span>
                            )}
                          </td>
                          <td className="py-2 px-2">
                            <input
                              className="w-20 bg-slate-700/50 border border-slate-600/50 rounded-lg px-2 py-1 text-white disabled:opacity-50"
                              type="number"
                              min={0}
                              step="0.5"
                              disabled={!editable}
                              defaultValue={Number(slip.overtime_hours)}
                              onBlur={(e) =>
                                patchSlip(
                                  slip,
                                  "overtime_hours",
                                  e.target.value,
                                )
                              }
                            />
                          </td>
                          <td className="py-2 px-2">
                            <MoneyInput
                              compact
                              commitOnBlur
                              disabled={!editable}
                              value={Number(slip.other_deductions)}
                              onChange={(v) =>
                                patchSlip(slip, "other_deductions", String(v))
                              }
                              className="w-28 bg-slate-700/50 border border-slate-600/50 rounded-lg px-2 py-1 text-white text-left disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-blue-500/40"
                            />
                          </td>
                          <td className="py-2 px-2">
                            {Number(slip.loan_deduction) > 0
                              ? fmt(slip.loan_deduction)
                              : "—"}
                          </td>
                          <td className="py-2 px-2">{fmt(slip.gross)}</td>
                          <td className="py-2 px-2">
                            {fmt(slip.insurance_employee)}
                          </td>
                          <td className="py-2 px-2">{fmt(slip.tax)}</td>
                          <td className="py-2 px-2 font-bold text-white">
                            {fmt(slip.net)}
                          </td>
                          <td className="py-2 px-2">
                            <button
                              type="button"
                              className="text-xs text-blue-300 hover:text-blue-200"
                              onClick={() => setSlipDetail(slip)}
                            >
                              مشاهده و چاپ
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <p className="text-xs text-slate-500 mt-3">
                بیمه: سهم کارمند ۷٪ و کارفرما ۲۳٪ از مبنای بیمه (پایه + مسکن +
                بن + اضافه‌کاری). مالیات پلکانی پس از کسر حق اولاد و معافیت
                ماهانه محاسبه می‌شود. با نهایی‌کردن دوره، سند هزینهٔ حقوق در
                حسابداری ثبت می‌شود.
              </p>
            </Section>
          )}
        </div>
      )}

      {slipDetail && selectedPeriod && (
        <PayslipModal
          slip={slipDetail}
          period={selectedPeriod}
          businessName={current?.name ?? ""}
          onClose={() => setSlipDetail(null)}
        />
      )}
    </div>
  );
}
