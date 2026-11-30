import React, { useEffect, useMemo, useState } from "react";
import { auditAPI } from "../services/api";

type AuditEvent = {
  id: number;
  object_type: string;
  object_id: string;
  object_label: string;
  action: string;
  action_display: string;
  changes: {
    before?: Record<string, unknown> | null;
    after?: Record<string, unknown> | null;
  };
  created_at: string;
  user_name: string;
};

const OBJECT_TYPE_LABELS: Record<string, string> = {
  customer: "مشتری",
  invoice: "فاکتور",
  invoicepayment: "پرداخت فاکتور",
  expense: "هزینه",
  cheque: "چک",
  service: "خدمت",
  staff: "کارکنان",
  document: "سند",
};

const ACTION_OPTIONS = [
  { key: "", label: "همهٔ رویدادها" },
  { key: "create", label: "ایجاد" },
  { key: "update", label: "ویرایش" },
  { key: "delete", label: "حذف" },
  { key: "payment", label: "ثبت پرداخت" },
  { key: "approval", label: "بررسی درخواست" },
];

const inp =
  "px-3 py-2.5 bg-slate-700/50 border border-slate-600/50 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/40 transition-all";

const fmtDate = (iso: string) =>
  new Intl.DateTimeFormat("fa-IR", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(iso));

function shortValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  const text =
    typeof value === "object" ? JSON.stringify(value) : String(value);
  return text.length > 60 ? `${text.slice(0, 60)}…` : text;
}

function diffLines(event: AuditEvent): string[] {
  const before = event.changes?.before ?? null;
  const after = event.changes?.after ?? null;
  if (!before && after) return ["رکورد ایجاد شد"];
  if (before && !after) return ["رکورد حذف شد"];
  if (!before && !after) return [];
  const keys = new Set([...Object.keys(before), ...Object.keys(after ?? {})]);
  const lines: string[] = [];
  keys.forEach((key) => {
    if (key === "id") return;
    const b = (before as Record<string, unknown>)[key];
    const a = (after as Record<string, unknown>)[key];
    if (JSON.stringify(b) !== JSON.stringify(a)) {
      lines.push(`${key}: ${shortValue(b)} ← ${shortValue(a)}`);
    }
  });
  return lines.slice(0, 12);
}

export default function AuditLogPage() {
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [objectType, setObjectType] = useState("");
  const [action, setAction] = useState("");
  const [expanded, setExpanded] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    setError("");
    setForbidden(false);
    auditAPI
      .list(objectType ? { object_type: objectType } : {})
      .then(({ data }) =>
        setEvents(Array.isArray(data) ? data : (data?.results ?? [])),
      )
      .catch((err) => {
        if (err?.response?.status === 403) setForbidden(true);
        else setError("خطا در دریافت سابقهٔ تغییرات");
      })
      .finally(() => setLoading(false));
  }, [objectType]);

  const visible = useMemo(
    () => (action ? events.filter((e) => e.action === action) : events),
    [events, action],
  );

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-2xl font-bold text-white">🕘 سابقهٔ تغییرات</h2>
        <p className="text-slate-400 text-sm mt-1">
          همهٔ رویدادهای ثبت‌شده در سیستم — چه کسی، چه چیزی را، کی تغییر داده
          است
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <select
          className={inp}
          value={objectType}
          onChange={(e) => setObjectType(e.target.value)}
        >
          <option value="">همهٔ بخش‌ها</option>
          {Object.entries(OBJECT_TYPE_LABELS).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
        <select
          className={inp}
          value={action}
          onChange={(e) => setAction(e.target.value)}
        >
          {ACTION_OPTIONS.map((o) => (
            <option key={o.key} value={o.key}>
              {o.label}
            </option>
          ))}
        </select>
        {loading && (
          <span className="text-xs text-slate-500">در حال بارگذاری…</span>
        )}
        {!loading && (
          <span className="text-xs text-slate-500">
            {visible.length} رویداد
          </span>
        )}
      </div>

      {forbidden && (
        <p className="text-sm text-amber-400 bg-amber-500/10 border border-amber-500/30 rounded-xl px-4 py-3">
          سابقهٔ تغییرات فقط برای مدیر سیستم و مدیران کسب‌وکار قابل مشاهده است.
        </p>
      )}
      {error && (
        <p className="text-sm text-red-400 bg-red-500/10 border border-red-500/30 rounded-xl px-4 py-3">
          {error}
        </p>
      )}

      <div className="bg-slate-800/50 border border-slate-700/50 rounded-2xl overflow-hidden divide-y divide-slate-700/40">
        {!forbidden && visible.length === 0 && !loading ? (
          <p className="p-8 text-center text-sm text-slate-500">
            رویدادی با این فیلترها ثبت نشده است
          </p>
        ) : (
          visible.map((event) => {
            const lines = expanded === event.id ? diffLines(event) : [];
            return (
              <div key={event.id} className="p-4">
                <button
                  className="w-full flex flex-wrap items-center justify-between gap-2 text-right"
                  onClick={() =>
                    setExpanded(expanded === event.id ? null : event.id)
                  }
                >
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <span className="font-medium text-slate-100">
                      {event.action_display}
                    </span>
                    <span className="text-xs px-2 py-0.5 rounded-full bg-slate-700/60 text-slate-300">
                      {OBJECT_TYPE_LABELS[event.object_type] ??
                        event.object_type}
                    </span>
                    <span className="text-slate-300">{event.object_label}</span>
                    <span className="text-slate-500">·</span>
                    <span className="text-slate-400">{event.user_name}</span>
                  </div>
                  <time className="text-xs text-slate-500">
                    {fmtDate(event.created_at)}
                  </time>
                </button>
                {expanded === event.id && (
                  <div className="mt-3 bg-slate-900/40 border border-slate-700/40 rounded-xl px-4 py-3">
                    {lines.length === 0 ? (
                      <p className="text-xs text-slate-500">
                        جزئیات تغییری ثبت نشده است
                      </p>
                    ) : (
                      <ul
                        className="space-y-1 text-xs text-slate-300"
                        dir="rtl"
                      >
                        {lines.map((line, idx) => (
                          <li key={idx} className="break-all">
                            {line}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
