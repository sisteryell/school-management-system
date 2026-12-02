"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useSession } from "@/components/auth/session-provider";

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

type PaymentMethodCollection = {
  payment_method: string;
  collected_amount: number;
  refund_amount: number;
  net_amount: number;
};

type ReportDashboardData = {
  academic_year_id: string | null;
  active_students: number;
  fee_demand: number;
  collected_amount: number;
  refund_amount: number;
  net_collection: number;
  outstanding_amount: number;
  overdue_amount: number;
  today_collection: number;
  month_collection: number;
  failed_transactions: number;
  class_wise_collection: ClassCollection[];
  installment_wise_collection: InstallmentCollection[];
  payment_methods: PaymentMethodCollection[];
  daily_collection: CollectionPeriod[];
  monthly_collection: CollectionPeriod[];
};

function formatCount(value: number): string {
  return value.toLocaleString("en-IN");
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

function MetricCard({
  label,
  value,
  detail,
}: {
  label: string;
  value: string;
  detail?: string;
}) {
  return (
    <article className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
      <p className="text-sm font-medium text-stone-600">{label}</p>
      <p className="mt-2 text-2xl font-bold tracking-tight text-red-950">{value}</p>
      {detail && <p className="mt-1 text-xs text-zinc-500">{detail}</p>}
    </article>
  );
}

function CollectionBars({
  title,
  periods,
}: {
  title: string;
  periods: CollectionPeriod[];
}) {
  const maxAmount = Math.max(1, ...periods.map((period) => period.net_amount));
  return (
    <section className="rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6">
      <h2 className="font-bold text-stone-900">{title}</h2>
      {!periods.length ? (
        <p className="mt-4 text-sm text-zinc-500">No collection data for this period.</p>
      ) : (
        <ul className="mt-4 space-y-3">
          {periods.map((period) => (
            <li
              aria-label={`${period.period}: ${formatPaise(period.net_amount)} net collection`}
              className="grid grid-cols-[5.5rem_1fr_auto] items-center gap-3 text-xs"
              key={period.period}
            >
              <span className="truncate text-stone-600">
                {period.period}
              </span>
              <span className="h-2 overflow-hidden rounded-full bg-zinc-100 dark:bg-zinc-800">
                <span
                  className="block h-full rounded-full bg-red-800"
                  style={{
                    width: `${Math.min(100, Math.max(0, (period.net_amount / maxAmount) * 100))}%`,
                  }}
                />
              </span>
              <span className="font-medium">{formatPaise(period.net_amount)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function FinancialDashboard() {
  const { apiFetch } = useSession();
  const [report, setReport] = useState<ReportDashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function loadDashboard() {
      try {
        const response = await apiFetch("/reports/dashboard");
        if (!response.ok) throw await responseError(response);
        const data = (await response.json()) as ReportDashboardData;
        if (active) setReport(data);
      } catch (reason) {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to load reports.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadDashboard();
    return () => {
      active = false;
    };
  }, [apiFetch]);

  if (loading) {
    return     <p className="rounded-2xl border border-stone-200 bg-white p-5 text-sm text-stone-600 shadow-sm" role="status">
      Loading financial dashboard…
    </p>;
  }
  if (error) {
    return (
      <p className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800" role="alert">
        {error}
      </p>
    );
  }
  if (!report) return null;

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 rounded-3xl bg-red-950 px-6 py-7 text-white shadow-sm sm:px-8">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.22em] text-amber-300">
            School finance
          </p>
          <h1 className="mt-3 text-3xl font-bold tracking-tight">Financial dashboard</h1>
          <p className="mt-1 text-sm text-red-100/80">
            {report.academic_year_id
              ? "Current academic year"
              : "All academic years"}
          </p>
        </div>
        <Link
          className="rounded-xl bg-amber-300 px-4 py-2.5 text-sm font-bold text-red-950 transition hover:bg-amber-200"
          href="/dashboard/reports"
        >
          View reports and export
        </Link>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Active students" value={formatCount(report.active_students)} />
        <MetricCard label="Fee demand" value={formatPaise(report.fee_demand)} />
        <MetricCard
          label="Net collection"
          value={formatPaise(report.net_collection)}
          detail={`${formatPaise(report.refund_amount)} refunded`}
        />
        <MetricCard label="Outstanding" value={formatPaise(report.outstanding_amount)} />
        <MetricCard label="Overdue" value={formatPaise(report.overdue_amount)} />
        <MetricCard label="Today's collection" value={formatPaise(report.today_collection)} />
        <MetricCard label="This month's collection" value={formatPaise(report.month_collection)} />
        <MetricCard label="Failed attempts" value={formatCount(report.failed_transactions)} />
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <CollectionBars title="Daily net collections (30 days)" periods={report.daily_collection} />
        <CollectionBars title="Monthly net collections" periods={report.monthly_collection} />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <section className="rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6">
          <h2 className="font-bold text-stone-900">Class-wise collection</h2>
          {report.class_wise_collection.length ? (
            <ul className="mt-3 divide-y divide-zinc-200 text-sm dark:divide-zinc-800">
              {report.class_wise_collection.map((row) => (
                <li className="flex justify-between gap-3 py-2" key={row.class_id ?? row.class_name}>
                  <span>{row.class_name}</span>
                  <span className="text-right">
                    <span className="block font-medium">{formatPaise(row.net_amount)}</span>
                    <span className="text-xs text-zinc-500">
                      Due {formatPaise(row.outstanding_amount)}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-zinc-500">No fee invoices yet.</p>
          )}
        </section>

        <section className="rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6">
          <h2 className="font-bold text-stone-900">Installment-wise collection</h2>
          {report.installment_wise_collection.length ? (
            <ul className="mt-3 divide-y divide-zinc-200 text-sm dark:divide-zinc-800">
              {report.installment_wise_collection.map((row) => (
                <li className="flex justify-between gap-3 py-2" key={row.installment_number}>
                  <span>Installment {row.installment_number}</span>
                  <span className="text-right">
                    <span className="block font-medium">{formatPaise(row.net_amount)}</span>
                    <span className="text-xs text-zinc-500">
                      Due {formatPaise(row.outstanding_amount)}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-zinc-500">No installment data yet.</p>
          )}
        </section>

        <section className="rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6">
          <h2 className="font-bold text-stone-900">Payment methods</h2>
          {report.payment_methods.length ? (
            <ul className="mt-3 divide-y divide-zinc-200 text-sm dark:divide-zinc-800">
              {report.payment_methods.map((row) => (
                <li className="flex justify-between gap-3 py-2" key={row.payment_method}>
                  <span>{row.payment_method}</span>
                  <span className="text-right">
                    <span className="block font-medium">{formatPaise(row.net_amount)}</span>
                    <span className="text-xs text-zinc-500">
                      Refunded {formatPaise(row.refund_amount)}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-zinc-500">No captured payments yet.</p>
          )}
        </section>
      </div>
    </section>
  );
}
