"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useSession } from "@/components/auth/session-provider";

type AcademicYear = {
  id: string;
  name: string;
  is_current: boolean;
};

type CollectionPeriod = {
  period: string;
  collected_amount: number;
  refund_amount: number;
  net_amount: number;
};

type ClassCollection = {
  class_id: string | null;
  class_name: string;
  fee_demand: number;
  collected_amount: number;
  refund_amount: number;
  net_amount: number;
  outstanding_amount: number;
  overdue_amount: number;
};

type InstallmentCollection = {
  installment_number: number;
  fee_demand: number;
  collected_amount: number;
  refund_amount: number;
  net_amount: number;
  outstanding_amount: number;
};

type FeeCollection = {
  fee_demand: number;
  outstanding_amount: number;
  collected_amount: number;
  refund_amount: number;
  net_collection: number;
};

type PendingFee = {
  invoice_id: string;
  invoice_number: string;
  admission_number: string;
  student_name: string;
  class_name: string;
  academic_year: string;
  installment_number: number;
  due_date: string;
  paid_amount: number;
  outstanding_amount: number;
  status: string;
};

type PendingFees = {
  total: number;
  limit: number;
  offset: number;
  items: PendingFee[];
};

type FailedPayment = {
  attempt_id: string;
  payment_id: string;
  student_name: string;
  admission_number: string;
  amount: number;
  attempted_at: string;
  failure_reason: string | null;
};

type StudentLedger = {
  invoice_id: string;
  invoice_number: string;
  academic_year: string;
  class_name: string;
  installment_number: number;
  due_date: string;
  fee_demand: number;
  adjustments: number;
  collected_amount: number;
  refund_amount: number;
  paid_amount: number;
  outstanding_amount: number;
  status: string;
};

type StudentLedgerReport = {
  student_id: string;
  admission_number: string;
  student_name: string;
  entries: StudentLedger[];
};

type ReportData = {
  collection: FeeCollection;
  daily: CollectionPeriod[];
  classes: ClassCollection[];
  installments: InstallmentCollection[];
  pending: PendingFees;
  failed: FailedPayment[];
};

const reportRoles = ["SUPER_ADMIN", "ACCOUNTANT"];

