"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";

import { useSession } from "@/components/auth/session-provider";

type FeeCategory = {
  id: string;
  name: string;
  description: string | null;
  is_active: boolean;
};

type AcademicYear = {
  id: string;
  name: string;
  start_date: string;
  end_date: string;
  is_current: boolean;
};

type SchoolClass = {
  id: string;
  name: string;
  is_active: boolean;
};

type StructureItem = {
  id: string;
  fee_category_id: string;
  amount: number;
  description: string | null;
  fee_category: FeeCategory;
};

type Installment = {
  id: string;
  installment_number: number;
  name: string;
  due_date: string;
  amount: number;
};

type FeeStructure = {
  id: string;
  academic_year_id: string;
  class_id: string;
  name: string;
  total_amount: number;
  is_active: boolean;
  items: StructureItem[];
  installments: Installment[];
};

type ItemDraft = {
  fee_category_id: string;
  amount: string;
  description: string;
};

type InstallmentDraft = {
  name: string;
  due_date: string;
  amount: string;
};

type Tab = "categories" | "structures";

const tabs: { value: Tab; label: string }[] = [
  { value: "categories", label: "Fee categories" },
  { value: "structures", label: "Fee structures" },
];

const fieldClass =
  "mt-1.5 w-full rounded-xl border border-stone-300 bg-white px-3.5 py-3 text-sm text-stone-900 outline-none transition focus:border-red-800 focus:ring-4 focus:ring-red-800/10";
const labelClass = "block text-sm font-semibold text-stone-700";

async function responseError(response: Response): Promise<Error> {
  const body = (await response.json().catch(() => null)) as
    | { detail?: string | { msg?: string }[] }
    | null;
  if (typeof body?.detail === "string") return new Error(body.detail);
  if (Array.isArray(body?.detail)) {
    return new Error(body.detail.map((issue) => issue.msg).filter(Boolean).join(" "));
  }
  return new Error(`Request failed (${response.status})`);
}

function parsePaise(value: string): number | null {
  const normalized = value.trim();
  if (!/^\d+(?:\.\d{0,2})?$/.test(normalized)) return null;
  const [whole, fraction = ""] = normalized.split(".");
  const amount = Number(whole) * 100 + Number((fraction + "00").slice(0, 2));
  return Number.isSafeInteger(amount) && amount > 0 ? amount : null;
}

function formatPaise(amount: number): string {
  const rupees = Math.floor(amount / 100);
  const paise = (amount % 100).toString().padStart(2, "0");
  return `₹${new Intl.NumberFormat("en-IN").format(rupees)}.${paise}`;
}

function amountInput(amount: number): string {
  return `${Math.floor(amount / 100)}.${(amount % 100).toString().padStart(2, "0")}`;
}

