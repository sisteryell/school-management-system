"use client";

import { useEffect, useState, type FormEvent } from "react";

import { useSession } from "@/components/auth/session-provider";

type Student = { id: string; admission_number: string; first_name: string; last_name: string };
type AcademicYear = { id: string; name: string };
type FeeStructure = {
  id: string;
  academic_year_id: string;
  class_id: string;
  name: string;
  total_amount: number;
  is_active: boolean;
};
type Adjustment = {
  id: string;
  adjustment_type: string;
  amount: number;
  reason: string;
  created_at: string;
};
type Assignment = {
  id: string;
  student_id: string;
  academic_year_id: string;
  fee_structure_id: string;
  total_amount: number;
  discount_amount: number;
  net_amount: number;
  status: string;
  adjustments: Adjustment[];
};
type Invoice = {
  id: string;
  invoice_number: string;
  student_id: string;
  installment_name: string;
  fee_assignment_id: string;
  installment_number: number;
  due_date: string;
  total_amount: number;
  paid_amount: number;
  outstanding_amount: number;
  status: string;
  adjustments: Adjustment[];
};
type AdjustmentType = "DISCOUNT" | "SCHOLARSHIP" | "WAIVER" | "CORRECTION" | "LATE_FINE";

const assignmentAdjustmentTypes: AdjustmentType[] = ["DISCOUNT", "SCHOLARSHIP", "WAIVER", "CORRECTION"];
const invoiceAdjustmentTypes: AdjustmentType[] = [...assignmentAdjustmentTypes, "LATE_FINE"];
const fieldClass =
  "mt-1.5 w-full rounded-xl border border-stone-300 bg-white px-3.5 py-3 text-sm text-stone-900 outline-none focus:border-red-800 focus:ring-4 focus:ring-red-800/10";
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
  return `₹${new Intl.NumberFormat("en-IN").format(rupees)}.${(amount % 100).toString().padStart(2, "0")}`;
}

