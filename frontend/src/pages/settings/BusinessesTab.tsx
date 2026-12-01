import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  businessesAPI,
  type Business,
  type BusinessTemplate,
  type FiscalYear,
} from "../../services/api";
import { showWaiting, hideWaiting } from "../../lib/waiting";
import { useBusiness } from "../../lib/business";
import { F, Section, inp } from "./shared";

const faNum = (value: number) => value.toLocaleString("fa-IR");

const ROLE_LABELS: Record<string, string> = {
  owner: "مالک",
  manager: "مدیر",
  accountant: "حسابدار",
  warehouse: "انباردار",
  seller: "فروشنده",
  operator: "اپراتور",
  viewer: "مشاهده‌گر",
};

/**
 * Businesses admin (ERP phase 0): the multi-business core. Lists the
 * businesses the superuser runs, creates new ones from a job template
 * (قالب شغلی), and manages each business's fiscal years (members live on the Users page).
 */
export const BusinessesTab = ({ isSuperuser }: { isSuperuser: boolean }) => {
  const { refresh: refreshProvider, switchTo } = useBusiness();
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [templates, setTemplates] = useState<BusinessTemplate[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [years, setYears] = useState<FiscalYear[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [form, setForm] = useState({
    name: "",
    template_key: "services_repair",
    subtemplate_key: "",
    person_type: "legal" as "legal" | "individual",
    currency_unit: "toman" as "toman" | "rial",
    national_id: "",
    phone: "",
  });
  const [yearForm, setYearForm] = useState({
    title: "",
    start_date: "",
    end_date: "",
    is_current: true,
  });
  const [catalogMsg, setCatalogMsg] = useState("");

  const loadBusinesses = useCallback(async () => {
    try {
      const { data } = await businessesAPI.list();
      setBusinesses(data);
      setSelectedId((previous) => previous ?? data[0]?.id ?? null);
    } catch {
      setError("دریافت فهرست کسب‌وکارها انجام نشد.");
    }
  }, []);

  useEffect(() => {
    void loadBusinesses();
    businessesAPI
      .templates()
      .then(({ data }) => setTemplates(data))
      .catch(() => setTemplates([]));
  }, [loadBusinesses]);

  const selected = businesses.find((b) => b.id === selectedId) ?? null;

  const [identityForm, setIdentityForm] = useState({
    name: "",
    subtemplate_key: "",
    person_type: "legal" as "legal" | "individual",
    currency_unit: "toman" as "toman" | "rial",
    legal_name: "",
    national_id: "",
    economic_code: "",
    registration_number: "",
    phone: "",
    address: "",
  });

  useEffect(() => {
    const business = businesses.find((b) => b.id === selectedId);
    if (!business) return;
    setIdentityForm({
      name: business.name,
      subtemplate_key: business.subtemplate_key ?? "",
      person_type: business.person_type,
      currency_unit: business.currency_unit ?? "toman",
      legal_name: business.legal_name ?? "",
      national_id: business.national_id ?? "",
      economic_code: business.economic_code ?? "",
      registration_number: business.registration_number ?? "",
      phone: business.phone ?? "",
      address: business.address ?? "",
    });
    // Re-sync only when a different business is picked.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);

  const saveIdentity = async () => {
    if (!selected) return;
    setError("");
    setNotice("");
    try {
      const { data } = await businessesAPI.update(selected.id, identityForm);
      setBusinesses((previous) =>
        previous.map((b) => (b.id === data.id ? data : b)),
      );
      await refreshProvider();
      setNotice(`مشخصات «${data.name}» ذخیره شد.`);
    } catch {
      setError("ذخیرهٔ مشخصات کسب‌وکار انجام نشد؛ فیلدها را بررسی کنید.");
    }
  };

  useEffect(() => {
    if (!selected) {
      setYears([]);
      return;
    }
    businessesAPI
      .fiscalYears(selected.id)
      .then(({ data }) => setYears(data))
      .catch(() => setYears([]));
  }, [selected]);

  if (!isSuperuser) return null;

  const createBusiness = async () => {
    setError("");
    setNotice("");
    showWaiting("در حال ساخت کسب‌وکار…");
    try {
      const { data } = await businessesAPI.create(form);
      setForm({
        name: "",
        template_key: "services_repair",
        subtemplate_key: "",
        person_type: "legal",
        currency_unit: "toman",
        national_id: "",
        phone: "",
      });
      await loadBusinesses();
      setSelectedId(data.id);
      // Make the new business the app's current one, so the ERP
      // sections (accounting, inventory, …) open on it immediately
      // instead of staying on "no business selected".
      await refreshProvider();
      switchTo(data.id);
      setNotice(
        `کسب‌وکار «${data.name}» با قالب «${data.template_title}» ساخته شد و سال مالی جاری آن آماده است.`,
      );
    } catch {
      setError("ساخت کسب‌وکار انجام نشد. نام و قالب را بررسی کنید.");
    } finally {
      hideWaiting();
    }
  };

  const addYear = async () => {
    if (!selected) return;
    setError("");
    try {
      await businessesAPI.addFiscalYear(selected.id, yearForm);
      const { data } = await businessesAPI.fiscalYears(selected.id);
      setYears(data);
      setYearForm({
        title: "",
        start_date: "",
        end_date: "",
        is_current: true,
      });
    } catch {
      setError(
        "افزودن سال مالی انجام نشد. عنوان تکراری یا تاریخ‌ها را بررسی کنید.",
      );
    }
  };

  const closeYear = async (year: FiscalYear) => {
    if (!selected) return;
    if (
      !window.confirm(
        `سال مالی «${year.title}» بسته شود؟ حساب‌های درآمد و هزینه با یک سند اختتامیه به سود انباشته منتقل و سال قفل می‌شود؛ بعداً می‌توانید آن را بازگشایی کنید.`,
      )
    )
      return;
    setError("");
    setNotice("");
    try {
      const { data } = await businessesAPI.closeFiscalYear(
        selected.id,
        year.id,
      );
      const { data: fresh } = await businessesAPI.fiscalYears(selected.id);
      setYears(fresh);
      await refreshProvider();
      setNotice(
        data.closing_entry
          ? `سال مالی «${year.title}» بسته شد؛ سود دوره ${new Intl.NumberFormat("fa-IR").format(Number(data.net_profit) || 0)} به سود انباشته منتقل شد.`
          : `سال مالی «${year.title}» بسته شد (سند سود و زیانی نداشت).`,
      );
    } catch {
      setError("بستن سال مالی انجام نشد.");
    }
  };

  const reopenYear = async (year: FiscalYear) => {
    if (!selected) return;
    if (
      !window.confirm(
        `سال مالی «${year.title}» بازگشایی شود؟ سند اختتامیه حذف و امکان ثبت سند دوباره فعال می‌شود.`,
      )
    )
      return;
    setError("");
    setNotice("");
    try {
      await businessesAPI.reopenFiscalYear(selected.id, year.id);
      const { data: fresh } = await businessesAPI.fiscalYears(selected.id);
      setYears(fresh);
      setNotice(`سال مالی «${year.title}» بازگشایی شد.`);
    } catch {
      setError("بازگشایی سال مالی انجام نشد.");
    }
  };

  const applyCatalog = async () => {
    if (!selected) return;
    setCatalogMsg("");
    try {
      const { data } = await businessesAPI.applyCatalog(selected.id);
      setCatalogMsg(
        `کاتالوگ قالب اعمال شد: ${faNum(data.created)} قلم تازه ساخته شد و ${faNum(data.existing)} قلم از قبل بود.`,
      );
    } catch {
      setCatalogMsg("اعمال کاتالوگ انجام نشد.");
    }
  };

  const [importMsg, setImportMsg] = useState("");
  const [importing, setImporting] = useState(false);
  const importLegacyFile = async (file: File) => {
    if (!selected) return;
    setImporting(true);
    setImportMsg("");
    try {
      const payload: unknown = JSON.parse(await file.text());
      const { data } = await businessesAPI.importLegacy(selected.id, payload);
      setImportMsg(
        `مهاجرت انجام شد: ${faNum(data.customers_created)} مشتری تازه (${faNum(data.customers_matched)} تکراری)، ${faNum(data.services_created)} خدمت، ${faNum(data.staff_created)} پرسنل، ${faNum(data.invoices_created)} فاکتور با ${faNum(data.items_created)} قلم؛ ${faNum(data.invoices_skipped)} فاکتور به‌خاطر شمارهٔ تکراری رد شد.`,
      );
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })
        ?.response?.data?.detail;
      setImportMsg(detail || "مهاجرت انجام نشد؛ فایل پشتیبان را بررسی کنید.");
    } finally {
      setImporting(false);
    }
  };

  return (
    <div className="space-y-6">
      {error && (
        <div className="bg-red-500/10 border border-red-500/30 text-red-300 text-sm rounded-xl px-4 py-3">
          {error}
        </div>
      )}
      {notice && (
        <div className="bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-sm rounded-xl px-4 py-3">
          {notice}
        </div>
      )}

      <Section title="کسب‌وکارهای شما" icon="🏢">
        {businesses.length === 0 ? (
          <p className="text-slate-400 text-sm">
            هنوز کسب‌وکاری ثبت نشده است؛ از فرم زیر اولین کسب‌وکار را بسازید.
          </p>
        ) : (
          <div className="space-y-2">
            {businesses.map((business) => (
              <button
                key={business.id}
                onClick={() => setSelectedId(business.id)}
                className={`w-full text-right px-4 py-3 rounded-xl border transition-all ${
                  business.id === selectedId
                    ? "bg-blue-500/10 border-blue-500/40"
                    : "bg-slate-700/30 border-slate-700/50 hover:bg-slate-700/50"
                }`}
              >
                <div className="flex items-center justify-between gap-3 flex-wrap">
                  <span className="text-white text-sm font-medium">
                    {business.name}
                  </span>
                  <span className="text-xs text-slate-400">
                    {business.template_title} ·{" "}
                    {business.person_type === "legal" ? "حقوقی" : "حقیقی"} · نقش
                    شما: {ROLE_LABELS[business.my_role ?? ""] ?? "—"}
                  </span>
                </div>
                <p className="text-xs text-slate-500 mt-1">
                  سال مالی جاری: {business.current_fiscal_year?.title ?? "—"} ·{" "}
                  {faNum(business.effective_modules.length)} ماژول فعال در قالب
                </p>
              </button>
            ))}
          </div>
        )}
      </Section>

      <Section title="کسب‌وکار جدید" icon="➕">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <F label="نام کسب‌وکار">
            <input
              className={inp}
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="مثلاً فروشگاه مرکزی"
            />
          </F>
          <F label="قالب شغلی">
            <select
              className={inp}
              value={form.template_key}
              onChange={(e) =>
                setForm({
                  ...form,
                  template_key: e.target.value,
                  subtemplate_key: "",
                })
              }
            >
              {templates.map((template) => (
                <option key={template.key} value={template.key}>
                  {template.title}
                </option>
              ))}
            </select>
          </F>
          <F label="زیرقالب شغلی">
            <select
              className={inp}
              value={form.subtemplate_key}
              onChange={(e) =>
                setForm({ ...form, subtemplate_key: e.target.value })
              }
            >
              <option value="">عمومی (بدون زیرقالب)</option>
              {(
                templates.find((t) => t.key === form.template_key)
                  ?.subtemplates ?? []
              ).map((sub) => (
                <option key={sub.key} value={sub.key}>
                  {sub.title}
                </option>
              ))}
            </select>
          </F>
          <F label="نوع شخصیت">
            <select
              className={inp}
              value={form.person_type}
              onChange={(e) =>
                setForm({
                  ...form,
                  person_type: e.target.value as "legal" | "individual",
                })
              }
            >
              <option value="legal">حقوقی (شرکت / مؤسسه)</option>
              <option value="individual">حقیقی (شخص / مغازه)</option>
            </select>
          </F>
          <F label="واحد پول (همهٔ مبالغ این کسب‌وکار)">
            <select
              className={inp}
              value={form.currency_unit}
              onChange={(e) =>
                setForm({
                  ...form,
                  currency_unit: e.target.value as "toman" | "rial",
                })
              }
            >
              <option value="toman">تومان</option>
              <option value="rial">ریال</option>
            </select>
          </F>
          <F label="شناسه ملی / کد ملی">
            <input
              className={inp}
              value={form.national_id}
              onChange={(e) =>
                setForm({ ...form, national_id: e.target.value })
              }
            />
          </F>
          <F label="تلفن">
            <input
              className={inp}
              value={form.phone}
              onChange={(e) => setForm({ ...form, phone: e.target.value })}
            />
          </F>
        </div>
        {templates.find((t) => t.key === form.template_key) && (
          <p className="text-xs text-slate-400 mt-3">
            {templates.find((t) => t.key === form.template_key)?.description}
          </p>
        )}
        <button
          onClick={createBusiness}
          disabled={!form.name.trim()}
          className="mt-4 px-5 py-2.5 bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-white text-sm font-medium rounded-xl transition-all"
        >
          ساخت کسب‌وکار
        </button>
      </Section>

      {selected && (
        <>
          <Section title={`مشخصات کسب‌وکار — ${selected.name}`} icon="🪪">
            <p className="text-xs text-slate-400 mb-4">
              این مشخصات مخصوص همین کسب‌وکار است و با جابه‌جایی بین کسب‌وکارها
              عوض می‌شود؛ روی سربرگ فاکتور و گزارش‌های رسمی همین کسب‌وکار
              می‌نشیند.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <F label="نام کسب‌وکار">
                <input
                  className={inp}
                  value={identityForm.name}
                  onChange={(e) =>
                    setIdentityForm({ ...identityForm, name: e.target.value })
                  }
                />
              </F>
              <F label="نوع شخصیت">
                <select
                  className={inp}
                  value={identityForm.person_type}
                  onChange={(e) =>
                    setIdentityForm({
                      ...identityForm,
                      person_type: e.target.value as "legal" | "individual",
                    })
                  }
                >
                  <option value="legal">حقوقی (شرکت / مؤسسه)</option>
                  <option value="individual">حقیقی (شخص / مغازه)</option>
                </select>
              </F>
              <F label="واحد پول (پس از ثبت سند مالی ثابت می‌شود)">
                <select
                  className={inp}
                  value={identityForm.currency_unit}
                  onChange={(e) =>
                    setIdentityForm({
                      ...identityForm,
                      currency_unit: e.target.value as "toman" | "rial",
                    })
                  }
                >
                  <option value="toman">تومان</option>
                  <option value="rial">ریال</option>
                </select>
              </F>
              <F label="زیرقالب شغلی">
                <select
                  className={inp}
                  value={identityForm.subtemplate_key}
                  onChange={(e) =>
                    setIdentityForm({
                      ...identityForm,
                      subtemplate_key: e.target.value,
                    })
                  }
                >
                  <option value="">عمومی (بدون زیرقالب)</option>
                  {(
                    templates.find((t) => t.key === selected?.template_key)
                      ?.subtemplates ?? []
                  ).map((sub) => (
                    <option key={sub.key} value={sub.key}>
                      {sub.title}
                    </option>
                  ))}
                </select>
              </F>
              <F label="نام قانونی / نام کامل">
                <input
                  className={inp}
                  value={identityForm.legal_name}
                  onChange={(e) =>
                    setIdentityForm({
                      ...identityForm,
                      legal_name: e.target.value,
                    })
                  }
                />
              </F>
              <F label="شناسه ملی / کد ملی">
                <input
                  className={inp}
                  value={identityForm.national_id}
                  onChange={(e) =>
                    setIdentityForm({
                      ...identityForm,
                      national_id: e.target.value,
                    })
                  }
                />
              </F>
              <F label="کد اقتصادی">
                <input
                  className={inp}
                  value={identityForm.economic_code}
                  onChange={(e) =>
                    setIdentityForm({
                      ...identityForm,
                      economic_code: e.target.value,
                    })
                  }
                />
              </F>
              <F label="شماره ثبت">
                <input
                  className={inp}
                  value={identityForm.registration_number}
                  onChange={(e) =>
                    setIdentityForm({
                      ...identityForm,
                      registration_number: e.target.value,
                    })
                  }
                />
              </F>
              <F label="تلفن">
                <input
                  className={inp}
                  value={identityForm.phone}
                  onChange={(e) =>
                    setIdentityForm({ ...identityForm, phone: e.target.value })
                  }
                />
              </F>
              <F label="نشانی">
                <input
                  className={inp}
                  value={identityForm.address}
                  onChange={(e) =>
                    setIdentityForm({
                      ...identityForm,
                      address: e.target.value,
                    })
                  }
                />
              </F>
            </div>
            <button
              onClick={saveIdentity}
              disabled={!identityForm.name.trim()}
              className="mt-4 px-5 py-2.5 bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-white text-sm font-medium rounded-xl transition-all"
            >
              ذخیرهٔ مشخصات
            </button>
          </Section>

          <Section
            title={`پروفایل فاکتور و کاتالوگ — ${selected.name}`}
            icon="🧾"
          >
            <p className="text-sm text-slate-300">
              قالب «{selected.template_title}»
              {selected.subtemplate_title &&
                ` — زیرقالب «${selected.subtemplate_title}»`}{" "}
              تعیین می‌کند فاکتور این کسب‌وکار چه شکلی باشد:{" "}
              {selected.invoice_profile.vehicle
                ? "بلوک مشخصات خودرو دارد"
                : "بلوک خودرو ندارد"}
              {selected.invoice_profile.extras.length > 0 && (
                <>
                  {" "}
                  و فیلدهای اختصاصی آن عبارت‌اند از:{" "}
                  {selected.invoice_profile.extras
                    .map((extra) => extra.label)
                    .join("، ")}
                  .
                </>
              )}
            </p>
            <p className="text-xs text-slate-400 mt-2">
              کاتالوگ آغازین قالب (خدمات/کالاهای آماده) هنگام ساخت کسب‌وکار
              ساخته می‌شود؛ با دکمهٔ زیر می‌توانید اقلام جاافتاده را دوباره
              اضافه کنید — اقلام موجود و قیمت‌هایشان دست نمی‌خورند.
            </p>
            <button
              onClick={applyCatalog}
              className="mt-3 px-4 py-2.5 bg-slate-600 hover:bg-slate-500 text-white text-sm rounded-xl transition-all"
            >
              اعمال کاتالوگ قالب
            </button>
            {catalogMsg && (
              <p className="text-xs text-emerald-300 mt-2">{catalogMsg}</p>
            )}
          </Section>

          <Section title={`مهاجرت از محاسب‌پرو — ${selected.name}`} icon="🚚">
            <p className="text-sm text-slate-300">
              فایل پشتیبان محاسب‌پرو (JSON و بدون رمز) را انتخاب کنید؛ مشتری‌ها،
              خدمات، پرسنل و فاکتورها با اقلامشان به این کسب‌وکار منتقل می‌شوند.
              فاکتورهایی که شماره‌شان در این کسب‌وکار هست رد می‌شوند و مشتری
              تکراری (با کد ملی یا تلفن یکسان) دوباره ساخته نمی‌شود — پس
              می‌توانید مهاجرت را با خیال راحت تکرار کنید.
            </p>
            <label className="inline-block mt-3 px-4 py-2.5 bg-blue-600 hover:bg-blue-500 text-white text-sm rounded-xl transition-all cursor-pointer">
              {importing
                ? "در حال مهاجرت…"
                : "انتخاب فایل پشتیبان و شروع مهاجرت"}
              <input
                type="file"
                accept=".json,application/json"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) importLegacyFile(file);
                  e.target.value = "";
                }}
              />
            </label>
            {importMsg && (
              <p className="text-xs text-emerald-300 mt-2">{importMsg}</p>
            )}
          </Section>

          <Section title={`سال‌های مالی — ${selected.name}`} icon="📅">
            <div className="space-y-2 mb-4">
              {years.length === 0 && (
                <p className="text-slate-400 text-sm">سال مالی ثبت نشده است.</p>
              )}
              {years.map((year) => (
                <div
                  key={year.id}
                  className="flex items-center justify-between gap-3 bg-slate-700/30 rounded-xl px-4 py-2.5 text-sm"
                >
                  <span className="text-white">{year.title}</span>
                  <span className="text-slate-400 text-xs">
                    {year.start_date} تا {year.end_date}
                    {year.is_current && " · جاری"}
                    {year.is_closed && " · بسته"}
                  </span>
                  {year.is_closed ? (
                    <button
                      onClick={() => reopenYear(year)}
                      className="px-3 py-1.5 bg-amber-600/20 border border-amber-500/30 hover:bg-amber-600/30 text-amber-300 text-xs rounded-lg transition-all"
                    >
                      بازگشایی
                    </button>
                  ) : (
                    <button
                      onClick={() => closeYear(year)}
                      className="px-3 py-1.5 bg-slate-600/40 border border-slate-500/30 hover:bg-slate-600/60 text-slate-200 text-xs rounded-lg transition-all"
                    >
                      بستن سال مالی
                    </button>
                  )}
                </div>
              ))}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
              <F label="عنوان">
                <input
                  className={inp}
                  value={yearForm.title}
                  onChange={(e) =>
                    setYearForm({ ...yearForm, title: e.target.value })
                  }
                  placeholder="سال مالی ۱۴۰۶"
                />
              </F>
              <F label="شروع (میلادی)">
                <input
                  type="date"
                  className={inp}
                  value={yearForm.start_date}
                  onChange={(e) =>
                    setYearForm({ ...yearForm, start_date: e.target.value })
                  }
                />
              </F>
              <F label="پایان (میلادی)">
                <input
                  type="date"
                  className={inp}
                  value={yearForm.end_date}
                  onChange={(e) =>
                    setYearForm({ ...yearForm, end_date: e.target.value })
                  }
                />
              </F>
              <div className="flex items-end">
                <button
                  onClick={addYear}
                  disabled={
                    !yearForm.title ||
                    !yearForm.start_date ||
                    !yearForm.end_date
                  }
                  className="px-4 py-2.5 bg-slate-600 hover:bg-slate-500 disabled:opacity-40 text-white text-sm rounded-xl transition-all w-full"
                >
                  افزودن سال مالی
                </button>
              </div>
            </div>
          </Section>

          <Section title="اعضا و نقش‌ها" icon="👥">
            <p className="text-slate-400 text-sm leading-7">
              مدیریت اعضای این کسب‌وکار به صفحهٔ «مدیریت کاربران» منتقل شده است؛
              نقش‌های هر شغل (فروشنده، انباردار، حسابدار، اپراتور و…) و دسترسی
              هر نقش همان‌جا دیده و ویرایش می‌شود.
            </p>
            <Link
              to="/users"
              className="inline-block mt-3 px-4 py-2.5 bg-slate-600 hover:bg-slate-500 text-white text-sm rounded-xl transition-all"
            >
              رفتن به مدیریت کاربران
            </Link>
          </Section>
        </>
      )}
    </div>
  );
};
