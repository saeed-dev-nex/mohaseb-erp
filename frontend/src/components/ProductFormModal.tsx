import React, { useEffect, useRef, useState } from "react";
import { inventoryAPI } from "../services/api";
import type { Product, ProductCategory, Warehouse } from "../services/api";
import PriceInput from "./PriceInput";
import { flattenCategories } from "./CategoryManager";
import { Button, ErrorNotice, Modal } from "./ui";
import { formatApiError } from "../utils/apiError";

/**
 * ProductFormModal — the ONE product create/edit form, shared by the
 * catalog page («کالاها») and the warehouse page («انبار و خرید»).
 *
 * Before this component the two pages carried two different forms
 * for the same Product — different fields, different widgets, and
 * «حداقل موجودی» meaning two different things — and the warehouse
 * page could not edit a product at all. Fields here are the union:
 * identity (کد/بارکد/نام/دسته/واحد/قیمت فروش), the three stock
 * thresholds as three separately-labelled concepts, an optional
 * secondary unit, and — on create only — the opening stock block.
 */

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
  min_stock: number;
  reorder_point: number;
  max_stock: number;
  secondary_unit: string;
  secondary_factor: number;
  category: number | null;
  is_active: boolean;
  opening_stock: string;
  opening_unit_cost: number;
  opening_warehouse: number | "";
};

const emptyForm = (
  defaultUnit: string,
  category: number | null,
): ProductForm => ({
  code: "",
  name: "",
  barcode: "",
  tax_id: "",
  unit: defaultUnit || "عدد",
  sale_price: 0,
  shelf_location: "",
  min_stock: 0,
  reorder_point: 0,
  max_stock: 0,
  secondary_unit: "",
  secondary_factor: 0,
  category,
  is_active: true,
  opening_stock: "",
  opening_unit_cost: 0,
  opening_warehouse: "",
});