export function FeeOperations() {
  const { user, apiFetch } = useSession();
  const [students, setStudents] = useState<Student[]>([]);
  const [years, setYears] = useState<AcademicYear[]>([]);
  const [structures, setStructures] = useState<FeeStructure[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [studentId, setStudentId] = useState("");
  const [structureId, setStructureId] = useState("");
  const [assignmentAdjustmentId, setAssignmentAdjustmentId] = useState("");
  const [invoiceId, setInvoiceId] = useState("");
  const [invoiceAction, setInvoiceAction] = useState<"adjust" | "cancel">("adjust");
  const [assignmentAdjustmentType, setAssignmentAdjustmentType] =
    useState<AdjustmentType>("DISCOUNT");
  const [invoiceAdjustmentType, setInvoiceAdjustmentType] =
    useState<AdjustmentType>("LATE_FINE");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [cancelReason, setCancelReason] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const responses = await Promise.all([
          apiFetch("/fees/students?limit=100"),
          apiFetch("/academic-years"),
          apiFetch("/fees/structures?include_inactive=true"),
          apiFetch("/fees/assignments?limit=100"),
          apiFetch("/fees/invoices?limit=100"),
        ]);
        const failed = responses.find((response) => !response.ok);
        if (failed) throw await responseError(failed);
        const [studentRows, yearRows, structureRows, assignmentRows, invoiceRows] =
          await Promise.all(responses.map((response) => response.json())) as [
            Student[],
            AcademicYear[],
            FeeStructure[],
            Assignment[],
            Invoice[],
          ];
        if (!active) return;
        setStudents(studentRows);
        setYears(yearRows);
        setStructures(structureRows);
        setAssignments(assignmentRows);
        setInvoices(invoiceRows);
        setError("");
      } catch (reasonValue) {
        if (active) setError(reasonValue instanceof Error ? reasonValue.message : "Unable to load fee records.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [apiFetch, refresh]);

  const studentName = (id: string) => {
    const student = students.find((item) => item.id === id);
    return student ? `${student.first_name} ${student.last_name} · ${student.admission_number}` : id;
  };
  const structureName = (id: string) =>
    structures.find((item) => item.id === id)?.name ?? "Fee structure";
  const assignedStructureIds = new Set(
    assignments
      .filter((item) => item.student_id === studentId && item.status === "ACTIVE")
      .map((item) => item.fee_structure_id),
  );
  const availableStructures = structures.filter(
    (item) => item.is_active && !assignedStructureIds.has(item.id),
  );

  async function createAssignment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch("/fees/assignments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ student_id: studentId, fee_structure_id: structureId }),
      });
      if (!response.ok) throw await responseError(response);
      setNotice("Fee assigned. You can now assign another fee structure for this student.");
      setStructureId("");
      setLoading(true);
      setRefresh((value) => value + 1);
    } catch (reasonValue) {
      setError(reasonValue instanceof Error ? reasonValue.message : "Unable to assign this fee structure.");
    } finally {
      setSaving(false);
    }
  }

  async function createAssignmentAdjustment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const paise = parsePaise(amount);
    if (!assignmentAdjustmentId || paise === null) {
      setError("Choose an assignment and enter a positive amount with up to two decimal places.");
      return;
    }
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch(`/fees/assignments/${assignmentAdjustmentId}/adjustments`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          adjustment_type: assignmentAdjustmentType,
          amount: paise,
          reason: reason.trim(),
        }),
      });
      if (!response.ok) throw await responseError(response);
      setNotice("Audited assignment adjustment recorded.");
      setAmount("");
      setReason("");
      setLoading(true);
      setRefresh((value) => value + 1);
    } catch (reasonValue) {
      setError(reasonValue instanceof Error ? reasonValue.message : "Unable to record assignment adjustment.");
    } finally {
      setSaving(false);
    }
  }

  async function generateInvoices(id: string) {
    if (!window.confirm("Generate the installment invoices for this assignment?")) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch("/fees/invoices/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fee_assignment_id: id }),
      });
      if (!response.ok) throw await responseError(response);
      const created = (await response.json()) as Invoice[];
      setNotice(`${created.length} installment invoice${created.length === 1 ? "" : "s"} ready.`);
      setLoading(true);
      setRefresh((value) => value + 1);
    } catch (reasonValue) {
      setError(reasonValue instanceof Error ? reasonValue.message : "Unable to generate invoices.");
    } finally {
      setSaving(false);
    }
  }

  async function submitInvoiceAction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!invoiceId) {
      setError("Select an invoice first.");
      return;
    }
    if (invoiceAction === "adjust" && parsePaise(amount) === null) {
      setError("Enter a positive adjustment amount with up to two decimal places.");
      return;
    }
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = invoiceAction === "adjust"
        ? await apiFetch(`/fees/invoices/${invoiceId}/adjustments`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              adjustment_type: invoiceAdjustmentType,
              amount: parsePaise(amount),
              reason: reason.trim(),
            }),
          })
        : await apiFetch(`/fees/invoices/${invoiceId}/cancel`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ reason: cancelReason.trim() }),
          });
      if (!response.ok) throw await responseError(response);
      setNotice(invoiceAction === "adjust" ? "Audited invoice adjustment recorded." : "Invoice cancelled; its history was retained.");
      setAmount("");
      setReason("");
      setCancelReason("");
      setLoading(true);
      setRefresh((value) => value + 1);
    } catch (reasonValue) {
      setError(reasonValue instanceof Error ? reasonValue.message : "Unable to update invoice.");
    } finally {
      setSaving(false);
    }
  }

  if (!["SUPER_ADMIN", "ACCOUNTANT"].includes(user?.role ?? "")) {
    return <p className="rounded-2xl border border-red-200 bg-white p-6 text-sm text-stone-700">Fee assignments and invoices are restricted to authorized accounting staff.</p>;
  }

  return (
    <section className="space-y-6">
      <header className="rounded-3xl bg-red-950 px-6 py-7 text-white sm:px-8">
        <p className="text-xs font-bold uppercase tracking-[0.2em] text-amber-300">Fee administration</p>
        <h1 className="mt-3 text-3xl font-bold">Assignments and invoices</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-red-100/80">Assign multiple fee structures to an actively enrolled student in the matching academic year. Use one structure with 12 installments for monthly fees, and separate one-installment structures for competition or other extra fees.</p>
      </header>
      {(error || notice) && <p className={`rounded-xl border px-4 py-3 text-sm ${error ? "border-red-200 bg-red-50 text-red-800" : "border-emerald-200 bg-emerald-50 text-emerald-800"}`} role={error ? "alert" : "status"}>{error || notice}</p>}

      <div className="grid items-start gap-6 xl:grid-cols-2">
        <section className="rounded-3xl border border-stone-200 bg-white p-5 sm:p-7">
          <h2 className="text-xl font-bold">Create fee assignment</h2>
          <p className="mt-1 text-sm leading-6 text-stone-500">Assign structures one at a time; each can only be assigned once while active. The student must have an active enrollment matching the structure&apos;s class and year. Amounts use rupees here and integer paise in the ledger.</p>
          <form className="mt-5 space-y-4" onSubmit={createAssignment}>
            <label className={labelClass}>Student<select className={fieldClass} required value={studentId} onChange={(e) => { setStudentId(e.target.value); setStructureId(""); }}><option value="">Choose student</option>{students.map((item) => <option key={item.id} value={item.id}>{studentName(item.id)}</option>)}</select></label>
            <label className={labelClass}>Fee structure<select className={fieldClass} required value={structureId} onChange={(e) => setStructureId(e.target.value)}><option value="">Choose an unassigned active fee structure</option>{availableStructures.map((item) => <option key={item.id} value={item.id}>{years.find((year) => year.id === item.academic_year_id)?.name ?? "Year"} · {item.name} · {formatPaise(item.total_amount)}</option>)}</select></label>
            {studentId && !availableStructures.length && <p className="text-sm text-stone-500">No unassigned active fee structures are available. Add a structure in Fee setup or choose another student.</p>}
            <button className="w-full rounded-xl bg-red-900 px-4 py-3 text-sm font-bold text-white disabled:opacity-60" disabled={saving || !studentId || !structureId} type="submit">{saving ? "Saving…" : "Assign fee structure"}</button>
          </form>
        </section>

        <section className="rounded-3xl border border-stone-200 bg-white p-5 sm:p-7">
          <h2 className="text-xl font-bold">Record assignment adjustment</h2>
          <p className="mt-1 text-sm leading-6 text-stone-500">Discounts and scholarships must be recorded before invoices are generated. Adjustments are immutable and audited.</p>
          <form className="mt-5 space-y-4" onSubmit={createAssignmentAdjustment}>
            <label className={labelClass}>Assignment<select className={fieldClass} required value={assignmentAdjustmentId} onChange={(e) => setAssignmentAdjustmentId(e.target.value)}><option value="">Choose assignment</option>{assignments.filter((item) => item.status === "ACTIVE").map((item) => <option key={item.id} value={item.id}>{studentName(item.student_id)} · {structureName(item.fee_structure_id)}</option>)}</select></label>
            <label className={labelClass}>Adjustment type<select className={fieldClass} value={assignmentAdjustmentType} onChange={(e) => setAssignmentAdjustmentType(e.target.value as AdjustmentType)}>{assignmentAdjustmentTypes.map((value) => <option key={value}>{value}</option>)}</select></label>
            <label className={labelClass}>Amount in rupees<input className={fieldClass} inputMode="decimal" placeholder="0.00" required value={amount} onChange={(e) => setAmount(e.target.value)} /></label>
            <label className={labelClass}>Reason<textarea className={`${fieldClass} min-h-20`} maxLength={300} required value={reason} onChange={(e) => setReason(e.target.value)} /></label>
            <button className="w-full rounded-xl border border-red-900 px-4 py-3 text-sm font-bold text-red-900 disabled:opacity-60" disabled={saving} type="submit">Record adjustment</button>
          </form>
        </section>
      </div>

      <section className="overflow-hidden rounded-3xl border border-stone-200 bg-white">
        <div className="border-b border-stone-100 px-5 py-5"><h2 className="text-xl font-bold">Fee assignments</h2><p className="mt-1 text-xs text-stone-500">Showing the most recent 100 records; assignments keep their original structure and adjustments.</p></div>
        {loading ? <p className="p-6 text-sm text-stone-500">Loading fee assignments…</p> : <ul className="divide-y divide-stone-100">{assignments.map((item) => <li className="flex flex-wrap items-center justify-between gap-4 px-5 py-4" key={item.id}><div><p className="font-semibold">{studentName(item.student_id)}</p><p className="text-xs text-stone-500">{years.find((year) => year.id === item.academic_year_id)?.name ?? "Academic year"} · {structureName(item.fee_structure_id)} · {item.status}</p><p className="mt-1 text-xs text-stone-600">Gross {formatPaise(item.total_amount)} · Credits {formatPaise(item.discount_amount)} · Net {formatPaise(item.net_amount)}</p>{item.adjustments.map((change) => <p className="mt-1 text-xs text-stone-500" key={change.id}>{change.adjustment_type} {formatPaise(change.amount)} · {change.reason}</p>)}</div><button className="rounded-xl border border-red-900 px-3 py-2 text-xs font-semibold text-red-900 disabled:opacity-50" disabled={saving || item.status !== "ACTIVE"} onClick={() => void generateInvoices(item.id)} type="button">Generate invoices</button></li>)}{!assignments.length && <li className="p-6 text-sm text-stone-500">No fee assignments found.</li>}</ul>}
      </section>

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,0.7fr)]">
        <section className="overflow-hidden rounded-3xl border border-stone-200 bg-white">
          <div className="border-b border-stone-100 px-5 py-5"><h2 className="text-xl font-bold">Invoices</h2><p className="mt-1 text-xs text-stone-500">Outstanding balances are derived from confirmed allocations and adjustments.</p></div>
          {loading ? <p className="p-6 text-sm text-stone-500">Loading invoices…</p> : <ul className="divide-y divide-stone-100">          {invoices.map((item) => <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-4" key={item.id}><div><p className="font-semibold">{item.invoice_number} · {item.installment_name}</p><p className="text-xs text-stone-500">{studentName(item.student_id)} · Due {item.due_date} · {item.status}</p><p className="mt-1 text-xs text-stone-600">Total {formatPaise(item.total_amount)} · Paid {formatPaise(item.paid_amount)} · Outstanding {formatPaise(item.outstanding_amount)}</p></div><button className="text-xs font-semibold text-red-900 underline" onClick={() => { setInvoiceId(item.id); setInvoiceAction("adjust"); setInvoiceAdjustmentType("LATE_FINE"); setError(""); }} type="button">Adjust</button></li>)}{!invoices.length && <li className="p-6 text-sm text-stone-500">No invoices found.</li>}</ul>}
        </section>

        <section className="rounded-3xl border border-stone-200 bg-white p-5 sm:p-7">
          <h2 className="text-xl font-bold">Invoice actions</h2>
          <form className="mt-5 space-y-4" onSubmit={submitInvoiceAction}>
            <label className={labelClass}>Invoice<select className={fieldClass} required value={invoiceId} onChange={(e) => setInvoiceId(e.target.value)}><option value="">Choose invoice</option>{invoices.map((item) => <option key={item.id} value={item.id}>{item.invoice_number} · {studentName(item.student_id)} · {item.status}</option>)}</select></label>
            <div className="flex gap-4 text-sm"><label className="flex items-center gap-2"><input checked={invoiceAction === "adjust"} onChange={() => { setInvoiceAction("adjust"); setInvoiceAdjustmentType("LATE_FINE"); }} type="radio" />Adjustment</label><label className="flex items-center gap-2"><input checked={invoiceAction === "cancel"} onChange={() => setInvoiceAction("cancel")} type="radio" />Cancel</label></div>
            {invoiceAction === "adjust" ? <>
              <label className={labelClass}>Type<select className={fieldClass} value={invoiceAdjustmentType} onChange={(e) => setInvoiceAdjustmentType(e.target.value as AdjustmentType)}>{invoiceAdjustmentTypes.map((value) => <option key={value}>{value}</option>)}</select></label>
              <label className={labelClass}>Amount in rupees<input className={fieldClass} inputMode="decimal" placeholder="0.00" required value={amount} onChange={(e) => setAmount(e.target.value)} /></label>
              <label className={labelClass}>Reason<textarea className={`${fieldClass} min-h-20`} maxLength={300} required value={reason} onChange={(e) => setReason(e.target.value)} /></label>
            </> : <label className={labelClass}>Cancellation reason<textarea className={`${fieldClass} min-h-20`} maxLength={300} required value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} /></label>}
            <button className="w-full rounded-xl bg-red-900 px-4 py-3 text-sm font-bold text-white disabled:opacity-60" disabled={saving || !invoiceId} type="submit">{saving ? "Saving…" : invoiceAction === "adjust" ? "Record invoice adjustment" : "Cancel invoice"}</button>
          </form>
          {invoiceId && <div className="mt-6 border-t border-stone-100 pt-4"><h3 className="text-sm font-bold">Adjustment history</h3><ul className="mt-2 space-y-2">{(invoices.find((item) => item.id === invoiceId)?.adjustments ?? []).map((item) => <li className="text-xs text-stone-600" key={item.id}>{item.adjustment_type} · {formatPaise(item.amount)} · {item.reason}</li>)}{!(invoices.find((item) => item.id === invoiceId)?.adjustments.length) && <li className="text-xs text-stone-500">No invoice adjustments.</li>}</ul></div>}
        </section>
      </div>
    </section>
  );
}
