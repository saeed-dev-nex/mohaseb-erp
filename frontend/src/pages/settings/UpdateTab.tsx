import React, { useCallback, useEffect, useState } from "react";
import { appUpdateAPI } from "../../services/api";
import { hideWaiting, showWaiting } from "../../lib/waiting";
import { F, inp, Section } from "./shared";

type UpdateAttempt = {
  state: string;
  step: string;
  from_version: string;
  to_version: string;
  at: string;
  detail: string;
};

type UpdateStatus = {
  available: boolean;
  reason: string;
  environment?: string;
  channel?: string;
  current_version: string;
  branch: string;
  on_release_branch?: boolean;
  current_sha: string;
  remote_sha: string;
  release_tag?: string;
  behind: number;
  latest_version: string;
  changes: { version: string; items: string[] }[];
  checked_at: string;
  approved_pending: boolean;
  last_attempt?: UpdateAttempt | null;
};

const ATTEMPT_LABELS: Record<string, { label: string; classes: string }> = {
  applying: {
    label: "در حال اعمال آپدیت",
    classes: "border-sky-500/40 bg-sky-500/10 text-sky-300",
  },
  applied: {
    label: "آپدیت اعمال شد؛ در انتظار بررسی سلامت برنامه",
    classes: "border-sky-500/40 bg-sky-500/10 text-sky-300",
  },
  succeeded: {
    label: "آپدیت با موفقیت نصب شد",
    classes: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  },
  failed: {
    label: "تلاش قبلی برای آپدیت ناموفق بود",
    classes: "border-red-500/40 bg-red-500/10 text-red-300",
  },
  rolled_back: {
    label: "آپدیت ناموفق بود و نسخهٔ قبلی به‌صورت خودکار برگردانده شد",
    classes: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  },
  rollback_failed: {
    label:
      "آپدیت ناموفق بود و برگشت خودکار هم کامل نشد؛ نیاز به بررسی دستی است",
    classes: "border-red-500/40 bg-red-500/10 text-red-300",
  },
};

const faNum = (value: number) => value.toLocaleString("fa-IR");

const faDateTime = (value: string) =>
  value
    ? `${new Date(value).toLocaleDateString("fa-IR")} - ${new Date(value).toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit" })}`
    : "—";

/** Superuser-only update panel: see what the next version changes,
 * then approve installing it at a quiet moment. The launcher no
 * longer pulls updates on its own. */