export const ProductFormModal = ({
  open,
  product,
  categories,
  warehouses,
  defaultUnit,
  itemLabel,
  defaultCategory = null,
  onClose,
  onSaved,
}: {
  open: boolean;
  product: Product | null;
  categories: ProductCategory[];
  warehouses: Warehouse[];
  defaultUnit: string;
  itemLabel: string;
  defaultCategory?: number | null;
  onClose: () => void;
  onSaved: () => void | Promise<void>;
}) => {
  const [form, setForm] = useState<ProductForm>(() =>
    emptyForm(defaultUnit, defaultCategory),
  );
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const savingRef = useRef(false);

  useEffect(() => {
    if (!open) return;
    setFormError("");
    if (product) {
      setForm({
        id: product.id,
        code: product.code,
        name: product.name,
        barcode: product.barcode || "",
        tax_id: product.tax_id || "",
        unit: product.unit,
        sale_price: Number(product.sale_price) || 0,
        shelf_location: product.shelf_location || "",
        min_stock: Number(product.min_stock) || 0,
        reorder_point: Number(product.reorder_point) || 0,
        max_stock: Number(product.max_stock) || 0,
        secondary_unit: product.secondary_unit || "",
        secondary_factor: Number(product.secondary_factor) || 0,
        category: product.category ?? null,
        is_active: product.is_active,
        opening_stock: "",
        opening_unit_cost: 0,
        opening_warehouse: "",
      });
    } else {
      setForm(emptyForm(defaultUnit, defaultCategory));
    }
  }, [open, product, defaultUnit, defaultCategory]);

  const set = <K extends keyof ProductForm>(key: K, value: ProductForm[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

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
    if (!form.name.trim()) {
      setFormError(`نام ${itemLabel} را وارد کنید.`);
      return;
    }
    savingRef.current = true;
    setSaving(true);
    setFormError("");
    try {
      const payload = {
        code: form.code.trim(),
        name: form.name.trim(),
        barcode: form.barcode.trim(),
        tax_id: form.tax_id.trim(),
        unit: form.unit.trim() || defaultUnit || "عدد",
        sale_price: form.sale_price,
        shelf_location: form.shelf_location.trim(),
        min_stock: form.min_stock,
        reorder_point: form.reorder_point,
        max_stock: form.max_stock,
        secondary_unit: form.secondary_unit.trim(),
        secondary_factor: form.secondary_factor,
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
      onClose();
      await onSaved();
    } catch (e) {
      setFormError(formatApiError(e, `ذخیره‌سازی ${itemLabel} انجام نشد.`));
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  };

  if (!open) return null;

  return (
    <Modal
      isOpen
      onClose={onClose}
      title={form.id ? `ویرایش ${itemLabel}` : `افزودن ${itemLabel} جدید`}
      size="md"
      dismissible={!saving}
    >
      <ErrorNotice message={formError} />
      <div className="space-y-4">
        <div className="space-y-1">
          <label className="text-xs text-slate-400">نام {itemLabel} *</label>
          <input
            className={inp}
            value={form.name}
            onChange={(e) => set("name", e.target.value)}
            placeholder={`نام ${itemLabel}`}
          />
        </div>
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
        </div>
        <div className="space-y-1">
          <label className="text-xs text-slate-400">دسته‌بندی</label>
          <select
            className={inp}
            value={form.category ?? ""}
            onChange={(e) =>
              set("category", e.target.value ? Number(e.target.value) : null)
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
            <label className="text-xs text-slate-400">قیمت فروش</label>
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
              شناسهٔ مالیاتی کالا (۱۳ رقمی — فقط برای سامانهٔ مؤدیان)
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
              placeholder="اختیاری"
              inputMode="numeric"
              dir="ltr"
            />
          </div>
        </div>

        <div className="rounded-xl border border-slate-600/50 bg-slate-700/20 p-3 space-y-3">
          <p className="text-xs font-medium text-slate-300">
            هشدارهای موجودی (اختیاری)
          </p>
          <div className="grid grid-cols-3 gap-3">
            <div className="space-y-1">
              <label className="text-xs text-slate-400">حداقل موجودی</label>
              <input
                className={inp}
                type="number"
                min={0}
                value={form.min_stock || ""}
                onChange={(e) => set("min_stock", Number(e.target.value) || 0)}
              />
              <p className="text-[11px] text-slate-500">
                کف موجودی همیشگی کالا
              </p>
            </div>
            <div className="space-y-1">
              <label className="text-xs text-slate-400">نقطهٔ سفارش</label>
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
                رسیدن موجودی به این عدد = هشدار خرید
              </p>
            </div>
            <div className="space-y-1">
              <label className="text-xs text-slate-400">حداکثر موجودی</label>
              <input
                className={inp}
                type="number"
                min={0}
                value={form.max_stock || ""}
                onChange={(e) => set("max_stock", Number(e.target.value) || 0)}
              />
              <p className="text-[11px] text-slate-500">
                سقف محاسبهٔ مقدار پیشنهادی خرید
              </p>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="text-xs text-slate-400">
                واحد فرعی (اختیاری)
              </label>
              <input
                className={inp}
                value={form.secondary_unit}
                onChange={(e) => set("secondary_unit", e.target.value)}
                placeholder="مثلاً کارتن"
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs text-slate-400">
                هر واحد فرعی چند واحد اصلی است؟
              </label>
              <input
                className={inp}
                type="number"
                min={0}
                value={form.secondary_factor || ""}
                onChange={(e) =>
                  set("secondary_factor", Number(e.target.value) || 0)
                }
                placeholder="مثلاً ۱۲ (هر کارتن = ۱۲ عدد)"
              />
            </div>
          </div>
        </div>

        {!form.id && (
          <div className="rounded-xl border border-slate-600/50 bg-slate-700/20 p-3 space-y-3">
            <p className="text-xs font-medium text-slate-300">
              موجودی اولیهٔ انبار (اختیاری)
            </p>
            <p className="text-[11px] text-slate-500">
              اگر همین حالا از این کالا در انبار داری، تعدادش را اینجا وارد کن
              تا موجودی از همان مقدار شروع شود. خالی بماند یعنی موجودی صفر؛
              بعداً هم از تب «کاردکس کالا» در صفحهٔ انبار می‌توانی موجودی را
              اصلاح کنی.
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
            ? "موجودی فعلی و بهای میانگین از خریدها و گردش انبار محاسبه می‌شود و اینجا قابل ویرایش نیست؛ برای اصلاح موجودی از تب «کاردکس کالا» در صفحهٔ انبار استفاده کن."
            : "بهای میانگین خرید از روی فاکتورهای خرید و موجودی اولیه محاسبه می‌شود."}
        </p>
      </div>
      <div className="flex gap-3 justify-end p-5 border-t border-slate-700/50">
        <Button variant="ghost" onClick={onClose} disabled={saving}>
          انصراف
        </Button>
        <Button variant="primary" onClick={handleSave} loading={saving}>
          {form.id ? "ذخیره تغییرات" : "افزودن"}
        </Button>
      </div>
    </Modal>
  );
};

export default ProductFormModal;
