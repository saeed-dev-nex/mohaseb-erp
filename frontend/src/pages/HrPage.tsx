import React, { useCallback, useEffect, useState } from "react";
import {
  hrAPI,
  payrollAPI,
  staffAPI,
  type AttendanceRecord,
  type EmploymentProfile,
  type LeaveRequest,
  type WorkShift,
} from "../services/api";
import { useBusiness } from "../lib/business";
import JalaliDatePicker from "../components/JalaliDatePicker";
import { toJalali } from "../utils/persian";
import { Button, EmptyState, Spinner } from "../components/ui";

const fmt = (n: number | string | null | undefined) =>
  new Intl.NumberFormat("fa-IR").format(Number(n) || 0);

const inp =
  "w-full px-3 py-2.5 bg-slate-700/50 border border-slate-600/50 rounded-xl text-white text-sm placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500/40 transition-all";

const errText = (err: unknown, fallback: string) => {
  const data = (err as { response?: { data?: unknown } })?.response?.data;
  if (typeof data === "string" && data) return data;
  if (data && typeof data === "object") {
    const first = Object.values(data as Record<string, unknown>)[0];
    if (Array.isArray(first) && first[0]) return String(first[0]);
    if (typeof first === "string") return first;
  }
  return fallback;
};

const workedLabel = (minutes: number | null) => {
  if (minutes === null || minutes === undefined) return "—";
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return `${fmt(h)} ساعت و ${fmt(m)} دقیقه`;
};

type StaffLite = {
  id: number;
  name: string;
  phone: string;
  specialty: string;
  commission_rate: number;
  is_active: boolean;
};

const emptyPersonForm = {
  name: "",
  phone: "",
  specialty: "",
  commission_rate: "",
  personnel_code: "",
  national_id: "",
  insurance_number: "",
  bank_iban: "",
  contract_type: "contract",
  hire_date: "",
  base_salary: "",
  housing_allowance: "",
  food_allowance: "",
  child_allowance_each: "",
  children_count: 0,
  is_insured: true,
};