export const UpdateTab = ({ isSuperuser }: { isSuperuser: boolean }) => {
  const [status, setStatus] = useState<UpdateStatus | null>(null);
  const [checking, setChecking] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [applied, setApplied] = useState(false);
  const [appliedAuto, setAppliedAuto] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const { data } = await appUpdateAPI.status();
      setStatus(data as UpdateStatus);
    } catch {
      setError("دریافت وضعیت به‌روزرسانی انجام نشد.");
    }
  }, []);

  useEffect(() => {
    if (isSuperuser) void load();
  }, [isSuperuser, load]);

  if (!isSuperuser) return null;

  const checkNow = async () => {
    setChecking(true);
    setError("");
    showWaiting("در حال بررسی نسخهٔ جدید…");
    try {
      const { data } = await appUpdateAPI.check();
      setStatus(data as UpdateStatus);
      setConfirming(false);
    } catch {
      setError(
        "بررسی به‌روزرسانی انجام نشد. اتصال اینترنت سرور را بررسی کنید.",
      );
    } finally {
      hideWaiting();
      setChecking(false);
    }
  };

  const apply = async () => {
    setError("");
    showWaiting("در حال آماده‌سازی نصب آپدیت…");
    try {
      const { data } = await appUpdateAPI.apply();
      setAppliedAuto(Boolean((data as any)?.spawned));
      setApplied(true);
      setConfirming(false);
    } catch (err: any) {
      setError(
        err?.response?.data?.detail ||
          "ثبت تأیید آپدیت انجام نشد. دوباره تلاش کنید.",
      );
    } finally {
      hideWaiting();
    }
  };

  const hasUpdate = Boolean(
    status?.available &&
    status.behind > 0 &&
    status.on_release_branch &&
    !applied,
  );
  const attempt = status?.last_attempt;
  const attemptStyle = attempt ? ATTEMPT_LABELS[attempt.state] : undefined;

  return (
    <div className="space-y-6">
      <Section icon="⬆️" title="به‌روزرسانی برنامه">
        <p className="mb-4 text-sm leading-6 text-slate-400">
          آپدیت‌ها دیگر خودکار و بی‌خبر نصب نمی‌شوند. وقتی نسخهٔ تازه‌ای برسد،
          اول تغییراتش را همین‌جا می‌بینید و فقط وقتی خودتان تأیید کنید — در
          زمانی که سامانه زیر بار نیست — نصب می‌شود.
        </p>
        {error && (
          <div className="mb-4 rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-300">
            {error}
          </div>
        )}

        {!status && !error && (
          <p className="text-sm text-slate-400">در حال بارگذاری…</p>
        )}

        {status && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <F label="نسخهٔ فعلی">
                <input
                  className={inp}
                  value={status.current_version || "—"}
                  readOnly
                  dir="ltr"
                />
              </F>
              <F label="کانال انتشار">
                <input
                  className={inp}
                  value={status.release_tag || "ریلیزهای main"}
                  readOnly
                  dir="ltr"
                />
              </F>
              <F label="آخرین بررسی">
                <input
                  className={inp}
                  value={faDateTime(status.checked_at)}
                  readOnly
                />
              </F>
            </div>

            {status.available && status.behind === 0 && !applied && (
              <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-4 text-sm text-emerald-300">
                ✅ برنامه به‌روز است؛ نسخهٔ تازه‌ای در انتظار نصب نیست.
              </div>
            )}

            {status.reason && (
              <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-sm text-amber-300">
                ⚠️ {status.reason}
              </div>
            )}

            {attempt && attempt.state && (
              <div
                className={`rounded-xl border p-4 text-sm leading-6 ${attemptStyle?.classes ?? "border-slate-500/40 bg-slate-500/10 text-slate-300"}`}
              >
                <p className="font-semibold">
                  آخرین تلاش برای آپدیت: {attemptStyle?.label ?? attempt.state}
                </p>
                <p className="mt-1 text-xs opacity-80">
                  {attempt.from_version
                    ? `از نسخهٔ ${attempt.from_version} به ${attempt.to_version || "—"}`
                    : ""}
                  {attempt.at ? ` · ${faDateTime(attempt.at)}` : ""}
                  {attempt.step ? ` · مرحله: ${attempt.step}` : ""}
                </p>
                {attempt.detail && (
                  <p className="mt-1 text-xs opacity-80" dir="auto">
                    {attempt.detail}
                  </p>
                )}
              </div>
            )}

            {status.approved_pending && !applied && (
              <div className="rounded-xl border border-sky-500/40 bg-sky-500/10 p-4 text-sm text-sky-300">
                ℹ️ یک آپدیت قبلاً تأیید شده و در شروع بعدی برنامه اعمال می‌شود.
              </div>
            )}

            <div>
              <button
                type="button"
                onClick={checkNow}
                disabled={checking}
                className="rounded-lg border border-slate-600 px-4 py-2 text-sm font-medium text-slate-200 hover:bg-slate-700/40 disabled:opacity-50"
              >
                {checking ? "در حال بررسی…" : "🔍 بررسی مجدد"}
              </button>
            </div>
          </div>
        )}
      </Section>

      {hasUpdate && status && (
        <Section
          icon="📦"
          title={`نسخهٔ جدید آماده است: ${status.latest_version || "نسخهٔ تازه"}`}
        >
          <p className="mb-4 text-sm leading-6 text-slate-400">
            {faNum(status.behind)} تغییر در راه است. پیش از نصب، فهرست تغییرات
            را بخوانید؛ به‌خصوص موارد مهم را.
          </p>
          <div className="space-y-5">
            {status.changes.length === 0 && (
              <p className="text-sm text-slate-400">
                فهرست تغییراتی برای این نسخه ثبت نشده است.
              </p>
            )}
            {status.changes.map((section) => (
              <div key={section.version}>
                <h4
                  className="mb-2 text-sm font-bold text-slate-200"
                  dir="ltr"
                  style={{ textAlign: "right" }}
                >
                  {section.version === "Unreleased"
                    ? "تغییرات در راه"
                    : `نسخهٔ ${section.version}`}
                </h4>
                <ul className="list-disc space-y-1.5 pr-5 text-sm leading-6 text-slate-300 marker:text-slate-500">
                  {section.items.map((item, index) => (
                    <li key={index}>{item}</li>
                  ))}
                </ul>
              </div>
            ))}

            <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-sm leading-6 text-amber-300">
              ⏰ نصب آپدیت برنامه را چند لحظه از دسترس خارج می‌کند و بعد خودش
              دوباره بالا می‌آید. این کار را وقتی انجام دهید که سامانه زیر بار
              نیست و می‌توانید آن را خاموش کنید.
              <br />
              🛡️ پیش از نصب، از دیتابیس به‌صورت خودکار بک‌آپ گرفته می‌شود و اگر
              نصب یا بالا آمدن برنامه موفق نباشد، نسخهٔ قبلی با همان دیتابیس
              به‌صورت خودکار برگردانده می‌شود.
            </div>

            {!confirming ? (
              <button
                type="button"
                onClick={() => setConfirming(true)}
                className="rounded-lg bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700"
              >
                ⬆️ نصب آپدیت
              </button>
            ) : (
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={apply}
                  className="rounded-lg bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700"
                >
                  تأیید نهایی و نصب
                </button>
                <button
                  type="button"
                  onClick={() => setConfirming(false)}
                  className="rounded-lg border border-slate-600 px-4 py-2.5 text-sm text-slate-300 hover:bg-slate-700/40"
                >
                  فعلاً نه
                </button>
              </div>
            )}
          </div>
        </Section>
      )}

      {applied && (
        <Section icon="🚀" title="آپدیت در حال اعمال است">
          <div className="rounded-xl border border-sky-500/40 bg-sky-500/10 p-4 text-sm leading-7 text-sky-300">
            {appliedAuto
              ? "تأیید شما ثبت شد و نصب به‌صورت خودکار در پس‌زمینه انجام می‌شود: برنامه تا چند لحظهٔ دیگر از دسترس خارج می‌شود، آپدیت نصب می‌شود و سرور خودش دوباره بالا می‌آید — نیازی به ری‌استارت دستی نیست. این صفحه را باز نگه دارید و چند دقیقهٔ دیگر آن را تازه کنید."
              : "تأیید شما ثبت شد. برنامه در شروع بعدی، همین آپدیتِ تأییدشده را اعمال می‌کند و با نسخهٔ جدید بالا می‌آید."}
          </div>
        </Section>
      )}
    </div>
  );
};
