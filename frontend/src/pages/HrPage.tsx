import React, { useCallback, useEffect, useState } from "react";
import {
  hrAPI,
  payrollAPI,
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

export default function HrPage() {
  const { current } = useBusiness();
  const [tab, setTab] = useState<"leave" | "attendance" | "shifts">("leave");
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
      const [profRes, shiftRes, leaveRes, attRes] = await Promise.all([
        payrollAPI.profiles(),
        hrAPI.shifts(),
        hrAPI.leaveRequests(),
        hrAPI.attendance(),
      ]);
      setProfiles(profRes.data);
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

      {profiles.length === 0 && (
        <div className="px-4 py-3 rounded-xl bg-amber-500/10 border border-amber-500/40 text-sm text-amber-200">
          برای پرسنل این کسب‌وکار هنوز پروفایل استخدامی ثبت نشده است؛ ابتدا از
          بخش «حقوق و دستمزد» برای هر نفر پروفایل بسازید تا در فهرست انتخاب
          بیاید.
        </div>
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
