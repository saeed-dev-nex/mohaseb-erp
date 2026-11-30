import React, { useCallback, useEffect, useState } from "react";
import {
  inventoryAPI,
  productionAPI,
  type BillOfMaterials,
  type Product,
  type ProductionOrder,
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

type BomDraftLine = { component: number | ""; quantity: string };

export default function ProductionPage() {
  const { current } = useBusiness();
  const [tab, setTab] = useState<"orders" | "boms">("orders");
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");
  const [products, setProducts] = useState<Product[]>([]);
  const [boms, setBoms] = useState<BillOfMaterials[]>([]);
  const [orders, setOrders] = useState<ProductionOrder[]>([]);

  const [orderForm, setOrderForm] = useState({
    product: "" as number | "",
    quantity: "1",
    date: "",
    extra_cost: "0",
  });
  const [bomForm, setBomForm] = useState<{
    id: number | null;
    product: number | "";
    lines: BomDraftLine[];
  }>({ id: null, product: "", lines: [{ component: "", quantity: "1" }] });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [prodRes, bomRes, orderRes] = await Promise.all([
        inventoryAPI.products(),
        productionAPI.boms(),
        productionAPI.orders(),
      ]);
      setProducts(prodRes.data);
      setBoms(bomRes.data);
      setOrders(orderRes.data.results ?? []);
    } catch {
      setMessage("خطا در بارگذاری اطلاعات تولید");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (current) load();
  }, [current, load]);

  const createOrder = async () => {
    if (!orderForm.product) return setMessage("محصول نهایی را انتخاب کنید.");
    try {
      await productionAPI.createOrder({
        product: orderForm.product,
        quantity: Number(orderForm.quantity) || 1,
        date: orderForm.date || new Date().toISOString().slice(0, 10),
        extra_cost: Number(orderForm.extra_cost) || 0,
      });
      setMessage("دستور تولید ثبت شد.");
      load();
    } catch (err) {
      setMessage(errText(err, "خطا در ثبت دستور تولید"));
    }
  };

  const actOnOrder = async (
    action: "complete" | "cancel" | "delete",
    order: ProductionOrder,
  ) => {
    const labels = {
      complete: "تکمیل دستور تولید",
      cancel: "لغو دستور تولید",
      delete: "حذف دستور تولید",
    };
    if (
      action !== "complete" &&
      !window.confirm(
        `از ${labels[action]} شمارهٔ ${fmt(order.number)} مطمئن هستید؟`,
      )
    )
      return;
    try {
      if (action === "complete") await productionAPI.completeOrder(order.id);
      else if (action === "cancel") await productionAPI.cancelOrder(order.id);
      else await productionAPI.deleteOrder(order.id);
      setMessage(`${labels[action]} انجام شد.`);
      load();
    } catch (err) {
      setMessage(errText(err, `خطا در ${labels[action]}`));
    }
  };

  const saveBom = async () => {
    if (!bomForm.product) return setMessage("محصول نهایی را انتخاب کنید.");
    const lines = bomForm.lines
      .filter((l) => l.component)
      .map((l) => ({
        component: Number(l.component),
        quantity: Number(l.quantity) || 1,
      }));
    if (!lines.length) return setMessage("دست‌کم یک جزء برای فرمول لازم است.");
    try {
      if (bomForm.id)
        await productionAPI.updateBom(bomForm.id, {
          product: bomForm.product,
          lines,
        });
      else await productionAPI.createBom({ product: bomForm.product, lines });
      setMessage("فرمول ساخت ذخیره شد.");
      setBomForm({
        id: null,
        product: "",
        lines: [{ component: "", quantity: "1" }],
      });
      load();
    } catch (err) {
      setMessage(errText(err, "خطا در ذخیرهٔ فرمول ساخت"));
    }
  };

  const editBom = (bom: BillOfMaterials) =>
    setBomForm({
      id: bom.id,
      product: bom.product,
      lines: bom.lines.map((l) => ({
        component: l.component,
        quantity: String(l.quantity),
      })),
    });

  const productOptions = (
    <>
      <option value="">انتخاب کالا…</option>
      {products.map((p) => (
        <option key={p.id} value={p.id}>
          {p.name} ({p.code})
        </option>
      ))}
    </>
  );

  if (loading)
    return (
      <div className="flex justify-center py-16">
        <Spinner />
      </div>
    );

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold text-white">🏭 تولید</h1>
        <div className="flex gap-2">
          {(
            [
              { key: "orders", label: "دستورهای تولید" },
              { key: "boms", label: "فرمول‌های ساخت (BOM)" },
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

      {tab === "orders" && (
        <>
          <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4">
            <h2 className="text-sm font-semibold text-white mb-3">
              دستور تولید جدید
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  محصول نهایی
                </label>
                <select
                  className={inp}
                  value={orderForm.product}
                  onChange={(e) =>
                    setOrderForm({
                      ...orderForm,
                      product: e.target.value ? Number(e.target.value) : "",
                    })
                  }
                >
                  {productOptions}
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  تعداد تولید
                </label>
                <input
                  className={inp}
                  type="number"
                  min="0"
                  value={orderForm.quantity}
                  onChange={(e) =>
                    setOrderForm({ ...orderForm, quantity: e.target.value })
                  }
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  تاریخ
                </label>
                <JalaliDatePicker
                  value={orderForm.date}
                  onChange={(v) => setOrderForm({ ...orderForm, date: v })}
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  هزینه‌های جانبی (دستمزد و سربار)
                </label>
                <input
                  className={inp}
                  type="number"
                  min="0"
                  value={orderForm.extra_cost}
                  onChange={(e) =>
                    setOrderForm({ ...orderForm, extra_cost: e.target.value })
                  }
                />
              </div>
            </div>
            <p className="text-xs text-slate-500 mt-2">
              فرمول ساخت فعالِ محصول به‌صورت خودکار استفاده می‌شود؛ با تکمیل
              دستور، اجزا از انبار مصرف و محصول نهایی با بهای مواد وارد انبار
              می‌شود.
            </p>
            <div className="mt-3">
              <Button onClick={createOrder}>ثبت دستور تولید</Button>
            </div>
          </div>

          {orders.length === 0 ? (
            <EmptyState title="هنوز دستور تولیدی ثبت نشده است." />
          ) : (
            <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-slate-400 border-b border-slate-700/60">
                    <th className="px-4 py-3 text-right font-medium">شماره</th>
                    <th className="px-4 py-3 text-right font-medium">محصول</th>
                    <th className="px-4 py-3 text-right font-medium">تعداد</th>
                    <th className="px-4 py-3 text-right font-medium">تاریخ</th>
                    <th className="px-4 py-3 text-right font-medium">
                      بهای مواد هر واحد
                    </th>
                    <th className="px-4 py-3 text-right font-medium">وضعیت</th>
                    <th className="px-4 py-3 text-right font-medium">عملیات</th>
                  </tr>
                </thead>
                <tbody>
                  {orders.map((o) => (
                    <tr
                      key={o.id}
                      className="border-b border-slate-700/30 text-slate-200"
                    >
                      <td className="px-4 py-3">{fmt(o.number)}</td>
                      <td className="px-4 py-3">{o.product_name}</td>
                      <td className="px-4 py-3">{fmt(o.quantity)}</td>
                      <td className="px-4 py-3">{toJalali(o.date)}</td>
                      <td className="px-4 py-3">
                        {o.status === "completed"
                          ? fmt(o.unit_material_cost)
                          : "—"}
                      </td>
                      <td className="px-4 py-3">{o.status_display}</td>
                      <td className="px-4 py-3">
                        <div className="flex gap-2">
                          {o.status === "draft" && (
                            <>
                              <button
                                className="text-emerald-400 hover:text-emerald-300 text-xs"
                                onClick={() => actOnOrder("complete", o)}
                              >
                                ✅ تکمیل تولید
                              </button>
                              <button
                                className="text-red-400 hover:text-red-300 text-xs"
                                onClick={() => actOnOrder("delete", o)}
                              >
                                حذف
                              </button>
                            </>
                          )}
                          {o.status !== "cancelled" && (
                            <button
                              className="text-amber-400 hover:text-amber-300 text-xs"
                              onClick={() => actOnOrder("cancel", o)}
                            >
                              لغو
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      {tab === "boms" && (
        <>
          <div className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4">
            <h2 className="text-sm font-semibold text-white mb-3">
              {bomForm.id ? "ویرایش فرمول ساخت" : "فرمول ساخت جدید"}
            </h2>
            <div className="max-w-md">
              <label className="block text-xs text-slate-400 mb-1">
                محصول نهایی
              </label>
              <select
                className={inp}
                value={bomForm.product}
                onChange={(e) =>
                  setBomForm({
                    ...bomForm,
                    product: e.target.value ? Number(e.target.value) : "",
                  })
                }
              >
                {productOptions}
              </select>
            </div>
            <div className="mt-3 space-y-2">
              {bomForm.lines.map((line, idx) => (
                <div key={idx} className="flex gap-2 items-center">
                  <select
                    className={inp}
                    value={line.component}
                    onChange={(e) => {
                      const lines = [...bomForm.lines];
                      lines[idx] = {
                        ...line,
                        component: e.target.value ? Number(e.target.value) : "",
                      };
                      setBomForm({ ...bomForm, lines });
                    }}
                  >
                    {productOptions}
                  </select>
                  <input
                    className={`${inp} max-w-[140px]`}
                    type="number"
                    min="0"
                    step="0.001"
                    placeholder="مقدار برای یک واحد"
                    value={line.quantity}
                    onChange={(e) => {
                      const lines = [...bomForm.lines];
                      lines[idx] = { ...line, quantity: e.target.value };
                      setBomForm({ ...bomForm, lines });
                    }}
                  />
                  <button
                    className="text-red-400 text-xs shrink-0"
                    onClick={() =>
                      setBomForm({
                        ...bomForm,
                        lines: bomForm.lines.filter((_, i) => i !== idx),
                      })
                    }
                  >
                    حذف
                  </button>
                </div>
              ))}
            </div>
            <div className="flex gap-2 mt-3">
              <Button
                variant="outline"
                onClick={() =>
                  setBomForm({
                    ...bomForm,
                    lines: [...bomForm.lines, { component: "", quantity: "1" }],
                  })
                }
              >
                + جزء دیگر
              </Button>
              <Button onClick={saveBom}>ذخیرهٔ فرمول</Button>
              {bomForm.id && (
                <Button
                  variant="outline"
                  onClick={() =>
                    setBomForm({
                      id: null,
                      product: "",
                      lines: [{ component: "", quantity: "1" }],
                    })
                  }
                >
                  انصراف از ویرایش
                </Button>
              )}
            </div>
          </div>

          {boms.length === 0 ? (
            <EmptyState title="هنوز فرمول ساختی ثبت نشده است." />
          ) : (
            <div className="space-y-3">
              {boms.map((bom) => (
                <div
                  key={bom.id}
                  className="rounded-2xl bg-slate-800/60 border border-slate-700/50 p-4"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-white font-medium">
                      {bom.product_name}
                      <span className="text-slate-400 text-xs mr-2">
                        ({bom.product_code})
                      </span>
                    </span>
                    <div className="flex gap-3">
                      <button
                        className="text-blue-400 hover:text-blue-300 text-xs"
                        onClick={() => editBom(bom)}
                      >
                        ویرایش
                      </button>
                      <button
                        className="text-red-400 hover:text-red-300 text-xs"
                        onClick={async () => {
                          if (!window.confirm("این فرمول ساخت حذف شود؟"))
                            return;
                          try {
                            await productionAPI.deleteBom(bom.id);
                            load();
                          } catch (err) {
                            setMessage(errText(err, "خطا در حذف فرمول"));
                          }
                        }}
                      >
                        حذف
                      </button>
                    </div>
                  </div>
                  <ul className="mt-2 text-sm text-slate-300 space-y-1">
                    {bom.lines.map((l) => (
                      <li key={l.id}>
                        • {l.component_name}: {fmt(l.quantity)}{" "}
                        {l.component_unit} برای هر واحد
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