export function FeeStructureManager() {
  const { user, apiFetch } = useSession();
  const [activeTab, setActiveTab] = useState<Tab>("structures");
  const [categories, setCategories] = useState<FeeCategory[]>([]);
  const [years, setYears] = useState<AcademicYear[]>([]);
  const [classes, setClasses] = useState<SchoolClass[]>([]);
  const [structures, setStructures] = useState<FeeStructure[]>([]);
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [updatingId, setUpdatingId] = useState<string | null>(null);
  const [loadError, setLoadError] = useState("");
  const [formError, setFormError] = useState("");
  const [notice, setNotice] = useState("");

  const [categoryId, setCategoryId] = useState<string | null>(null);
  const [categoryName, setCategoryName] = useState("");
  const [categoryDescription, setCategoryDescription] = useState("");
  const [categoryError, setCategoryError] = useState("");

  const [structureId, setStructureId] = useState<string | null>(null);
  const [structureName, setStructureName] = useState("");
  const [academicYearId, setAcademicYearId] = useState("");
  const [classId, setClassId] = useState("");
  const [items, setItems] = useState<ItemDraft[]>([
    { fee_category_id: "", amount: "", description: "" },
  ]);
  const [installments, setInstallments] = useState<InstallmentDraft[]>([
    { name: "Installment 1", due_date: "", amount: "" },
  ]);

  useEffect(() => {
    let active = true;

    async function loadFeeSetup() {
      try {
        const responses = await Promise.all([
          apiFetch("/fees/categories?include_inactive=true"),
          apiFetch("/fees/structures?include_inactive=true"),
          apiFetch("/academic-years"),
          apiFetch("/classes?include_inactive=true"),
        ]);
        const failed = responses.find((response) => !response.ok);
        if (failed) throw await responseError(failed);
        const [categoryResult, structureResult, yearResult, classResult] =
          await Promise.all(responses.map((response) => response.json())) as [
            FeeCategory[],
            FeeStructure[],
            AcademicYear[],
            SchoolClass[],
          ];
        if (active) {
          setCategories(categoryResult);
          setStructures(structureResult);
          setYears(yearResult);
          setClasses(classResult);
          setAcademicYearId(
            (current) => current || yearResult.find((year) => year.is_current)?.id || yearResult[0]?.id || "",
          );
          setClassId(
            (current) => current || classResult.find((item) => item.is_active)?.id || "",
          );
          setLoadError("");
        }
      } catch (reason) {
        if (active) {
          setLoadError(
            reason instanceof Error ? reason.message : "Unable to load fee setup.",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void loadFeeSetup();
    return () => {
      active = false;
    };
  }, [apiFetch, refresh]);

  const selectedYear = years.find((year) => year.id === academicYearId);
  const categoryTotal = useMemo(
    () => items.reduce((total, item) => total + (parsePaise(item.amount) ?? 0), 0),
    [items],
  );
  const installmentTotal = useMemo(
    () =>
      installments.reduce(
        (total, installment) => total + (parsePaise(installment.amount) ?? 0),
        0,
      ),
    [installments],
  );
  const validStructure =
    Boolean(
      structureName.trim() &&
        academicYearId &&
        classId &&
        items.length &&
        installments.length &&
        items.every((item) => item.fee_category_id && parsePaise(item.amount) !== null) &&
        installments.every(
          (installment) =>
            installment.name.trim() &&
            installment.due_date &&
            parsePaise(installment.amount) !== null,
        ) &&
        new Set(items.map((item) => item.fee_category_id)).size === items.length &&
        categoryTotal === installmentTotal,
    ) && Boolean(selectedYear);

  function resetCategoryForm() {
    setCategoryId(null);
    setCategoryName("");
    setCategoryDescription("");
    setCategoryError("");
  }

  function resetStructureForm() {
    setStructureId(null);
    setStructureName("");
    setAcademicYearId(
      years.find((year) => year.is_current)?.id ?? years[0]?.id ?? "",
    );
    setClassId(classes.find((item) => item.is_active)?.id ?? "");
    setItems([{ fee_category_id: "", amount: "", description: "" }]);
    setInstallments([{ name: "Installment 1", due_date: "", amount: "" }]);
    setFormError("");
  }

  async function saveCategory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setCategoryError("");
    setNotice("");
    try {
      const response = await apiFetch(
        categoryId ? `/fees/categories/${categoryId}` : "/fees/categories",
        {
          method: categoryId ? "PATCH" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: categoryName.trim(),
            description: categoryDescription.trim() || null,
          }),
        },
      );
      if (!response.ok) throw await responseError(response);
      setNotice(categoryId ? "Fee category updated." : "Fee category created.");
      resetCategoryForm();
      setLoading(true);
      setRefresh((current) => current + 1);
    } catch (reason) {
      setCategoryError(
        reason instanceof Error ? reason.message : "Unable to save fee category.",
      );
    } finally {
      setSaving(false);
    }
  }

  function editCategory(category: FeeCategory) {
    setActiveTab("categories");
    setCategoryId(category.id);
    setCategoryName(category.name);
    setCategoryDescription(category.description ?? "");
    setCategoryError("");
    setNotice("");
  }

  async function toggleCategory(category: FeeCategory) {
    setUpdatingId(category.id);
    setCategoryError("");
    try {
      const response = await apiFetch(`/fees/categories/${category.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: !category.is_active }),
      });
      if (!response.ok) throw await responseError(response);
      const updated = (await response.json()) as FeeCategory;
      setCategories((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
    } catch (reason) {
      setCategoryError(
        reason instanceof Error ? reason.message : "Unable to change category status.",
      );
    } finally {
      setUpdatingId(null);
    }
  }

  function editStructure(structure: FeeStructure) {
    setActiveTab("structures");
    setStructureId(structure.id);
    setStructureName(structure.name);
    setAcademicYearId(structure.academic_year_id);
    setClassId(structure.class_id);
    setItems(
      structure.items.map((item) => ({
        fee_category_id: item.fee_category_id,
        amount: amountInput(item.amount),
        description: item.description ?? "",
      })),
    );
    setInstallments(
      structure.installments.map((installment) => ({
        name: installment.name,
        due_date: installment.due_date,
        amount: amountInput(installment.amount),
      })),
    );
    setFormError("");
    setNotice("");
  }

  async function saveStructure(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setFormError("");
    setNotice("");

    const invalidDueDate = installments.find(
      (installment) =>
        installment.due_date < (selectedYear?.start_date ?? "") ||
        installment.due_date > (selectedYear?.end_date ?? ""),
    );
    if (invalidDueDate) {
      setFormError("Every installment due date must fall within the selected academic year.");
      setSaving(false);
      return;
    }
    const dueDates = installments.map((item) => item.due_date);
    if (dueDates.some((date, index) => index > 0 && date < dueDates[index - 1])) {
      setFormError("Installment due dates must be in chronological order.");
      setSaving(false);
      return;
    }
    if (!validStructure) {
      setFormError(
        categoryTotal !== installmentTotal
          ? "Fee category amounts and installment amounts must have the same total."
          : "Complete every required field with a valid positive amount.",
      );
      setSaving(false);
      return;
    }

    try {
      const response = await apiFetch(
        structureId ? `/fees/structures/${structureId}` : "/fees/structures",
        {
          method: structureId ? "PUT" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: structureName.trim(),
            academic_year_id: academicYearId,
            class_id: classId,
            items: items.map((item) => ({
              fee_category_id: item.fee_category_id,
              amount: parsePaise(item.amount),
              description: item.description.trim() || null,
            })),
            installments: installments.map((item, index) => ({
              installment_number: index + 1,
              name: item.name.trim(),
              due_date: item.due_date,
              amount: parsePaise(item.amount),
            })),
          }),
        },
      );
      if (!response.ok) throw await responseError(response);
      setNotice(structureId ? "Fee structure updated." : "Fee structure created.");
      resetStructureForm();
      setLoading(true);
      setRefresh((current) => current + 1);
    } catch (reason) {
      setFormError(
        reason instanceof Error ? reason.message : "Unable to save fee structure.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function toggleStructure(structure: FeeStructure) {
    setUpdatingId(structure.id);
    setLoadError("");
    try {
      const response = await apiFetch(`/fees/structures/${structure.id}/activation`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: !structure.is_active }),
      });
      if (!response.ok) throw await responseError(response);
      const updated = (await response.json()) as FeeStructure;
      setStructures((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
    } catch (reason) {
      setLoadError(
        reason instanceof Error ? reason.message : "Unable to change fee structure status.",
      );
    } finally {
      setUpdatingId(null);
    }
  }

  if (!["SUPER_ADMIN", "ACCOUNTANT"].includes(user?.role ?? "")) {
    return (
      <section className="rounded-3xl border border-red-200 bg-white p-8">
        <h1 className="text-2xl font-bold text-red-950">Fee setup</h1>
        <p className="mt-2 text-sm text-stone-600">
          Fee categories and fee structures are restricted to authorized school staff.
        </p>
      </section>
    );
  }

  return (
    <section className="space-y-6">
      <header className="rounded-3xl bg-red-950 px-6 py-7 text-white sm:px-8">
        <p className="text-xs font-bold uppercase tracking-[0.22em] text-amber-300">
          Fee management
        </p>
        <h1 className="mt-3 text-3xl font-bold tracking-tight">Fee setup</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-red-100/80">
          Build class fee schedules from categories and dated installments. Totals
          are entered and sent as integer paise; the backend validates them again.
        </p>
      </header>

      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Fee setup sections">
        {tabs.map((tab) => (
          <button
            aria-selected={activeTab === tab.value}
            className={`rounded-full px-4 py-2.5 text-sm font-semibold transition ${
              activeTab === tab.value
                ? "bg-red-900 text-white"
                : "border border-stone-300 bg-white text-stone-700 hover:border-red-800 hover:text-red-900"
            }`}
            key={tab.value}
            onClick={() => {
              setActiveTab(tab.value);
              setNotice("");
            }}
            role="tab"
            type="button"
          >
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === "categories" ? (
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,0.75fr)_minmax(0,1.25fr)]">
          <section className="rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-7">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-red-800">
              {categoryId ? "Edit category" : "New category"}
            </p>
            <h2 className="mt-2 text-xl font-bold text-stone-900">
              {categoryId ? "Update fee category" : "Create fee category"}
            </h2>
            <p className="mt-1 text-sm leading-6 text-stone-600">
              Once used in a fee structure, a category cannot be edited. Deactivate
              it if it is no longer needed; past fee records remain intact.
            </p>
            <form className="mt-5 space-y-4" onSubmit={saveCategory}>
              <label className={labelClass}>
                Category name
                <input
                  className={fieldClass}
                  maxLength={80}
                  onChange={(event) => setCategoryName(event.target.value)}
                  required
                  value={categoryName}
                />
              </label>
              <label className={labelClass}>
                Description <span className="font-normal text-stone-500">· optional</span>
                <textarea
                  className={`${fieldClass} min-h-24 resize-y`}
                  maxLength={300}
                  onChange={(event) => setCategoryDescription(event.target.value)}
                  value={categoryDescription}
                />
              </label>
              {categoryError && (
                <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">
                  {categoryError}
                </p>
              )}
              {notice && (
                <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800" role="status">
                  {notice}
                </p>
              )}
              <div className="flex gap-2">
                <button
                  className="flex-1 rounded-xl bg-red-900 px-4 py-3 text-sm font-bold text-white transition hover:bg-red-950 disabled:opacity-60"
                  disabled={saving}
                  type="submit"
                >
                  {saving ? "Saving…" : categoryId ? "Save changes" : "Create category"}
                </button>
                {categoryId && (
                  <button
                    className="rounded-xl border border-stone-300 px-4 py-3 text-sm font-semibold text-stone-700"
                    onClick={resetCategoryForm}
                    type="button"
                  >
                    Cancel
                  </button>
                )}
              </div>
            </form>
          </section>

          <section className="overflow-hidden rounded-3xl border border-stone-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-stone-100 px-5 py-5 sm:px-7">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.18em] text-red-800">Directory</p>
                <h2 className="mt-2 text-xl font-bold text-stone-900">Categories</h2>
              </div>
              <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-900">
                {loading ? "Loading" : categories.length}
              </span>
            </div>
            {loadError && <p className="m-5 rounded-xl bg-red-50 p-4 text-sm text-red-800">{loadError}</p>}
            {loading ? (
              <p className="px-5 py-10 text-sm text-stone-500 sm:px-7" role="status">Loading categories…</p>
            ) : (
              <ul className="divide-y divide-stone-100">
                {categories.map((category) => (
                  <li className="flex flex-wrap items-start gap-3 px-5 py-4 sm:px-7" key={category.id}>
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold text-stone-900">{category.name}</p>
                      {category.description && <p className="mt-1 text-sm text-stone-500">{category.description}</p>}
                    </div>
                    <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${category.is_active ? "bg-emerald-50 text-emerald-800" : "bg-stone-100 text-stone-600"}`}>
                      {category.is_active ? "Active" : "Inactive"}
                    </span>
                    <div className="flex w-full gap-4 pl-1 sm:w-auto">
                      <button className="text-xs font-semibold text-red-900 hover:underline" onClick={() => editCategory(category)} type="button">
                        Edit
                      </button>
                      <button
                        className="text-xs font-semibold text-stone-600 hover:text-red-900 disabled:opacity-50"
                        disabled={updatingId === category.id}
                        onClick={() => void toggleCategory(category)}
                        type="button"
                      >
                        {updatingId === category.id ? "Saving…" : category.is_active ? "Deactivate" : "Activate"}
                      </button>
                    </div>
                  </li>
                ))}
                {!categories.length && <li className="px-5 py-10 text-sm text-stone-500 sm:px-7">Create the first fee category to continue.</li>}
              </ul>
            )}
          </section>
        </div>
      ) : (
        <div className="grid items-start gap-6 2xl:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)]">
          <section className="rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-7">
            <div className="mb-5">
              <p className="text-xs font-bold uppercase tracking-[0.18em] text-red-800">
                {structureId ? "Edit fee structure" : "New fee structure"}
              </p>
              <h2 className="mt-2 text-xl font-bold text-stone-900">
                {structureId ? "Update schedule" : "Build a class fee schedule"}
              </h2>
              <p className="mt-1 text-sm leading-6 text-stone-600">
                Create the schedule before assigning it to students. Once assigned, structure details are locked.
              </p>
            </div>

            {years.length === 0 || !classes.some((item) => item.is_active) || !categories.some((item) => item.is_active) ? (
              <div className="mb-5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm leading-6 text-amber-950">
                Before creating a fee structure, add an academic year, an active class, and at least one active fee category under Academic setup and Fee categories.
              </div>
            ) : null}

            <form className="space-y-6" onSubmit={saveStructure}>
              <div className="grid gap-4 sm:grid-cols-2">
                <label className={labelClass}>
                  Academic year
                  <select
                    className={fieldClass}
                    onChange={(event) => setAcademicYearId(event.target.value)}
                    required
                    value={academicYearId}
                  >
                    <option value="">Choose year</option>
                    {years.map((year) => (
                      <option key={year.id} value={year.id}>
                        {year.name}{year.is_current ? " · Current" : ""}
                      </option>
                    ))}
                  </select>
                </label>
                <label className={labelClass}>
                  Class
                  <select
                    className={fieldClass}
                    onChange={(event) => setClassId(event.target.value)}
                    required
                    value={classId}
                  >
                    <option value="">Choose class</option>
                    {classes.filter((item) => item.is_active || item.id === classId).map((item) => (
                      <option key={item.id} value={item.id}>{item.name}</option>
                    ))}
                  </select>
                </label>
              </div>

              <label className={labelClass}>
                Structure name
                <input
                  className={fieldClass}
                  maxLength={100}
                  onChange={(event) => setStructureName(event.target.value)}
                  required
                  value={structureName}
                />
              </label>

              <div className="space-y-3">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <h3 className="text-sm font-bold text-stone-900">Fee categories and amounts</h3>
                    <p className="mt-1 text-xs text-stone-500">Amounts are entered in rupees and converted to integer paise.</p>
                  </div>
                  <button
                    className="rounded-lg border border-stone-300 px-3 py-2 text-xs font-semibold text-stone-700 hover:border-red-800 hover:text-red-900"
                    onClick={() => setItems((current) => [...current, { fee_category_id: "", amount: "", description: "" }])}
                    type="button"
                  >
                    Add fee item
                  </button>
                </div>
                {items.map((item, index) => (
                  <div className="grid gap-3 rounded-2xl bg-stone-50 p-3 sm:grid-cols-[1.2fr_0.8fr_auto]" key={`item-${index}`}>
                    <label className={labelClass}>
                      Category
                      <select
                        className={fieldClass}
                        onChange={(event) => setItems((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, fee_category_id: event.target.value } : row))}
                        required
                        value={item.fee_category_id}
                      >
                        <option value="">Choose category</option>
                        {categories.filter((category) => category.is_active || category.id === item.fee_category_id).map((category) => (
                          <option key={category.id} value={category.id}>{category.name}</option>
                        ))}
                      </select>
                    </label>
                    <label className={labelClass}>
                      Amount (₹)
                      <input
                        className={fieldClass}
                        inputMode="decimal"
                        onChange={(event) => setItems((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, amount: event.target.value } : row))}
                        placeholder="0.00"
                        required
                        value={item.amount}
                      />
                    </label>
                    <button
                      aria-label={`Remove fee item ${index + 1}`}
                      className="self-end rounded-lg px-3 py-3 text-xs font-semibold text-red-800 hover:bg-red-50 disabled:opacity-40"
                      disabled={items.length === 1}
                      onClick={() => setItems((current) => current.filter((_, rowIndex) => rowIndex !== index))}
                      type="button"
                    >
                      Remove
                    </button>
                    <label className={`${labelClass} sm:col-span-3`}>
                      Description <span className="font-normal text-stone-500">· optional</span>
                      <input
                        className={fieldClass}
                        maxLength={200}
                        onChange={(event) => setItems((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, description: event.target.value } : row))}
                        value={item.description}
                      />
                    </label>
                  </div>
                ))}
                <p className="text-right text-sm font-semibold text-stone-700">
                  Category total: {formatPaise(categoryTotal)}
                </p>
              </div>

              <div className="space-y-3">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <h3 className="text-sm font-bold text-stone-900">Installment schedule</h3>
                    <p className="mt-1 text-xs text-stone-500">
                      Dates must be chronological and within {selectedYear?.name ?? "the academic year"}.
                    </p>
                  </div>
                  <button
                    className="rounded-lg border border-stone-300 px-3 py-2 text-xs font-semibold text-stone-700 hover:border-red-800 hover:text-red-900"
                    onClick={() => setInstallments((current) => [...current, { name: `Installment ${current.length + 1}`, due_date: "", amount: "" }])}
                    type="button"
                  >
                    Add installment
                  </button>
                </div>
                {installments.map((installment, index) => (
                  <div className="grid gap-3 rounded-2xl bg-[#fff9ed] p-3 sm:grid-cols-3" key={`installment-${index}`}>
                    <label className={labelClass}>
                      Installment name
                      <input
                        className={fieldClass}
                        maxLength={80}
                        onChange={(event) => setInstallments((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, name: event.target.value } : row))}
                        required
                        value={installment.name}
                      />
                    </label>
                    <label className={labelClass}>
                      Due date
                      <input
                        className={fieldClass}
                        max={selectedYear?.end_date}
                        min={selectedYear?.start_date}
                        onChange={(event) => setInstallments((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, due_date: event.target.value } : row))}
                        required
                        type="date"
                        value={installment.due_date}
                      />
                    </label>
                    <div className="flex items-end gap-2">
                      <label className={`${labelClass} flex-1`}>
                        Amount (₹)
                        <input
                          className={fieldClass}
                          inputMode="decimal"
                          onChange={(event) => setInstallments((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, amount: event.target.value } : row))}
                          placeholder="0.00"
                          required
                          value={installment.amount}
                        />
                      </label>
                      <button
                        aria-label={`Remove installment ${index + 1}`}
                        className="mb-0.5 rounded-lg px-3 py-3 text-xs font-semibold text-red-800 hover:bg-red-50 disabled:opacity-40"
                        disabled={installments.length === 1}
                        onClick={() => setInstallments((current) => current.filter((_, rowIndex) => rowIndex !== index))}
                        type="button"
                      >
                        Remove
                      </button>
                    </div>
                  </div>
                ))}
                <div className="flex flex-wrap justify-between gap-2 text-sm">
                  <span className="text-stone-600">Installment total</span>
                  <span className={`font-semibold ${categoryTotal === installmentTotal ? "text-emerald-800" : "text-red-800"}`}>
                    {formatPaise(installmentTotal)}
                  </span>
                </div>
              </div>

              {formError && (
                <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">{formError}</p>
              )}
              {notice && (
                <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800" role="status">{notice}</p>
              )}
              <div className="flex gap-2">
                <button
                  className="flex-1 rounded-xl bg-red-900 px-4 py-3 text-sm font-bold text-white transition hover:bg-red-950 disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={saving || !validStructure}
                  type="submit"
                >
                  {saving ? "Saving…" : structureId ? "Save fee structure" : "Create fee structure"}
                </button>
                {structureId && (
                  <button className="rounded-xl border border-stone-300 px-4 py-3 text-sm font-semibold text-stone-700" onClick={resetStructureForm} type="button">
                    Cancel
                  </button>
                )}
              </div>
            </form>
          </section>

          <section className="overflow-hidden rounded-3xl border border-stone-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-stone-100 px-5 py-5 sm:px-7">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.18em] text-red-800">Fee schedules</p>
                <h2 className="mt-2 text-xl font-bold text-stone-900">Structures</h2>
              </div>
              <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-900">
                {loading ? "Loading" : structures.length}
              </span>
            </div>
            {loadError && (
              <div className="m-5 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
                <p>{loadError}</p>
                <button className="mt-2 font-semibold underline underline-offset-2" onClick={() => { setLoading(true); setRefresh((current) => current + 1); }} type="button">
                  Try again
                </button>
              </div>
            )}
            {loading ? (
              <p className="px-5 py-10 text-sm text-stone-500 sm:px-7" role="status">Loading fee structures…</p>
            ) : (
              <ul className="divide-y divide-stone-100">
                {structures.map((structure) => {
                  const year = years.find((item) => item.id === structure.academic_year_id);
                  const schoolClass = classes.find((item) => item.id === structure.class_id);
                  return (
                    <li className="px-5 py-5 sm:px-7" key={structure.id}>
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <p className="font-semibold text-stone-900">{structure.name}</p>
                          <p className="mt-1 text-xs text-stone-500">
                            {schoolClass?.name ?? "Class"} · {year?.name ?? "Academic year"} · {structure.installments.length} installments
                          </p>
                        </div>
                        <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${structure.is_active ? "bg-emerald-50 text-emerald-800" : "bg-stone-100 text-stone-600"}`}>
                          {structure.is_active ? "Active" : "Inactive"}
                        </span>
                      </div>
                      <p className="mt-3 text-lg font-bold text-red-950">{formatPaise(structure.total_amount)}</p>
                      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-stone-500">
                        {structure.items.map((item) => (
                          <span key={item.id}>{item.fee_category.name}: {formatPaise(item.amount)}</span>
                        ))}
                      </div>
                      <div className="mt-4 flex flex-wrap gap-4">
                        <button className="text-xs font-semibold text-red-900 hover:underline" onClick={() => editStructure(structure)} type="button">
                          Edit
                        </button>
                        <button
                          className="text-xs font-semibold text-stone-600 hover:text-red-900 disabled:opacity-50"
                          disabled={updatingId === structure.id}
                          onClick={() => void toggleStructure(structure)}
                          type="button"
                        >
                          {updatingId === structure.id ? "Saving…" : structure.is_active ? "Deactivate" : "Activate"}
                        </button>
                      </div>
                    </li>
                  );
                })}
                {!structures.length && <li className="px-5 py-10 text-sm text-stone-500 sm:px-7">Create a fee structure to define category totals and installment dates.</li>}
              </ul>
            )}
          </section>
        </div>
      )}
    </section>
  );
}