export default function HrPage() {
  const { current } = useBusiness();
  const [tab, setTab] = useState<
    "personnel" | "leave" | "attendance" | "shifts"
  >("personnel");
  const [allStaff, setAllStaff] = useState<StaffLite[]>([]);
  const [personForm, setPersonForm] = useState(emptyPersonForm);
  const [editingProfile, setEditingProfile] =
    useState<EmploymentProfile | null>(null);
  const [profileFor, setProfileFor] = useState<StaffLite | null>(null);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");
  const [profiles, setProfiles] = useState<EmploymentProfile[]>([]);
  const [shifts, setShifts] = useState<WorkShift[]>([]);
  const [leaves, setLeaves] = useState<LeaveRequest[]>([]);
  const [attendance, setAttendance] = useState<AttendanceRecord[]>([]);

  const [leaveForm, setLeaveForm] = useState({
    staff: "" as number | "",
    leave_type: "annual",
    start_date: "",
    end_date: "",
    reason: "",
  });
  const [attForm, setAttForm] = useState({
    staff: "" as number | "",
    date: "",
    check_in: "",
    check_out: "",
    shift: "" as number | "",
    note: "",
  });
  const [shiftForm, setShiftForm] = useState({
    name: "",
    start_time: "08:00",
    end_time: "16:00",
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [profRes, shiftRes, leaveRes, attRes, staffRes] = await Promise.all(
        [
          payrollAPI.profiles(),
          hrAPI.shifts(),
          hrAPI.leaveRequests(),
          hrAPI.attendance(),
          staffAPI.list(),
        ],
      );
      setProfiles(profRes.data);
      const sdata = staffRes.data as unknown as
        StaffLite[] | { results: StaffLite[] };
      setAllStaff(Array.isArray(sdata) ? sdata : (sdata.results ?? []));
      setShifts(shiftRes.data);
      setLeaves(leaveRes.data.results ?? []);
      setAttendance(attRes.data.results ?? []);
    } catch {
      setMessage("خطا در بارگذاری منابع انسانی");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (current) load();
  }, [current, load]);

  const profilePayload = () => ({
    personnel_code: personForm.personnel_code,
    national_id: personForm.national_id,
    insurance_number: personForm.insurance_number,
    bank_iban: personForm.bank_iban,
    contract_type: personForm.contract_type,
    hire_date: personForm.hire_date || null,
    base_salary: Number(personForm.base_salary) || 0,
    housing_allowance: Number(personForm.housing_allowance) || 0,
    food_allowance: Number(personForm.food_allowance) || 0,
    child_allowance_each: Number(personForm.child_allowance_each) || 0,
    children_count: personForm.children_count,
    is_insured: personForm.is_insured,
  });

  const resetPersonForm = () => {
    setPersonForm(emptyPersonForm);
    setEditingProfile(null);
    setProfileFor(null);
  };

  const submitPerson = async () => {
    try {
      if (editingProfile) {
        await staffAPI.update(editingProfile.staff, {
          name: personForm.name,
          phone: personForm.phone,
          specialty: personForm.specialty,
          commission_rate: Number(personForm.commission_rate) || 0,
        });
        await payrollAPI.updateProfile(editingProfile.id, profilePayload());
        setMessage("پروندهٔ پرسنل به‌روزرسانی شد.");
      } else if (profileFor) {
        await payrollAPI.createProfile({
          staff: profileFor.id,
          ...profilePayload(),
        });
        setMessage(`پروندهٔ استخدامی «${profileFor.name}» ساخته شد.`);
      } else {
        if (!personForm.name.trim())
          return setMessage("نام پرسنل را وارد کنید.");
        const { data: created } = await staffAPI.create({
          name: personForm.name.trim(),
          phone: personForm.phone,
          specialty: personForm.specialty,
          commission_rate: Number(personForm.commission_rate) || 0,
        });
        const staffId = (created as { id: number }).id;
        await payrollAPI.createProfile({
          staff: staffId,
          ...profilePayload(),
        });
        setMessage(
          `پرسنل «${personForm.name.trim()}» به این کسب‌وکار اضافه شد.`,
        );
      }
      resetPersonForm();
      load();
    } catch (err) {
      setMessage(errText(err, "خطا در ذخیرهٔ پرسنل"));
    }
  };

  const startEditProfile = (profile: EmploymentProfile) => {
    const staff = allStaff.find((s) => s.id === profile.staff);
    setEditingProfile(profile);
    setProfileFor(null);
    setPersonForm({
      name: profile.staff_name,
      phone: staff?.phone ?? "",
      specialty: staff?.specialty ?? "",
      commission_rate: staff ? String(staff.commission_rate ?? "") : "",
      personnel_code: profile.personnel_code ?? "",
      national_id: profile.national_id ?? "",
      insurance_number: profile.insurance_number ?? "",
      bank_iban: profile.bank_iban ?? "",
      contract_type: profile.contract_type ?? "contract",
      hire_date: profile.hire_date ?? "",
      base_salary: profile.base_salary ? String(profile.base_salary) : "",
      housing_allowance: profile.housing_allowance
        ? String(profile.housing_allowance)
        : "",
      food_allowance: profile.food_allowance
        ? String(profile.food_allowance)
        : "",
      child_allowance_each: profile.child_allowance_each
        ? String(profile.child_allowance_each)
        : "",
      children_count: profile.children_count ?? 0,
      is_insured: profile.is_insured,
    });
    setTab("personnel");
  };

  const startProfileFor = (staff: StaffLite) => {
    setProfileFor(staff);
    setEditingProfile(null);
    setPersonForm({ ...emptyPersonForm, name: staff.name });
    setTab("personnel");
  };

  const toggleProfileActive = async (profile: EmploymentProfile) => {
    try {
      await payrollAPI.updateProfile(profile.id, {
        is_active: !profile.is_active,
      });
      load();
    } catch (err) {
      setMessage(errText(err, "خطا در تغییر وضعیت پرونده"));
    }
  };

  const profilelessStaff = allStaff.filter(
    (s) => s.is_active && !profiles.some((p) => p.staff === s.id),
  );

  const staffOptions = (
    <>
      <option value="">انتخاب پرسنل…</option>
      {profiles.map((p) => (
        <option key={p.id} value={p.staff}>
          {p.staff_name}
        </option>
      ))}
    </>
  );

  const approvedAnnualByStaff = leaves
    .filter((l) => l.status === "approved" && l.leave_type === "annual")
    .reduce<Record<string, number>>((acc, l) => {
      acc[l.staff_name] = (acc[l.staff_name] ?? 0) + l.days;
      return acc;
    }, {});

  const createLeave = async () => {
    if (!leaveForm.staff) return setMessage("پرسنل را انتخاب کنید.");
    if (!leaveForm.start_date || !leaveForm.end_date)
      return setMessage("بازهٔ مرخصی را مشخص کنید.");
    try {
      await hrAPI.createLeave({
        staff: leaveForm.staff,
        leave_type: leaveForm.leave_type,
        start_date: leaveForm.start_date,
        end_date: leaveForm.end_date,
        reason: leaveForm.reason,
      });
      setMessage("درخواست مرخصی ثبت شد.");
      load();
    } catch (err) {
      setMessage(errText(err, "خطا در ثبت مرخصی"));
    }
  };

  const createAttendance = async () => {
    if (!attForm.staff) return setMessage("پرسنل را انتخاب کنید.");
    if (!attForm.date) return setMessage("تاریخ را مشخص کنید.");
    try {
      await hrAPI.createAttendance({
        staff: attForm.staff,
        date: attForm.date,
        check_in: attForm.check_in || null,
        check_out: attForm.check_out || null,
        shift: attForm.shift || null,
        note: attForm.note,
      });
      setMessage("رکورد حضور ثبت شد.");
      load();
    } catch (err) {
      setMessage(errText(err, "خطا در ثبت حضور"));
    }
  };

  const createShift = async () => {
    if (!shiftForm.name.trim()) return setMessage("نام شیفت را بنویسید.");
    try {
      await hrAPI.createShift(shiftForm);
      setMessage("شیفت ثبت شد.");
      setShiftForm({ name: "", start_time: "08:00", end_time: "16:00" });
      load();
    } catch (err) {
      setMessage(errText(err, "خطا در ثبت شیفت"));
    }
  };

  if (loading)
    return (
      <div className="flex justify-center py-16">
        <Spinner />
      </div>
    );

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold text-white">🧑‍💼 منابع انسانی</h1>
        <div className="flex gap-2">
          {(
            [
              { key: "personnel", label: "پرسنل و پرونده‌ها" },
              { key: "leave", label: "مرخصی‌ها" },
              { key: "attendance", label: "حضور و غیاب" },
              { key: "shifts", label: "شیفت‌ها" },
            ] as const
          ).map((t) => (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={`px-4 py-2 rounded-xl text-sm transition-all ${
                tab === t.key
                  ? "bg-blue-600 text-white"
                  : "bg-slate-700/60 text-slate-300 hover:bg-slate-700"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {message && (
        <div className="px-4 py-3 rounded-xl bg-slate-700/60 border border-slate-600/50 text-sm text-slate-200">
          {message}
        </div>
      )}

      {profiles.length === 0 && tab !== "personnel" && (
        <div className="px-4 py-3 rounded-xl bg-amber-500/10 border border-amber-500/40 text-sm text-amber-200">
          برای پرسنل این کسب‌وکار هنوز پروندهٔ استخدامی ثبت نشده است؛ از تب
          «پرسنل و پرونده‌ها» پرسنل را به همین کسب‌وکار اضافه کنید تا در فهرست
          انتخاب بیاید.
        </div>
      )}

      {tab === "personnel" && (
        <>
          <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4">
            <h2 className="text-sm font-semibold text-white mb-3">
              {editingProfile
                ? `ویرایش پروندهٔ «${editingProfile.staff_name}»`
                : profileFor
                  ? `ساخت پرونده برای «${profileFor.name}»`
                  : "افزودن پرسنل به این کسب‌وکار"}
            </h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <input
                className={inp}
                placeholder="نام و نام خانوادگی *"
                value={personForm.name}
                disabled={Boolean(profileFor)}
                onChange={(e) =>
                  setPersonForm({ ...personForm, name: e.target.value })
                }
              />
              <input
                className={inp}
                placeholder="تلفن"
                value={personForm.phone}
                disabled={Boolean(profileFor)}
                onChange={(e) =>
                  setPersonForm({ ...personForm, phone: e.target.value })
                }
              />
              <input
                className={inp}
                placeholder="تخصص / سمت"
                value={personForm.specialty}
                disabled={Boolean(profileFor)}
                onChange={(e) =>
                  setPersonForm({ ...personForm, specialty: e.target.value })
                }
              />
              <input
                className={inp}
                placeholder="درصد پورسانت"
                inputMode="decimal"
                value={personForm.commission_rate}
                disabled={Boolean(profileFor)}
                onChange={(e) =>
                  setPersonForm({
                    ...personForm,
                    commission_rate: e.target.value.replace(/[^0-9.]/g, ""),
                  })
                }
              />
              <input
                className={inp}
                placeholder="کد پرسنلی"
                value={personForm.personnel_code}
                onChange={(e) =>
                  setPersonForm({
                    ...personForm,
                    personnel_code: e.target.value,
                  })
                }
              />
              <input
                className={inp}
                placeholder="کد ملی"
                value={personForm.national_id}
                onChange={(e) =>
                  setPersonForm({ ...personForm, national_id: e.target.value })
                }
              />
              <input
                className={inp}
                placeholder="شماره بیمه"
                value={personForm.insurance_number}
                onChange={(e) =>
                  setPersonForm({
                    ...personForm,
                    insurance_number: e.target.value,
                  })
                }
              />
              <input
                className={inp}
                placeholder="شماره شبا"
                value={personForm.bank_iban}
                onChange={(e) =>
                  setPersonForm({ ...personForm, bank_iban: e.target.value })
                }
              />
              <select
                className={inp}
                value={personForm.contract_type}
                onChange={(e) =>
                  setPersonForm({
                    ...personForm,
                    contract_type: e.target.value,
                  })
                }
              >
                <option value="official">رسمی</option>
                <option value="contract">قراردادی</option>
                <option value="daily">روزمزد</option>
              </select>
              <JalaliDatePicker
                value={personForm.hire_date}
                onChange={(v) => setPersonForm({ ...personForm, hire_date: v })}
              />
              <input
                className={inp}
                placeholder="حقوق پایه ماهانه"
                inputMode="numeric"
                value={personForm.base_salary}
                onChange={(e) =>
                  setPersonForm({
                    ...personForm,
                    base_salary: e.target.value.replace(/[^0-9]/g, ""),
                  })
                }
              />
              <input
                className={inp}
                placeholder="حق مسکن"
                inputMode="numeric"
                value={personForm.housing_allowance}
                onChange={(e) =>
                  setPersonForm({
                    ...personForm,
                    housing_allowance: e.target.value.replace(/[^0-9]/g, ""),
                  })
                }
              />
              <input
                className={inp}
                placeholder="بن کارگری"
                inputMode="numeric"
                value={personForm.food_allowance}
                onChange={(e) =>
                  setPersonForm({
                    ...personForm,
                    food_allowance: e.target.value.replace(/[^0-9]/g, ""),
                  })
                }
              />
              <input
                className={inp}
                placeholder="حق اولاد هر فرزند"
                inputMode="numeric"
                value={personForm.child_allowance_each}
                onChange={(e) =>
                  setPersonForm({
                    ...personForm,
                    child_allowance_each: e.target.value.replace(/[^0-9]/g, ""),
                  })
                }
              />
              <input
                className={inp}
                type="number"
                min={0}
                placeholder="تعداد فرزند"
                value={personForm.children_count}
                onChange={(e) =>
                  setPersonForm({
                    ...personForm,
                    children_count: Number(e.target.value) || 0,
                  })
                }
              />
              <label className="flex items-center gap-2 text-sm text-slate-300 px-1">
                <input
                  type="checkbox"
                  checked={personForm.is_insured}
                  onChange={(e) =>
                    setPersonForm({
                      ...personForm,
                      is_insured: e.target.checked,
                    })
                  }
                />
                مشمول بیمه
              </label>
            </div>
            <div className="flex gap-2 mt-3">
              <Button type="button" variant="primary" onClick={submitPerson}>
                {editingProfile
                  ? "ذخیرهٔ تغییرات"
                  : profileFor
                    ? "ساخت پرونده"
                    : "افزودن پرسنل"}
              </Button>
              {(editingProfile || profileFor) && (
                <Button type="button" onClick={resetPersonForm}>
                  انصراف
                </Button>
              )}
            </div>
          </div>

          <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4">
            <h2 className="text-sm font-semibold text-white mb-3">
              پرسنل این کسب‌وکار
            </h2>
            {profiles.length === 0 ? (
              <EmptyState
                icon="🧑‍💼"
                title="هنوز پرسنلی ثبت نشده است"
                description="با فرم بالا اولین نفر را به این کسب‌وکار اضافه کنید."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-slate-400 border-b border-slate-700/60">
                      <th className="text-right py-2 px-2 font-medium">نام</th>
                      <th className="text-right py-2 px-2 font-medium">
                        کد پرسنلی
                      </th>
                      <th className="text-right py-2 px-2 font-medium">
                        نوع قرارداد
                      </th>
                      <th className="text-right py-2 px-2 font-medium">
                        حقوق پایه
                      </th>
                      <th className="text-right py-2 px-2 font-medium">بیمه</th>
                      <th className="text-right py-2 px-2 font-medium">
                        وضعیت
                      </th>
                      <th className="text-right py-2 px-2 font-medium">
                        عملیات
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {profiles.map((p) => (
                      <tr
                        key={p.id}
                        className="border-b border-slate-700/40 text-slate-200"
                      >
                        <td className="py-2 px-2">{p.staff_name}</td>
                        <td className="py-2 px-2">{p.personnel_code || "—"}</td>
                        <td className="py-2 px-2">{p.contract_type_display}</td>
                        <td className="py-2 px-2">{fmt(p.base_salary)}</td>
                        <td className="py-2 px-2">
                          {p.is_insured ? "دارد" : "ندارد"}
                        </td>
                        <td className="py-2 px-2">
                          {p.is_active ? "فعال" : "غیرفعال"}
                        </td>
                        <td className="py-2 px-2">
                          <div className="flex gap-2">
                            <button
                              type="button"
                              onClick={() => startEditProfile(p)}
                              className="text-blue-300 hover:text-blue-200 text-xs"
                            >
                              ویرایش
                            </button>
                            <button
                              type="button"
                              onClick={() => toggleProfileActive(p)}
                              className="text-amber-300 hover:text-amber-200 text-xs"
                            >
                              {p.is_active ? "غیرفعال‌کردن" : "فعال‌کردن"}
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {profilelessStaff.length > 0 && (
            <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4">
              <h2 className="text-sm font-semibold text-white mb-3">
                اشخاص بدون پرونده در این کسب‌وکار
              </h2>
              <div className="flex flex-wrap gap-2">
                {profilelessStaff.map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => startProfileFor(s)}
                    className="px-3 py-2 rounded-xl bg-slate-700/60 hover:bg-slate-700 text-sm text-slate-200 transition-all"
                  >
                    {s.name} — ساخت پرونده +
                  </button>
                ))}
              </div>
            </div>
          )}
        </>
      )}

      {tab === "leave" && (
        <>
          <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4">
            <h2 className="text-sm font-semibold text-white mb-3">
              درخواست مرخصی جدید
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  پرسنل
                </label>
                <select
                  className={inp}
                  value={leaveForm.staff}
                  onChange={(e) =>
                    setLeaveForm({
                      ...leaveForm,
                      staff: e.target.value ? Number(e.target.value) : "",
                    })
                  }
                >
                  {staffOptions}
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  نوع مرخصی
                </label>
                <select
                  className={inp}
                  value={leaveForm.leave_type}
                  onChange={(e) =>
                    setLeaveForm({ ...leaveForm, leave_type: e.target.value })
                  }
                >
                  <option value="annual">استحقاقی</option>
                  <option value="sick">استعلاجی</option>
                  <option value="unpaid">بدون حقوق</option>
                  <option value="other">سایر</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  از تاریخ
                </label>
                <JalaliDatePicker
                  value={leaveForm.start_date}
                  onChange={(v) =>
                    setLeaveForm({ ...leaveForm, start_date: v })
                  }
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  تا تاریخ
                </label>
                <JalaliDatePicker
                  value={leaveForm.end_date}
                  onChange={(v) => setLeaveForm({ ...leaveForm, end_date: v })}
                />
              </div>
            </div>
            <div className="mt-3">
              <label className="block text-xs text-slate-400 mb-1">
                دلیل (اختیاری)
              </label>
              <input
                className={inp}
                value={leaveForm.reason}
                onChange={(e) =>
                  setLeaveForm({ ...leaveForm, reason: e.target.value })
                }
              />
            </div>
            <div className="mt-3">
              <Button onClick={createLeave}>ثبت درخواست</Button>
            </div>
          </div>

          {Object.keys(approvedAnnualByStaff).length > 0 && (
            <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4 text-sm text-slate-300">
              <span className="text-white font-medium">
                مرخصی استحقاقی تأییدشده:{" "}
              </span>
              {Object.entries(approvedAnnualByStaff).map(([name, days]) => (
                <span key={name} className="ml-4">
                  {name}: {fmt(days)} روز
                </span>
              ))}
            </div>
          )}

          {leaves.length === 0 ? (
            <EmptyState title="هنوز درخواست مرخصی ثبت نشده است." />
          ) : (
            <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-slate-400 border-b border-slate-700/60">
                    <th className="px-4 py-3 text-right font-medium">پرسنل</th>
                    <th className="px-4 py-3 text-right font-medium">نوع</th>
                    <th className="px-4 py-3 text-right font-medium">از</th>
                    <th className="px-4 py-3 text-right font-medium">تا</th>
                    <th className="px-4 py-3 text-right font-medium">روز</th>
                    <th className="px-4 py-3 text-right font-medium">وضعیت</th>
                    <th className="px-4 py-3 text-right font-medium">عملیات</th>
                  </tr>
                </thead>
                <tbody>
                  {leaves.map((l) => (
                    <tr
                      key={l.id}
                      className="border-b border-slate-700/30 text-slate-200"
                    >
                      <td className="px-4 py-3">{l.staff_name}</td>
                      <td className="px-4 py-3">{l.leave_type_display}</td>
                      <td className="px-4 py-3">{toJalali(l.start_date)}</td>
                      <td className="px-4 py-3">{toJalali(l.end_date)}</td>
                      <td className="px-4 py-3">{fmt(l.days)}</td>
                      <td className="px-4 py-3">{l.status_display}</td>
                      <td className="px-4 py-3">
                        {l.status === "pending" && (
                          <div className="flex gap-2">
                            <button
                              className="text-emerald-400 hover:text-emerald-300 text-xs"
                              onClick={async () => {
                                await hrAPI.approveLeave(l.id);
                                load();
                              }}
                            >
                              تأیید
                            </button>
                            <button
                              className="text-red-400 hover:text-red-300 text-xs"
                              onClick={async () => {
                                await hrAPI.rejectLeave(l.id);
                                load();
                              }}
                            >
                              رد
                            </button>
                            <button
                              className="text-slate-400 hover:text-slate-300 text-xs"
                              onClick={async () => {
                                await hrAPI.deleteLeave(l.id);
                                load();
                              }}
                            >
                              حذف
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      {tab === "attendance" && (
        <>
          <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4">
            <h2 className="text-sm font-semibold text-white mb-3">
              ثبت حضور روزانه
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  پرسنل
                </label>
                <select
                  className={inp}
                  value={attForm.staff}
                  onChange={(e) =>
                    setAttForm({
                      ...attForm,
                      staff: e.target.value ? Number(e.target.value) : "",
                    })
                  }
                >
                  {staffOptions}
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  تاریخ
                </label>
                <JalaliDatePicker
                  value={attForm.date}
                  onChange={(v) => setAttForm({ ...attForm, date: v })}
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  ورود
                </label>
                <input
                  className={inp}
                  type="time"
                  value={attForm.check_in}
                  onChange={(e) =>
                    setAttForm({ ...attForm, check_in: e.target.value })
                  }
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  خروج
                </label>
                <input
                  className={inp}
                  type="time"
                  value={attForm.check_out}
                  onChange={(e) =>
                    setAttForm({ ...attForm, check_out: e.target.value })
                  }
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  شیفت
                </label>
                <select
                  className={inp}
                  value={attForm.shift}
                  onChange={(e) =>
                    setAttForm({
                      ...attForm,
                      shift: e.target.value ? Number(e.target.value) : "",
                    })
                  }
                >
                  <option value="">بدون شیفت</option>
                  {shifts.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="mt-3">
              <Button onClick={createAttendance}>ثبت رکورد</Button>
            </div>
          </div>

          {attendance.length === 0 ? (
            <EmptyState title="هنوز رکورد حضوری ثبت نشده است." />
          ) : (
            <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-slate-400 border-b border-slate-700/60">
                    <th className="px-4 py-3 text-right font-medium">پرسنل</th>
                    <th className="px-4 py-3 text-right font-medium">تاریخ</th>
                    <th className="px-4 py-3 text-right font-medium">ورود</th>
                    <th className="px-4 py-3 text-right font-medium">خروج</th>
                    <th className="px-4 py-3 text-right font-medium">کارکرد</th>
                    <th className="px-4 py-3 text-right font-medium">شیفت</th>
                    <th className="px-4 py-3 text-right font-medium">عملیات</th>
                  </tr>
                </thead>
                <tbody>
                  {attendance.map((a) => (
                    <tr
                      key={a.id}
                      className="border-b border-slate-700/30 text-slate-200"
                    >
                      <td className="px-4 py-3">{a.staff_name}</td>
                      <td className="px-4 py-3">{toJalali(a.date)}</td>
                      <td className="px-4 py-3">
                        {a.check_in?.slice(0, 5) ?? "—"}
                      </td>
                      <td className="px-4 py-3">
                        {a.check_out?.slice(0, 5) ?? "—"}
                      </td>
                      <td className="px-4 py-3">
                        {workedLabel(a.worked_minutes)}
                      </td>
                      <td className="px-4 py-3">{a.shift_name ?? "—"}</td>
                      <td className="px-4 py-3">
                        <button
                          className="text-red-400 hover:text-red-300 text-xs"
                          onClick={async () => {
                            await hrAPI.deleteAttendance(a.id);
                            load();
                          }}
                        >
                          حذف
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      {tab === "shifts" && (
        <>
          <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4">
            <h2 className="text-sm font-semibold text-white mb-3">شیفت جدید</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  نام شیفت
                </label>
                <input
                  className={inp}
                  value={shiftForm.name}
                  onChange={(e) =>
                    setShiftForm({ ...shiftForm, name: e.target.value })
                  }
                  placeholder="مثلاً شیفت صبح"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  شروع
                </label>
                <input
                  className={inp}
                  type="time"
                  value={shiftForm.start_time}
                  onChange={(e) =>
                    setShiftForm({ ...shiftForm, start_time: e.target.value })
                  }
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  پایان
                </label>
                <input
                  className={inp}
                  type="time"
                  value={shiftForm.end_time}
                  onChange={(e) =>
                    setShiftForm({ ...shiftForm, end_time: e.target.value })
                  }
                />
              </div>
            </div>
            <div className="mt-3">
              <Button onClick={createShift}>ثبت شیفت</Button>
            </div>
          </div>

          {shifts.length === 0 ? (
            <EmptyState title="هنوز شیفتی تعریف نشده است." />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {shifts.map((s) => (
                <div
                  key={s.id}
                  className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4 flex items-center justify-between"
                >
                  <div>
                    <div className="text-white font-medium">{s.name}</div>
                    <div className="text-xs text-slate-400 mt-1">
                      {s.start_time.slice(0, 5)} تا {s.end_time.slice(0, 5)}
                    </div>
                  </div>
                  <button
                    className="text-red-400 hover:text-red-300 text-xs"
                    onClick={async () => {
                      if (!window.confirm("این شیفت حذف شود؟")) return;
                      await hrAPI.deleteShift(s.id);
                      load();
                    }}
                  >
                    حذف
                  </button>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
