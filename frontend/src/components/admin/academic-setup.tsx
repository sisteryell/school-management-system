"use client";

import { useEffect, useState, type FormEvent } from "react";

import { useSession } from "@/components/auth/session-provider";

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
  display_order: number;
  is_active: boolean;
};

type SchoolSection = {
  id: string;
  class_id: string;
  name: string;
  is_active: boolean;
};

type Tab = "academic-years" | "classes" | "sections";

const tabs: { value: Tab; label: string; createLabel: string; description: string }[] = [
  {
    value: "academic-years",
    label: "Academic years",
    createLabel: "academic year",
    description: "Set school-year dates and the current year.",
  },
  {
    value: "classes",
    label: "Classes",
    createLabel: "class",
    description: "Configure class names and display order.",
  },
  {
    value: "sections",
    label: "Sections",
    createLabel: "section",
    description: "Create class sections and control availability.",
  },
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

export function AcademicSetup() {
  const { user, apiFetch } = useSession();
  const [activeTab, setActiveTab] = useState<Tab>("academic-years");
  const [years, setYears] = useState<AcademicYear[]>([]);
  const [classes, setClasses] = useState<SchoolClass[]>([]);
  const [sections, setSections] = useState<SchoolSection[]>([]);
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [loadError, setLoadError] = useState("");
  const [formError, setFormError] = useState("");
  const [notice, setNotice] = useState("");
  const [name, setName] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [isCurrent, setIsCurrent] = useState(false);
  const [displayOrder, setDisplayOrder] = useState("0");
  const [isActive, setIsActive] = useState(true);
  const [classId, setClassId] = useState("");

  useEffect(() => {
    let active = true;

    async function loadSetup() {
      try {
        const responses = await Promise.all([
          apiFetch("/academic-years"),
          apiFetch("/classes?include_inactive=true"),
          apiFetch("/sections?include_inactive=true"),
        ]);
        const failed = responses.find((response) => !response.ok);
        if (failed) throw await responseError(failed);
        const [yearResult, classResult, sectionResult] = await Promise.all(
          responses.map((response) => response.json()),
        ) as [AcademicYear[], SchoolClass[], SchoolSection[]];
        if (active) {
          setYears(yearResult);
          setClasses(classResult);
          setSections(sectionResult);
          setLoadError("");
          setClassId((current) => current || classResult.find((item) => item.is_active)?.id || "");
        }
      } catch (reason) {
        if (active) {
          setLoadError(
            reason instanceof Error ? reason.message : "Unable to load academic setup.",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void loadSetup();
    return () => {
      active = false;
    };
  }, [apiFetch, refresh]);

  function resetForm() {
    setEditingId(null);
    setName("");
    setStartDate("");
    setEndDate("");
    setIsCurrent(false);
    setDisplayOrder("0");
    setIsActive(true);
    setClassId(classes.find((item) => item.is_active)?.id ?? "");
    setFormError("");
  }

  function chooseTab(tab: Tab) {
    setActiveTab(tab);
    resetForm();
    setNotice("");
  }

  function editYear(year: AcademicYear) {
    setEditingId(year.id);
    setName(year.name);
    setStartDate(year.start_date);
    setEndDate(year.end_date);
    setIsCurrent(year.is_current);
    setFormError("");
    setNotice("");
  }

  function editClass(item: SchoolClass) {
    setEditingId(item.id);
    setName(item.name);
    setDisplayOrder(String(item.display_order));
    setIsActive(item.is_active);
    setFormError("");
    setNotice("");
  }

  function editSection(item: SchoolSection) {
    setEditingId(item.id);
    setName(item.name);
    setClassId(item.class_id);
    setIsActive(item.is_active);
    setFormError("");
    setNotice("");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setFormError("");
    setNotice("");

    let path: string;
    let payload: Record<string, string | number | boolean>;
    if (activeTab === "academic-years") {
      if (endDate <= startDate) {
        setFormError("The academic year end date must be after its start date.");
        setSaving(false);
        return;
      }
      path = editingId ? `/academic-years/${editingId}` : "/academic-years";
      payload = { name: name.trim(), start_date: startDate, end_date: endDate, is_current: isCurrent };
    } else if (activeTab === "classes") {
      path = editingId ? `/classes/${editingId}` : "/classes";
      payload = editingId
        ? { name: name.trim(), display_order: Number(displayOrder), is_active: isActive }
        : { name: name.trim(), display_order: Number(displayOrder) };
    } else {
      if (!editingId && !classId) {
        setFormError("Create an active class before adding a section.");
        setSaving(false);
        return;
      }
      path = editingId ? `/sections/${editingId}` : "/sections";
      payload = editingId
        ? { name: name.trim(), is_active: isActive }
        : { name: name.trim(), class_id: classId };
    }

    try {
      const response = await apiFetch(path, {
        method: editingId ? "PATCH" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!response.ok) throw await responseError(response);
      setNotice(
        `${activeTab === "academic-years" ? "Academic year" : activeTab === "classes" ? "Class" : "Section"} ${
          editingId ? "updated" : "created"
        } successfully.`,
      );
      resetForm();
      setLoading(true);
      setRefresh((current) => current + 1);
    } catch (reason) {
      setFormError(
        reason instanceof Error ? reason.message : "Unable to save this record.",
      );
    } finally {
      setSaving(false);
    }
  }

  if (user?.role !== "SUPER_ADMIN" && user?.role !== "ADMIN") {
    return (
      <section className="rounded-3xl border border-red-200 bg-white p-8">
        <h1 className="text-2xl font-bold text-red-950">Academic setup</h1>
        <p className="mt-2 text-sm text-stone-600">
          Only school administrators can change academic years, classes, and sections.
        </p>
      </section>
    );
  }

  const activeTabInfo = tabs.find((tab) => tab.value === activeTab) ?? tabs[0];

  return (
    <section className="space-y-6">
      <header className="rounded-3xl bg-red-950 px-6 py-7 text-white sm:px-8">
        <p className="text-xs font-bold uppercase tracking-[0.22em] text-amber-300">
          School administration
        </p>
        <h1 className="mt-3 text-3xl font-bold tracking-tight">Academic setup</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-red-100/80">
          Set up school years, classes, and sections. These records are used when
          enrolling students and building fee structures.
        </p>
      </header>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
        <section className="rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-7">
          <div className="mb-5">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-red-800">
              Academic configuration
            </p>
            <h2 className="mt-2 text-xl font-bold text-stone-900">{activeTabInfo.label}</h2>
            <p className="mt-1 text-sm leading-6 text-stone-600">{activeTabInfo.description}</p>
          </div>

          <div className="mb-6 flex flex-wrap gap-2" role="tablist" aria-label="Academic setup areas">
            {tabs.map((tab) => (
              <button
                aria-selected={activeTab === tab.value}
                className={`rounded-full px-3.5 py-2 text-xs font-semibold transition ${
                  activeTab === tab.value
                    ? "bg-red-900 text-white"
                    : "bg-stone-100 text-stone-600 hover:bg-stone-200"
                }`}
                key={tab.value}
                onClick={() => chooseTab(tab.value)}
                role="tab"
                type="button"
              >
                {tab.label}
              </button>
            ))}
          </div>

          <form className="space-y-4" onSubmit={handleSubmit}>
            {activeTab === "academic-years" && (
              <>
                <label className={labelClass}>
                  Academic year name
                  <input
                    className={fieldClass}
                    maxLength={32}
                    onChange={(event) => setName(event.target.value)}
                    required
                    value={name}
                  />
                </label>
                <div className="grid gap-4 sm:grid-cols-2">
                  <label className={labelClass}>
                    Start date
                    <input
                      className={fieldClass}
                      onChange={(event) => setStartDate(event.target.value)}
                      required
                      type="date"
                      value={startDate}
                    />
                  </label>
                  <label className={labelClass}>
                    End date
                    <input
                      className={fieldClass}
                      onChange={(event) => setEndDate(event.target.value)}
                      required
                      type="date"
                      value={endDate}
                    />
                  </label>
                </div>
                <label className="flex items-center gap-3 rounded-xl bg-[#fff9ed] px-4 py-3 text-sm font-medium text-stone-700">
                  <input
                    checked={isCurrent}
                    className="h-4 w-4 accent-red-900"
                    onChange={(event) => setIsCurrent(event.target.checked)}
                    type="checkbox"
                  />
                  Set as the current academic year
                </label>
              </>
            )}

            {activeTab === "classes" && (
              <>
                <label className={labelClass}>
                  Class name
                  <input
                    className={fieldClass}
                    maxLength={80}
                    onChange={(event) => setName(event.target.value)}
                    required
                    value={name}
                  />
                </label>
                <label className={labelClass}>
                  Display order
                  <input
                    className={fieldClass}
                    min={0}
                    onChange={(event) => setDisplayOrder(event.target.value)}
                    required
                    type="number"
                    value={displayOrder}
                  />
                </label>
                {editingId && (
                  <label className="flex items-center gap-3 rounded-xl bg-[#fff9ed] px-4 py-3 text-sm font-medium text-stone-700">
                    <input
                      checked={isActive}
                      className="h-4 w-4 accent-red-900"
                      onChange={(event) => setIsActive(event.target.checked)}
                      type="checkbox"
                    />
                    Class is active
                  </label>
                )}
              </>
            )}

            {activeTab === "sections" && (
              <>
                <label className={labelClass}>
                  Class
                  <select
                    className={fieldClass}
                    disabled={Boolean(editingId)}
                    onChange={(event) => setClassId(event.target.value)}
                    required
                    value={classId}
                  >
                    <option value="">Choose a class</option>
                    {classes
                      .filter((item) => item.is_active || item.id === classId)
                      .map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.name}
                        </option>
                      ))}
                  </select>
                </label>
                <label className={labelClass}>
                  Section name
                  <input
                    className={fieldClass}
                    maxLength={32}
                    onChange={(event) => setName(event.target.value)}
                    required
                    value={name}
                  />
                </label>
                {editingId && (
                  <label className="flex items-center gap-3 rounded-xl bg-[#fff9ed] px-4 py-3 text-sm font-medium text-stone-700">
                    <input
                      checked={isActive}
                      className="h-4 w-4 accent-red-900"
                      onChange={(event) => setIsActive(event.target.checked)}
                      type="checkbox"
                    />
                    Section is active
                  </label>
                )}
              </>
            )}

            {formError && (
              <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">
                {formError}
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
                {saving ? "Saving…" : editingId ? "Save changes" : `Create ${activeTabInfo.createLabel}`}
              </button>
              {editingId && (
                <button
                  className="rounded-xl border border-stone-300 px-4 py-3 text-sm font-semibold text-stone-700"
                  onClick={resetForm}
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
              <p className="text-xs font-bold uppercase tracking-[0.18em] text-red-800">
                Current setup
              </p>
              <h2 className="mt-2 text-xl font-bold text-stone-900">{activeTabInfo.label}</h2>
            </div>
            <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-900">
              {loading ? "Loading" : activeTab === "academic-years" ? years.length : activeTab === "classes" ? classes.length : sections.length}
            </span>
          </div>
          {loadError && (
            <div className="m-5 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800 sm:m-7">
              <p>{loadError}</p>
              <button
                className="mt-2 font-semibold underline underline-offset-2"
                onClick={() => {
                  setLoading(true);
                  setRefresh((current) => current + 1);
                }}
                type="button"
              >
                Try again
              </button>
            </div>
          )}

          {loading ? (
            <p className="px-5 py-10 text-sm text-stone-500 sm:px-7" role="status">
              Loading academic records…
            </p>
          ) : activeTab === "academic-years" ? (
            <ul className="divide-y divide-stone-100">
              {years.map((year) => (
                <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-7" key={year.id}>
                  <div>
                    <p className="font-semibold text-stone-900">{year.name}</p>
                    <p className="mt-1 text-xs text-stone-500">{year.start_date} – {year.end_date}</p>
                  </div>
                  <div className="flex items-center gap-3">
                    {year.is_current && (
                      <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800">
                        Current
                      </span>
                    )}
                    <button className="text-xs font-semibold text-red-900 hover:underline" onClick={() => editYear(year)} type="button">
                      Edit
                    </button>
                  </div>
                </li>
              ))}
              {!years.length && <li className="px-5 py-10 text-sm text-stone-500 sm:px-7">No academic years yet.</li>}
            </ul>
          ) : activeTab === "classes" ? (
            <ul className="divide-y divide-stone-100">
              {classes.map((item) => (
                <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-7" key={item.id}>
                  <div>
                    <p className="font-semibold text-stone-900">{item.name}</p>
                    <p className="mt-1 text-xs text-stone-500">Display order {item.display_order} · {item.is_active ? "Active" : "Inactive"}</p>
                  </div>
                  <button className="text-xs font-semibold text-red-900 hover:underline" onClick={() => editClass(item)} type="button">
                    Edit
                  </button>
                </li>
              ))}
              {!classes.length && <li className="px-5 py-10 text-sm text-stone-500 sm:px-7">No classes yet.</li>}
            </ul>
          ) : (
            <ul className="divide-y divide-stone-100">
              {sections.map((item) => {
                const parentClass = classes.find((schoolClass) => schoolClass.id === item.class_id);
                return (
                  <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-7" key={item.id}>
                    <div>
                      <p className="font-semibold text-stone-900">{parentClass?.name ?? "Unknown class"} · {item.name}</p>
                      <p className="mt-1 text-xs text-stone-500">{item.is_active ? "Active" : "Inactive"}</p>
                    </div>
                    <button className="text-xs font-semibold text-red-900 hover:underline" onClick={() => editSection(item)} type="button">
                      Edit
                    </button>
                  </li>
                );
              })}
              {!sections.length && <li className="px-5 py-10 text-sm text-stone-500 sm:px-7">No sections yet.</li>}
            </ul>
          )}
        </section>
      </div>
    </section>
  );
}
