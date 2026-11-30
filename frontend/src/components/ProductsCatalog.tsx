import React, { useCallback, useEffect, useRef, useState } from "react";
import { formatMoney } from "../lib/money";
import { inventoryAPI } from "../services/api";
import type {
  CatalogProfile,
  Product,
  ProductCategory,
  Warehouse,
} from "../services/api";
import PriceInput from "./PriceInput";
import { CategoryManager, flattenCategories } from "./CategoryManager";
import { Button, ConfirmDialog, ErrorNotice, Modal, Spinner } from "./ui";
import { formatApiError } from "../utils/apiError";

/**
 * ProductsCatalog — the «کالاها و خدمات» page for stock trades
 * (فروشگاه، پمپ بنزین، بازرگانی، تولیدی).
 *
 * These businesses do not sell "services with commission": their
 * catalog IS the inventory product list. Entry asks only what a
 * product needs — code, barcode, name, unit, sale price — and stock
 * itself arrives through purchases and stock adjustments in
 * «انبار و خرید». Average cost and stock value are read-only facts
 * computed by the inventory engine. The one exception is creation:
 * the form asks for the opening stock the shop already holds, which
 * the API posts as an «in_opening» movement.
 */

const fmt = (n: number | string | null | undefined) =>
  new Intl.NumberFormat("fa-IR").format(Number(n) || 0);

const inp =
  "w-full bg-slate-700/50 border border-slate-600/50 rounded-xl px-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500/40";

const UNIT_SUGGESTIONS = [
  "عدد",
  "بسته",
  "کارتن",
  "کیلوگرم",
  "گرم",
  "لیتر",
  "متر",
  "جفت",
  "دست",
  "شانه",
  "بطری",
  "قوطی",
];

type ProductForm = {
  id?: number;
  code: string;
  name: string;
  barcode: string;
  tax_id: string;
  unit: string;
  sale_price: number;
  shelf_location: string;
  reorder_point: number;
  category: number | null;
  is_active: boolean;
  opening_stock: string;
  opening_unit_cost: number;
  opening_warehouse: number | "";
};

