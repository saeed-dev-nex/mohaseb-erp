import React, { useCallback, useEffect, useState } from "react";
import {
  inventoryAPI,
  posAPI,
  servicesAPI,
  type PosOrder,
  type PosOrderLine,
  type Product,
  type RestaurantTable,
} from "../services/api";
import { useBusiness } from "../lib/business";
import { Button, Spinner } from "../components/ui";
import { currencyLabel, formatAmount } from "../lib/money";

const fmt = formatAmount;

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

type MenuItem = {
  key: string;
  title: string;
  price: number;
  service?: number;
  product?: number;
};

type Draft = {
  orderId: number | null;
  table: number | null;
  orderType: "dine_in" | "takeaway" | "delivery";
  lines: PosOrderLine[];
  discount: string;
  note: string;
};

const emptyDraft = (): Draft => ({
  orderId: null,
  table: null,
  orderType: "dine_in",
  lines: [],
  discount: "0",
  note: "",
});

export default function PosPage() {
  const { current } = useBusiness();
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");
  const [tables, setTables] = useState<RestaurantTable[]>([]);
  const [openOrders, setOpenOrders] = useState<PosOrder[]>([]);
  const [menu, setMenu] = useState<MenuItem[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [newTableName, setNewTableName] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [tableRes, orderRes, svcRes, prodRes] = await Promise.all([
        posAPI.tables(),
        posAPI.openOrders(),
        servicesAPI.list(),
        inventoryAPI.products(),
      ]);
      setTables(tableRes.data);
      setOpenOrders(orderRes.data.results ?? []);
      const svcData = svcRes.data as unknown;
      const services = (
        Array.isArray(svcData)
          ? svcData
          : ((svcData as { results?: unknown[] })?.results ?? [])
      ) as { id: number; title: string; default_main_price: number }[];
      const products = prodRes.data as Product[];
      setMenu([
        ...services.map((s) => ({
          key: `s-${s.id}`,
          title: s.title,
          price: Number(s.default_main_price) || 0,
          service: s.id,
        })),
        ...products.map((p) => ({
          key: `p-${p.id}`,
          title: p.name,
          price: Number(p.sale_price) || 0,
          product: p.id,
        })),
      ]);
    } catch {
      setMessage("خطا در بارگذاری صندوق");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (current) load();
  }, [current, load]);

  const openForTable = (table: RestaurantTable) => {
    const existing = openOrders.find((o) => o.table === table.id);
    if (existing) {
      setDraft({
        orderId: existing.id,
        table: existing.table,
        orderType: existing.order_type,
        lines: existing.lines.map((l) => ({ ...l })),
        discount: String(existing.discount ?? 0),
        note: existing.note ?? "",
      });
    } else {
      setDraft({ ...emptyDraft(), table: table.id });
    }
  };

  const addToDraft = (item: MenuItem) => {
    if (!draft) return;
    const lines = [...draft.lines];
    const idx = lines.findIndex(
      (l) =>
        l.service === item.service &&
        l.product === item.product &&
        item.title === l.title,
    );
    if (idx >= 0)
      lines[idx] = { ...lines[idx], quantity: lines[idx].quantity + 1 };
    else
      lines.push({
        service: item.service ?? null,
        product: item.product ?? null,
        title: item.title,
        quantity: 1,
        unit_price: item.price,
      });
    setDraft({ ...draft, lines });
  };

  const draftSubtotal = draft
    ? draft.lines.reduce((s, l) => s + l.quantity * Number(l.unit_price), 0)
    : 0;
  const draftTotal = Math.max(
    draftSubtotal - (Number(draft?.discount) || 0),
    0,
  );

  const saveDraft = async (): Promise<PosOrder | null> => {
    if (!draft) return null;
    const payload = {
      table: draft.table,
      order_type: draft.orderType,
      discount: Number(draft.discount) || 0,
      note: draft.note,
      lines: draft.lines.map((l) => ({
        service: l.service ?? null,
        product: l.product ?? null,
        title: l.title,
        quantity: l.quantity,
        unit_price: Number(l.unit_price) || 0,
      })),
    };
    try {
      const res = draft.orderId
        ? await posAPI.updateOrder(draft.orderId, payload)
        : await posAPI.createOrder(payload);
      setDraft({ ...draft, orderId: res.data.id });
      await load();
      return res.data;
    } catch (err) {
      setMessage(errText(err, "خطا در ثبت سفارش"));
      return null;
    }
  };

  const payDraft = async () => {
    if (!draft || draft.lines.length === 0)
      return setMessage("سفارش قلمی ندارد.");
    const saved = await saveDraft();
    if (!saved) return;
    try {
      const res = await posAPI.payOrder(saved.id);
      setMessage(
        `پرداخت انجام شد — فاکتور ${res.data.invoice_number ?? ""} صادر شد.`,
      );
      setDraft(null);
      load();
    } catch (err) {
      setMessage(errText(err, "خطا در پرداخت سفارش"));
    }
  };

  const cancelDraft = async () => {
    if (!draft) return;
    if (!draft.orderId) return setDraft(null);
    if (!window.confirm("این سفارش لغو شود؟")) return;
    try {
      await posAPI.cancelOrder(draft.orderId);
      setMessage("سفارش لغو شد.");
      setDraft(null);
      load();
    } catch (err) {
      setMessage(errText(err, "خطا در لغو سفارش"));
    }
  };

  const addTable = async () => {
    if (!newTableName.trim()) return;
    try {
      await posAPI.createTable({ name: newTableName.trim() });
      setNewTableName("");
      load();
    } catch (err) {
      setMessage(errText(err, "خطا در افزودن میز"));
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
      <h1 className="text-xl font-bold text-white">🍽️ صندوق رستوران</h1>

      {message && (
        <div className="px-4 py-3 rounded-xl bg-slate-700/60 border border-slate-600/50 text-sm text-slate-200">
          {message}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start">
        <div className="lg:col-span-2 space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
            {tables.map((t) => {
              const busy = t.open_order_total !== null;
              const selected = draft?.table === t.id;
              return (
                <button
                  key={t.id}
                  onClick={() => openForTable(t)}
                  className={`rounded-2xl border p-4 text-right transition-all ${
                    selected
                      ? "border-blue-500 bg-blue-600/20"
                      : busy
                        ? "border-amber-500/50 bg-amber-500/10"
                        : "border-slate-700/60 bg-slate-800/60 hover:bg-slate-800"
                  }`}
                >
                  <div className="text-white font-semibold">{t.name}</div>
                  <div className="text-xs text-slate-400 mt-1">
                    ظرفیت {fmt(t.capacity)} نفر
                  </div>
                  <div
                    className={`text-sm mt-2 ${busy ? "text-amber-300" : "text-emerald-400"}`}
                  >
                    {busy ? `باز — ${fmt(t.open_order_total)} تومان` : "آزاد"}
                  </div>
                </button>
              );
            })}
          </div>

          <div className="flex gap-2">
            <Button
              variant="outline"
              onClick={() =>
                setDraft({ ...emptyDraft(), orderType: "takeaway" })
              }
            >
              + سفارش بیرون‌بر / پیک
            </Button>
            <div className="flex gap-2 flex-1 max-w-sm">
              <input
                className={inp}
                placeholder="نام میز جدید (مثلاً میز ۵)"
                value={newTableName}
                onChange={(e) => setNewTableName(e.target.value)}
              />
              <Button variant="outline" onClick={addTable}>
                افزودن میز
              </Button>
            </div>
          </div>

          {draft && (
            <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4">
              <h2 className="text-sm font-semibold text-white mb-3">
                افزودن از منو
              </h2>
              <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
                {menu.map((item) => (
                  <button
                    key={item.key}
                    onClick={() => addToDraft(item)}
                    className="rounded-xl bg-slate-700/50 hover:bg-slate-700 border border-slate-600/40 px-3 py-2 text-right"
                  >
                    <div className="text-sm text-white">{item.title}</div>
                    <div className="text-xs text-slate-400">
                      {fmt(item.price)} تومان
                    </div>
                  </button>
                ))}
              </div>
              {menu.length === 0 && (
                <p className="text-sm text-slate-400">
                  منو خالی است — از بخش «خدمات / اقلام منو» یا «انبار» قلم اضافه
                  کنید.
                </p>
              )}
            </div>
          )}
        </div>

        <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4 sticky top-4">
          {!draft ? (
            <p className="text-sm text-slate-400">
              برای شروع، یک میز را انتخاب کنید یا سفارش بیرون‌بر بسازید.
            </p>
          ) : (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-white font-semibold">
                  {draft.table
                    ? (tables.find((t) => t.id === draft.table)?.name ?? "میز")
                    : "سفارش بدون میز"}
                </h2>
                <select
                  className="bg-slate-700/60 border border-slate-600/50 rounded-lg text-sm text-white px-2 py-1"
                  value={draft.orderType}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      orderType: e.target.value as Draft["orderType"],
                    })
                  }
                >
                  <option value="dine_in">سالن</option>
                  <option value="takeaway">بیرون‌بر</option>
                  <option value="delivery">پیک</option>
                </select>
              </div>

              {draft.lines.length === 0 ? (
                <p className="text-sm text-slate-500">
                  هنوز قلمی اضافه نشده است.
                </p>
              ) : (
                <ul className="space-y-2">
                  {draft.lines.map((line, idx) => (
                    <li
                      key={idx}
                      className="flex items-center justify-between gap-2 text-sm"
                    >
                      <span className="text-slate-200">{line.title}</span>
                      <span className="flex items-center gap-1">
                        <button
                          className="w-6 h-6 rounded bg-slate-700 text-white"
                          onClick={() => {
                            const lines = [...draft.lines];
                            lines[idx] = {
                              ...line,
                              quantity: Math.max(line.quantity - 1, 1),
                            };
                            setDraft({ ...draft, lines });
                          }}
                        >
                          −
                        </button>
                        <span className="text-white w-6 text-center">
                          {fmt(line.quantity)}
                        </span>
                        <button
                          className="w-6 h-6 rounded bg-slate-700 text-white"
                          onClick={() => {
                            const lines = [...draft.lines];
                            lines[idx] = {
                              ...line,
                              quantity: line.quantity + 1,
                            };
                            setDraft({ ...draft, lines });
                          }}
                        >
                          +
                        </button>
                        <span className="text-slate-300 w-20 text-left">
                          {fmt(line.quantity * Number(line.unit_price))}
                        </span>
                        <button
                          className="text-red-400 text-xs"
                          onClick={() =>
                            setDraft({
                              ...draft,
                              lines: draft.lines.filter((_, i) => i !== idx),
                            })
                          }
                        >
                          ✕
                        </button>
                      </span>
                    </li>
                  ))}
                </ul>
              )}

              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  تخفیف (تومان)
                </label>
                <input
                  className={inp}
                  type="number"
                  min="0"
                  value={draft.discount}
                  onChange={(e) =>
                    setDraft({ ...draft, discount: e.target.value })
                  }
                />
              </div>
              <div className="flex justify-between text-white font-semibold border-t border-slate-700/60 pt-3">
                <span>قابل پرداخت</span>
                <span>
                  {fmt(draftTotal)} {currencyLabel()}
                </span>
              </div>
              <div className="flex gap-2">
                <Button onClick={payDraft}>💰 پرداخت و صدور فاکتور</Button>
                <Button
                  variant="outline"
                  onClick={async () => {
                    const saved = await saveDraft();
                    if (saved) setMessage("سفارش ذخیره شد.");
                  }}
                >
                  ذخیره
                </Button>
                <Button variant="ghost" onClick={cancelDraft}>
                  لغو سفارش
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