function dateInputValue(value: Date): string {
  const local = new Date(value.getTime() - value.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
}

function formatPaise(amount: number): string {
  const rupees = Math.floor(Math.abs(amount) / 100);
  const paise = (Math.abs(amount) % 100).toString().padStart(2, "0");
  return `${amount < 0 ? "-" : ""}₹${new Intl.NumberFormat("en-IN").format(rupees)}.${paise}`;
}

async function responseError(response: Response): Promise<Error> {
  const body = (await response.json().catch(() => null)) as
    | { detail?: string }
    | null;
  return new Error(body?.detail ?? `Request failed (${response.status})`);
}

function queryString(values: Record<string, string>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value) params.set(key, value);
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

function AmountCell({ amount }: { amount: number }) {
  return <span className="whitespace-nowrap font-medium">{formatPaise(amount)}</span>;
}

export default function ReportsPage() {
  const { apiFetch, user } = useSession();
  const [years, setYears] = useState<AcademicYear[]>([]);
  const [yearId, setYearId] = useState("");
  const [allYears, setAllYears] = useState(false);
  const [fromDate, setFromDate] = useState(() =>
    dateInputValue(new Date(Date.now() - 29 * 24 * 60 * 60 * 1000)),
  );
  const [toDate, setToDate] = useState(() => dateInputValue(new Date()));
  const [report, setReport] = useState<ReportData | null>(null);
  const [studentId, setStudentId] = useState("");
  const [ledger, setLedger] = useState<StudentLedgerReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function loadYears() {
      try {
        const response = await apiFetch("/academic-years");
        if (!response.ok) throw await responseError(response);
        const result = (await response.json()) as AcademicYear[];
        if (!active) return;
        setYears(result);
        setYearId(result.find((year) => year.is_current)?.id ?? result[0]?.id ?? "");
      } catch (reason) {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to load academic years.");
        }
      }
    }
    void loadYears();
    return () => {
      active = false;
    };
  }, [apiFetch]);

  async function loadReports() {
    setLoading(true);
    setError("");
    setLedger(null);
    const yearFilter: Record<string, string> = allYears
      ? {}
      : { academic_year_id: yearId };
    const common = { ...yearFilter };
    const collectionFilter = {
      ...common,
      from_date: fromDate,
      to_date: toDate,
    };
    try {
      const [collectionResponse, dailyResponse, classResponse, installmentResponse, pendingResponse, failedResponse] =
        await Promise.all([
          apiFetch(`/reports/fee-collection${queryString(collectionFilter)}`),
          apiFetch(
            `/reports/daily-collection${queryString({
              ...common,
              from_date: fromDate,
              to_date: toDate,
            })}`,
          ),
          apiFetch(`/reports/class-wise-collection${queryString(common)}`),
          apiFetch(`/reports/installment-wise-collection${queryString(common)}`),
          apiFetch(
            `/reports/pending-fees${queryString({ ...common, limit: "50", offset: "0" })}`,
          ),
          apiFetch(
            `/reports/failed-payments${queryString({ ...common, limit: "20", offset: "0" })}`,
          ),
        ]);
      const responses = [
        collectionResponse,
        dailyResponse,
        classResponse,
        installmentResponse,
        pendingResponse,
        failedResponse,
      ];
      const failedResponseItem = responses.find((response) => !response.ok);
      if (failedResponseItem) throw await responseError(failedResponseItem);
      const [collection, daily, classes, installments, pending, failed] = await Promise.all(
        responses.map((response) => response.json()),
      ) as [FeeCollection, CollectionPeriod[], ClassCollection[], InstallmentCollection[], PendingFees, FailedPayment[]];
      setReport({ collection, daily, classes, installments, pending, failed });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load reports.");
    } finally {
      setLoading(false);
    }
  }

  async function exportCsv() {
    setExporting(true);
    setError("");
    try {
      const filters = {
        ...(allYears ? {} : { academic_year_id: yearId }),
        from_date: fromDate,
        to_date: toDate,
      };
      const response = await apiFetch(
        `/reports/fee-collection/export${queryString(filters)}`,
      );
      if (!response.ok) throw await responseError(response);
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = "fee-collection.csv";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to export report.");
    } finally {
      setExporting(false);
    }
  }

  async function loadStudentLedger() {
    const normalizedId = studentId.trim();
    if (!normalizedId) {
      setError("Enter a student ID to view the ledger.");
      return;
    }
    setError("");
    setLedger(null);
    try {
      const response = await apiFetch(
        `/reports/student-ledger${queryString({
          student_id: normalizedId,
          ...(allYears ? {} : { academic_year_id: yearId }),
        })}`,
      );
      if (!response.ok) throw await responseError(response);
      setLedger((await response.json()) as StudentLedgerReport);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load student ledger.");
    }
  }

  if (!user || !reportRoles.includes(user.role)) {
    return (
      <section>
        <h1 className="text-2xl font-semibold">Reports unavailable</h1>
        <p className="mt-2 text-sm text-zinc-600">
          Financial reports are restricted to administrators and accountants.
        </p>
        <Link className="mt-4 inline-block text-sm text-blue-700 underline" href="/dashboard">
          Return to dashboard
        </Link>
      </section>
    );
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <Link className="text-sm text-blue-700 underline" href="/dashboard">
            Dashboard
          </Link>
          <h1 className="mt-2 text-2xl font-semibold">Financial reports</h1>
        </div>
        <button
          className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium disabled:opacity-50 dark:border-zinc-700"
          disabled={exporting}
          onClick={() => void exportCsv()}
          type="button"
        >
          {exporting ? "Preparing CSV…" : "Export collection CSV"}
        </button>
      </div>

      <form
        className="grid gap-3 rounded-lg border border-zinc-200 bg-white p-4 sm:grid-cols-2 xl:grid-cols-5 dark:border-zinc-800 dark:bg-zinc-900"
        onSubmit={(event) => {
          event.preventDefault();
          void loadReports();
        }}
      >
        <label className="text-sm">
          Academic year
          <select
            className="mt-1 block w-full rounded-md border border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700"
            disabled={allYears}
            onChange={(event) => setYearId(event.target.value)}
            value={yearId}
          >
            {years.map((year) => (
              <option className="text-zinc-900" key={year.id} value={year.id}>
                {year.name}{year.is_current ? " (current)" : ""}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          From
          <input
            className="mt-1 block w-full rounded-md border border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700"
            onChange={(event) => setFromDate(event.target.value)}
            type="date"
            value={fromDate}
          />
        </label>
        <label className="text-sm">
          To
          <input
            className="mt-1 block w-full rounded-md border border-zinc-300 bg-transparent px-3 py-2 dark:border-zinc-700"
            onChange={(event) => setToDate(event.target.value)}
            type="date"
            value={toDate}
          />
        </label>
        <label className="flex items-center gap-2 self-end pb-2 text-sm">
          <input
            checked={allYears}
            onChange={(event) => setAllYears(event.target.checked)}
            type="checkbox"
          />
          All academic years
        </label>
        <button
          className="self-end rounded-md bg-blue-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          disabled={loading || (!allYears && !yearId)}
          type="submit"
        >
          {loading ? "Loading…" : "Apply filters"}
        </button>
      </form>

      {error && (
        <p aria-live="polite" className="rounded-md border border-red-300 p-4 text-sm text-red-800">
          {error}
        </p>
      )}

      {report ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
            {[
              ["Fee demand", report.collection.fee_demand],
              ["Collected", report.collection.collected_amount],
              ["Refunded", report.collection.refund_amount],
              ["Net collection", report.collection.net_collection],
              ["Outstanding", report.collection.outstanding_amount],
            ].map(([label, amount]) => (
              <article
                className="rounded-lg border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900"
                key={label}
              >
                <p className="text-sm text-zinc-600 dark:text-zinc-400">{label}</p>
                <p className="mt-2 text-xl font-semibold">{formatPaise(Number(amount))}</p>
              </article>
            ))}
          </div>

          <section className="rounded-lg border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
            <h2 className="font-semibold">Collection by day</h2>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[35rem] text-left text-sm">
                <thead className="border-b text-xs uppercase text-zinc-500">
                  <tr>
                    <th className="p-2">Date</th>
                    <th className="p-2">Collected</th>
                    <th className="p-2">Refunded</th>
                    <th className="p-2">Net</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                  {report.daily.map((row) => (
                    <tr key={row.period}>
                      <td className="p-2">{row.period}</td>
                      <td className="p-2"><AmountCell amount={row.collected_amount} /></td>
                      <td className="p-2"><AmountCell amount={row.refund_amount} /></td>
                      <td className="p-2"><AmountCell amount={row.net_amount} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <div className="grid gap-4 xl:grid-cols-2">
            <section className="rounded-lg border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
              <h2 className="font-semibold">Class-wise collection</h2>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b text-xs uppercase text-zinc-500">
                    <tr><th className="p-2">Class</th><th className="p-2">Demand</th><th className="p-2">Net collection</th><th className="p-2">Outstanding</th></tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                    {report.classes.map((row) => (
                      <tr key={row.class_id ?? row.class_name}>
                        <td className="p-2">{row.class_name}</td>
                        <td className="p-2"><AmountCell amount={row.fee_demand} /></td>
                        <td className="p-2"><AmountCell amount={row.net_amount} /></td>
                        <td className="p-2"><AmountCell amount={row.outstanding_amount} /></td>
                      </tr>
                    ))}
                    {!report.classes.length && <tr><td className="p-2 text-zinc-500" colSpan={4}>No fee invoices found.</td></tr>}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="rounded-lg border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
              <h2 className="font-semibold">Installment-wise collection</h2>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b text-xs uppercase text-zinc-500">
                    <tr><th className="p-2">Installment</th><th className="p-2">Demand</th><th className="p-2">Net collection</th><th className="p-2">Outstanding</th></tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                    {report.installments.map((row) => (
                      <tr key={row.installment_number}>
                        <td className="p-2">{row.installment_number}</td>
                        <td className="p-2"><AmountCell amount={row.fee_demand} /></td>
                        <td className="p-2"><AmountCell amount={row.net_amount} /></td>
                        <td className="p-2"><AmountCell amount={row.outstanding_amount} /></td>
                      </tr>
                    ))}
                    {!report.installments.length && <tr><td className="p-2 text-zinc-500" colSpan={4}>No installments found.</td></tr>}
                  </tbody>
                </table>
              </div>
            </section>
          </div>

          <section className="rounded-lg border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
            <h2 className="font-semibold">Pending fees ({report.pending.total})</h2>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[50rem] text-left text-sm">
                <thead className="border-b text-xs uppercase text-zinc-500">
                  <tr><th className="p-2">Student</th><th className="p-2">Class</th><th className="p-2">Invoice</th><th className="p-2">Due date</th><th className="p-2">Status</th><th className="p-2">Outstanding</th></tr>
                </thead>
                <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                  {report.pending.items.map((row) => (
                    <tr key={row.invoice_id}>
                      <td className="p-2">{row.student_name}<span className="block text-xs text-zinc-500">{row.admission_number}</span></td>
                      <td className="p-2">{row.class_name}</td>
                      <td className="p-2">{row.invoice_number} · #{row.installment_number}</td>
                      <td className="p-2">{row.due_date}</td>
                      <td className="p-2">{row.status}</td>
                      <td className="p-2"><AmountCell amount={row.outstanding_amount} /></td>
                    </tr>
                  ))}
                  {!report.pending.items.length && <tr><td className="p-2 text-zinc-500" colSpan={6}>No outstanding invoices for these filters.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>

          <section className="rounded-lg border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
            <h2 className="font-semibold">Failed payment attempts</h2>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[36rem] text-left text-sm">
                <thead className="border-b text-xs uppercase text-zinc-500">
                  <tr><th className="p-2">Student</th><th className="p-2">Amount</th><th className="p-2">Attempted</th><th className="p-2">Failure</th></tr>
                </thead>
                <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                  {report.failed.map((row) => (
                    <tr key={row.attempt_id}>
                      <td className="p-2">{row.student_name} · {row.admission_number}</td>
                      <td className="p-2"><AmountCell amount={row.amount} /></td>
                      <td className="p-2">{new Date(row.attempted_at).toLocaleString("en-IN")}</td>
                      <td className="p-2">{row.failure_reason ?? "Not provided"}</td>
                    </tr>
                  ))}
                  {!report.failed.length && <tr><td className="p-2 text-zinc-500" colSpan={4}>No failed attempts for these filters.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : (
        <p className="rounded-md border border-zinc-200 p-4 text-sm text-zinc-600 dark:border-zinc-800">
          Select report filters and apply them to load financial data.
        </p>
      )}

      <section className="space-y-3 rounded-lg border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
        <div>
          <h2 className="font-semibold">Student ledger</h2>
          <p className="mt-1 text-sm text-zinc-500">
            Search by the student’s internal UUID. The ledger includes posted adjustments, captured allocations, processed refunds, and current balance.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            className="min-w-64 flex-1 rounded-md border border-zinc-300 bg-transparent px-3 py-2 text-sm dark:border-zinc-700"
            onChange={(event) => setStudentId(event.target.value)}
            placeholder="Student ID"
            value={studentId}
          />
          <button
            className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium dark:border-zinc-700"
            onClick={() => void loadStudentLedger()}
            type="button"
          >
            Load ledger
          </button>
        </div>
        {ledger && (
          <div className="overflow-x-auto">
            <h3 className="mb-2 text-sm font-medium">
              {ledger.student_name} · {ledger.admission_number}
            </h3>
            <table className="w-full min-w-[48rem] text-left text-sm">
              <thead className="border-b text-xs uppercase text-zinc-500">
                <tr><th className="p-2">Academic year</th><th className="p-2">Invoice</th><th className="p-2">Due</th><th className="p-2">Demand</th><th className="p-2">Net paid</th><th className="p-2">Outstanding</th><th className="p-2">Status</th></tr>
              </thead>
              <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                {ledger.entries.map((row) => (
                  <tr key={row.invoice_id}>
                    <td className="p-2">{row.academic_year} · {row.class_name}</td>
                    <td className="p-2">{row.invoice_number} · #{row.installment_number}</td>
                    <td className="p-2">{row.due_date}</td>
                    <td className="p-2"><AmountCell amount={row.fee_demand} /></td>
                    <td className="p-2"><AmountCell amount={row.paid_amount} /></td>
                    <td className="p-2"><AmountCell amount={row.outstanding_amount} /></td>
                    <td className="p-2">{row.status}</td>
                  </tr>
                ))}
                {!ledger.entries.length && <tr><td className="p-2 text-zinc-500" colSpan={7}>No invoices found.</td></tr>}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </section>
  );
}