const ProductsCatalog = ({
  itemLabel,
  profile,
}: {
  itemLabel: string;
  profile: CatalogProfile;
}) => {
  const [products, setProducts] = useState<Product[] | null>(null);
  const [loadError, setLoadError] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState<ProductForm>({
    code: "",
    name: "",
    barcode: "",
    tax_id: "",
    unit: profile.default_unit || "عدد",
    sale_price: 0,
    shelf_location: "",
    reorder_point: 0,
    category: null,
    is_active: true,
    opening_stock: "",
    opening_unit_cost: 0,
    opening_warehouse: "",
  });
  const [categories, setCategories] = useState<ProductCategory[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [categoryFilter, setCategoryFilter] = useState<number | null>(null);
  const [managerOpen, setManagerOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<Product | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const savingRef = useRef(false);

  const reload = useCallback(async () => {
    try {
      const [res, cats, whs] = await Promise.all([
        inventoryAPI.products(
          categoryFilter ? { category: categoryFilter } : undefined,
        ),
        inventoryAPI.categories().catch(() => null),
        inventoryAPI.warehouses().catch(() => null),
      ]);
      setProducts(res.data);
      if (cats) setCategories(cats.data);
      if (whs) setWarehouses(whs.data);
      setLoadError("");
    } catch (e) {
      setLoadError(formatApiError(e, "دریافت کالاها انجام نشد."));
    }
  }, [categoryFilter]);

  useEffect(() => {
    reload();
    window.addEventListener("mohaseb:data-changed", reload);
    return () => window.removeEventListener("mohaseb:data-changed", reload);
  }, [reload]);

  const openAdd = () => {
    setForm({
      code: "",
      name: "",
      barcode: "",
      tax_id: "",
      unit: profile.default_unit || "عدد",
      sale_price: 0,
      shelf_location: "",
      reorder_point: 0,
      category: categoryFilter,
      is_active: true,
      opening_stock: "",
      opening_unit_cost: 0,
      opening_warehouse: "",
    });
    setFormError("");
    setModalOpen(true);
  };

  const openEdit = (p: Product) => {
    setForm({
      id: p.id,
      code: p.code,
      name: p.name,
      barcode: p.barcode || "",
      tax_id: p.tax_id || "",
      unit: p.unit,
      sale_price: Number(p.sale_price) || 0,
      shelf_location: p.shelf_location || "",
      reorder_point: Number(p.reorder_point) || 0,
      category: p.category ?? null,
      is_active: p.is_active,
      opening_stock: "",
      opening_unit_cost: 0,
      opening_warehouse: "",
    });
    setFormError("");
    setModalOpen(true);
  };

  const fillAutoBarcode = async () => {
    try {
      const res = await inventoryAPI.generateBarcode();
      set("barcode", res.data.barcode);
    } catch {
      setFormError("تولید بارکد انجام نشد.");
    }
  };

  const handleSave = async () => {
    if (savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    setFormError("");
    try {
      const payload = {
        code: form.code.trim(),
        name: form.name.trim(),
        barcode: form.barcode.trim(),
        tax_id: form.tax_id.trim(),
        unit: form.unit.trim() || profile.default_unit || "عدد",
        sale_price: form.sale_price,
        shelf_location: form.shelf_location.trim(),
        reorder_point: form.reorder_point,
        category: form.category,
        is_active: form.is_active,
      };
      if (form.id) {
        await inventoryAPI.updateProduct(form.id, payload);
      } else {
        const qty = Number(form.opening_stock);
        await inventoryAPI.createProduct({
          ...payload,
          ...(qty > 0
            ? {
                opening_stock: qty,
                ...(form.opening_unit_cost > 0
                  ? { opening_unit_cost: form.opening_unit_cost }
                  : {}),
                ...(form.opening_warehouse !== ""
                  ? { opening_warehouse: form.opening_warehouse }
                  : {}),
              }
            : {}),
        });
      }
      setModalOpen(false);
      await reload();
    } catch (e) {
      setFormError(formatApiError(e, "ذخیره‌سازی کالا انجام نشد."));
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setDeleteError("");
    try {
      await inventoryAPI.deleteProduct(deleteTarget.id);
      setDeleteTarget(null);
      await reload();
    } catch (e) {
      setDeleteError(formatApiError(e, "حذف کالا انجام نشد."));
    } finally {
      setDeleting(false);
    }
  };

  const set = (k: keyof ProductForm, v: string | number | boolean | null) =>
    setForm((f) => ({ ...f, [k]: v }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">📦 {itemLabel}</h2>
          <p className="text-slate-400 text-sm mt-1">
            مدیریت {itemLabel}؛ موجودی از خریدها و گردش انبار به‌روز می‌شود
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => setManagerOpen(true)}
            className="inline-flex items-center justify-center gap-2 font-medium rounded-xl transition-all duration-200 active:scale-[0.98] bg-slate-700/60 hover:bg-slate-700 text-slate-100 border border-slate-600/50 px-4 py-2.5 text-sm"
          >
            🏷️ دسته‌بندی‌ها
          </button>
          <button
            onClick={openAdd}
            className="inline-flex items-center justify-center gap-2 font-medium rounded-xl transition-all duration-200 active:scale-[0.98] bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white shadow-lg shadow-blue-500/25 px-5 py-2.5 text-sm"
          >
            {`+ افزودن ${itemLabel}`}
          </button>
        </div>
      </div>

      {categories.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-slate-400">فیلتر دسته‌بندی:</span>
          <select
            className="bg-slate-700/50 border border-slate-600/50 rounded-xl px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-blue-500/40"
            value={categoryFilter ?? ""}
            onChange={(e) =>
              setCategoryFilter(e.target.value ? Number(e.target.value) : null)
            }
          >
            <option value="">همهٔ کالاها</option>
            {flattenCategories(categories).map((c) => (
              <option key={c.id} value={c.id}>
                {" ".repeat(c.depth)}
                {c.path}
              </option>
            ))}
          </select>
          {categoryFilter && (
            <span className="text-[11px] text-slate-500">
              زیردسته‌ها و برندهای این دسته هم نمایش داده می‌شوند.
            </span>
          )}
        </div>
      )}

      {loadError && (
        <div>
          <ErrorNotice message={loadError} />
          <Button variant="ghost" onClick={reload}>
            تلاش دوباره
          </Button>
        </div>
      )}

      {products === null && !loadError ? (
        <Spinner size="lg" />
      ) : products !== null && products.length === 0 ? (
        <div className="text-center py-16 bg-slate-800/50 border border-slate-700/50 rounded-2xl">
          <p className="text-4xl mb-3">📦</p>
          <p className="text-slate-300 font-medium text-lg">
            {itemLabel} تعریف نشده
          </p>
          <p className="text-slate-500 text-sm mt-1">
            با کلیک روی افزودن {itemLabel}، اولین قلم را ایجاد کنید
          </p>
        </div>
      ) : (
        <div className="bg-slate-800/50 border border-slate-700/50 rounded-2xl overflow-x-auto">
          <table className="w-full text-sm min-w-[760px]">
            <thead>
              <tr className="text-slate-400 border-b border-slate-700/50">
                <th className="py-3 px-3 text-right font-medium">کد</th>
                <th className="py-3 px-3 text-right font-medium">بارکد</th>
                <th className="py-3 px-3 text-right font-medium">
                  نام {itemLabel}
                </th>
                <th className="py-3 px-3 text-right font-medium">واحد</th>
                <th className="py-3 px-3 text-right font-medium">موجودی</th>
                <th className="py-3 px-3 text-right font-medium">
                  بهای میانگین
                </th>
                <th className="py-3 px-3 text-right font-medium">
                  ارزش موجودی
                </th>
                <th className="py-3 px-3 text-right font-medium">قیمت فروش</th>
                <th className="py-3 px-3 text-right font-medium">وضعیت</th>
                <th className="py-3 px-3 text-right font-medium">عملیات</th>
              </tr>
            </thead>
            <tbody>
              {(products ?? []).map((p) => (
                <tr
                  key={p.id}
                  className={`border-b border-slate-700/30 ${p.is_active ? "" : "opacity-50"}`}
                >
                  <td className="py-2.5 px-3 text-slate-300">{p.code}</td>
                  <td className="py-2.5 px-3 text-slate-400">
                    {p.barcode || "—"}
                  </td>
                  <td className="py-2.5 px-3 text-white font-medium">
                    {p.name}
                    {p.category_path && (
                      <span className="mt-0.5 block text-[11px] font-normal text-sky-300/80">
                        🏷️ {p.category_path}
                      </span>
                    )}
                  </td>
                  <td className="py-2.5 px-3 text-slate-300">{p.unit}</td>
                  <td className="py-2.5 px-3 text-slate-200">
                    {fmt(p.current_stock)}
                  </td>
                  <td className="py-2.5 px-3 text-slate-300">
                    {fmt(p.average_cost)}
                  </td>
                  <td className="py-2.5 px-3 text-slate-300">
                    {fmt(p.stock_value)}
                  </td>
                  <td className="py-2.5 px-3 text-slate-200">
                    {formatMoney(p.sale_price)}
                  </td>
                  <td className="py-2.5 px-3">
                    <span
                      className={`text-xs px-2 py-0.5 rounded-full border ${p.is_active ? "bg-green-500/10 text-green-400 border-green-500/30" : "bg-slate-500/10 text-slate-400 border-slate-500/30"}`}
                    >
                      {p.is_active ? "فعال" : "غیرفعال"}
                    </span>
                  </td>
                  <td className="py-2.5 px-3">
                    <div className="flex gap-2">
                      <button
                        onClick={() => openEdit(p)}
                        className="text-xs px-2.5 py-1 rounded-lg bg-indigo-500/10 text-indigo-400 hover:bg-indigo-500/20 border border-indigo-500/20"
                      >
                        ویرایش
                      </button>
                      <button
                        onClick={() => {
                          setDeleteError("");
                          setDeleteTarget(p);
                        }}
                        className="text-xs px-2.5 py-1 rounded-lg bg-red-500/10 text-red-400 hover:bg-red-500/20 border border-red-500/20"
                      >
                        حذف
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {modalOpen && (
        <Modal
          isOpen
          onClose={() => setModalOpen(false)}
          title={form.id ? `ویرایش ${itemLabel}` : `افزودن ${itemLabel} جدید`}
          size="md"
          dismissible={!saving}
        >
          <ErrorNotice message={formError} />
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <label className="text-xs text-slate-400">کد کالا</label>
                <input
                  className={inp}
                  value={form.code}
                  onChange={(e) => set("code", e.target.value)}
                  placeholder="خالی = کد خودکار بعدی"
                />
              </div>
              <div className="space-y-1">
                <label className="text-xs text-slate-400">بارکد</label>
                <div className="flex gap-1">
                  <input
                    className={inp}
                    value={form.barcode}
                    onChange={(e) => set("barcode", e.target.value)}
                    placeholder="بارکد کالا"
                  />
                  <button
                    type="button"
                    className="shrink-0 px-2 rounded-xl bg-slate-700/60 text-slate-200 text-xs"
                    title="تولید بارکد داخلی خودکار (EAN-13)"
                    onClick={fillAutoBarcode}
                  >
                    خودکار
                  </button>
                </div>
              </div>
              <div className="space-y-1">
                <label className="text-xs text-slate-400">
                  شناسهٔ مالیاتی کالا/خدمت (۱۳ رقمی)
                </label>
                <input
                  className={inp}
                  value={form.tax_id}
                  onChange={(e) =>
                    set(
                      "tax_id",
                      e.target.value.replace(/[^0-9]/g, "").slice(0, 13),
                    )
                  }
                  placeholder="شناسهٔ سامانهٔ مؤدیان"
                  inputMode="numeric"
                  dir="ltr"
                />
              </div>
            </div>
            <div className="space-y-1">
              <label className="text-xs text-slate-400">
                نام {itemLabel} *
              </label>
              <input
                className={inp}
                value={form.name}
                onChange={(e) => set("name", e.target.value)}
                placeholder={`نام ${itemLabel}`}
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs text-slate-400">دسته‌بندی</label>
              <select
                className={inp}
                value={form.category ?? ""}
                onChange={(e) =>
                  set(
                    "category",
                    e.target.value ? Number(e.target.value) : null,
                  )
                }
              >
                <option value="">بدون دسته‌بندی</option>
                {flattenCategories(categories).map((c) => (
                  <option key={c.id} value={c.id}>
                    {" ".repeat(c.depth)}
                    {c.path}
                  </option>
                ))}
              </select>
              <p className="text-[11px] text-slate-500">
                دستهٔ کلی، زیردسته یا برند را انتخاب کنید؛ از دکمهٔ
                «دسته‌بندی‌ها» می‌توانید درخت دسته‌ها را بسازید و ویرایش کنید.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <label className="text-xs text-slate-400">واحد</label>
                <input
                  className={inp}
                  value={form.unit}
                  onChange={(e) => set("unit", e.target.value)}
                  list="product-unit-suggestions"
                />
                <datalist id="product-unit-suggestions">
                  {UNIT_SUGGESTIONS.map((u) => (
                    <option key={u} value={u} />
                  ))}
                </datalist>
              </div>
              <div className="space-y-1">
                <label className="text-xs text-slate-400">
                  قیمت فروش پیش‌فرض
                </label>
                <PriceInput
                  value={form.sale_price}
                  onChange={(v) => set("sale_price", v)}
                />
              </div>
              <div className="space-y-1">
                <label className="text-xs text-slate-400">
                  مکان در انبار (قفسه)
                </label>
                <input
                  className={inp}
                  value={form.shelf_location}
                  onChange={(e) => set("shelf_location", e.target.value)}
                  placeholder="مثلاً راهرو ۲، قفسه ۵"
                />
              </div>
              <div className="space-y-1">
                <label className="text-xs text-slate-400">
                  حداقل موجودی (نقطهٔ سفارش)
                </label>
                <input
                  className={inp}
                  type="number"
                  min={0}
                  value={form.reorder_point || ""}
                  onChange={(e) =>
                    set("reorder_point", Number(e.target.value) || 0)
                  }
                />
                <p className="text-[11px] text-slate-500">
                  وقتی موجودی کالا به این تعداد یا کمتر برسد، هشدار «رو به
                  اتمام» می‌بینی تا به‌موقع خرید کنی.
                </p>
              </div>
            </div>
            {!form.id && (
              <div className="rounded-xl border border-slate-600/50 bg-slate-700/20 p-3 space-y-3">
                <p className="text-xs font-medium text-slate-300">
                  موجودی اولیهٔ انبار
                </p>
                <p className="text-[11px] text-slate-500">
                  اگر همین حالا از این کالا در انبار داری، تعدادش را اینجا وارد
                  کن تا موجودی از همان مقدار شروع شود. خالی بماند یعنی موجودی
                  صفر؛ بعداً هم از «گردش انبار» می‌توانی موجودی را اصلاح کنی.
                </p>
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="text-xs text-slate-400">
                      تعداد موجودی اولیه ({form.unit || "عدد"})
                    </label>
                    <input
                      className={inp}
                      type="number"
                      min={0}
                      value={form.opening_stock}
                      onChange={(e) => set("opening_stock", e.target.value)}
                      placeholder="۰"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs text-slate-400">انبار</label>
                    <select
                      className={inp}
                      value={form.opening_warehouse}
                      onChange={(e) =>
                        set(
                          "opening_warehouse",
                          e.target.value ? Number(e.target.value) : "",
                        )
                      }
                    >
                      <option value="">انبار اصلی (پیش‌فرض)</option>
                      {warehouses.map((w) => (
                        <option key={w.id} value={w.id}>
                          {w.name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                {Number(form.opening_stock) > 0 && (
                  <div className="space-y-1">
                    <label className="text-xs text-slate-400">
                      بهای خرید هر واحد (برای محاسبهٔ سود و ارزش موجودی)
                    </label>
                    <PriceInput
                      value={form.opening_unit_cost}
                      onChange={(v) => set("opening_unit_cost", v)}
                    />
                  </div>
                )}
              </div>
            )}
            <div className="flex items-center gap-3 pt-1">
              <button
                type="button"
                onClick={() => set("is_active", !form.is_active)}
                aria-pressed={form.is_active}
                aria-label={`فعال‌سازی ${itemLabel}`}
                className={`relative w-11 h-6 rounded-full transition-all ${form.is_active ? "bg-green-600" : "bg-slate-600"}`}
              >
                <span
                  className={`absolute top-0.5 w-5 h-5 rounded-full bg-white transition-all ${form.is_active ? "right-0.5" : "right-5"}`}
                />
              </button>
              <span className="text-slate-300 text-sm">
                {form.is_active ? `${itemLabel} فعال` : `${itemLabel} غیرفعال`}
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              {form.id
                ? "موجودی فعلی و بهای میانگین از خریدها و گردش انبار محاسبه می‌شود و اینجا قابل ویرایش نیست؛ برای اصلاح موجودی از «گردش انبار» استفاده کن."
                : "بهای میانگین خرید از روی فاکتورهای خرید و موجودی اولیه محاسبه می‌شود."}
            </p>
          </div>
          <div className="flex gap-3 justify-end p-5 border-t border-slate-700/50">
            <Button
              variant="ghost"
              onClick={() => setModalOpen(false)}
              disabled={saving}
            >
              انصراف
            </Button>
            <Button variant="primary" onClick={handleSave} loading={saving}>
              {form.id ? "ذخیره تغییرات" : "افزودن"}
            </Button>
          </div>
        </Modal>
      )}

      <ConfirmDialog
        isOpen={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        title={`حذف ${itemLabel}`}
        message={`آیا از حذف «${deleteTarget?.name}» اطمینان دارید؟`}
        loading={deleting}
      />
      {deleteError && <ErrorNotice message={deleteError} />}

      <CategoryManager
        open={managerOpen}
        onClose={() => setManagerOpen(false)}
        categories={categories}
        onChanged={reload}
      />
    </div>
  );
};

export default ProductsCatalog;
