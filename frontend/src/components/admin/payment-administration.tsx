"use client";

import { useEffect, useMemo, useState, type FormEvent } from "react";

import { useSession } from "@/components/auth/session-provider";

type PaymentAllocation = {
  id: string;
  invoice_id: string;
  invoice_number: string;
  amount_allocated: number;
};
type PaymentAttempt = {
  razorpay_payment_id: string | null;
  status: string;
  failure_reason: string | null;
  created_at: string;
};
type Payment = {
  id: string;
  student_id: string;
  amount: number;
  currency: "INR";
  payment_method: string;
  razorpay_order_id: string | null;
  razorpay_payment_id: string | null;
  status: string;
  paid_at: string | null;
  created_at: string;
  receipt_number: string | null;
  allocations: PaymentAllocation[];
  attempts: PaymentAttempt[];
};
type Refund = {
  id: string;
  payment_id: string;
  amount: number;
  status: string;
  reason: string;
  created_at: string;
  allocations: { payment_allocation_id: string; amount: number }[];
};
type FeeStudent = { id: string; admission_number: string; first_name: string; last_name: string };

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
  return `₹${new Intl.NumberFormat("en-IN").format(Math.floor(amount / 100))}.${(amount % 100).toString().padStart(2, "0")}`;
}

export function PaymentAdministration() {
  const { user, apiFetch } = useSession();
  const [payments, setPayments] = useState<Payment[]>([]);
  const [students, setStudents] = useState<FeeStudent[]>([]);
  const [refunds, setRefunds] = useState<Refund[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [allocationId, setAllocationId] = useState("");
  const [refundAmount, setRefundAmount] = useState("");
  const [refundReason, setRefundReason] = useState("");
  const [refundKey, setRefundKey] = useState("");
  const [refundFingerprint, setRefundFingerprint] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [paymentResponse, studentResponse] = await Promise.all([
          apiFetch("/payments/history?limit=100"),
          apiFetch("/fees/students?limit=100"),
        ]);
        if (!paymentResponse.ok) throw await responseError(paymentResponse);
        if (!studentResponse.ok) throw await responseError(studentResponse);
        const paymentRows = (await paymentResponse.json()) as Payment[];
        const studentRows = (await studentResponse.json()) as FeeStudent[];
        if (active) {
          setPayments(paymentRows);
          setStudents(studentRows);
          setError("");
        }
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : "Unable to load payment records.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [apiFetch, refresh]);

  const selectedPayment = payments.find((payment) => payment.id === selectedId);
  const selectedAllocation = selectedPayment?.allocations.find(
    (allocation) => allocation.id === allocationId,
  );
  const maxRefund = selectedAllocation?.amount_allocated ?? 0;
  const fingerprint = `${selectedId}|${allocationId}|${refundAmount}|${refundReason.trim()}`;
  const studentNames = useMemo(
    () => new Map(students.map((student) => [student.id, `${student.first_name} ${student.last_name} · ${student.admission_number}`])),
    [students],
  );

  useEffect(() => {
    let active = true;
    async function loadRefunds() {
      if (!selectedId) {
        setRefunds([]);
        return;
      }
      try {
        const response = await apiFetch(`/payments/${selectedId}/refunds`);
        if (!response.ok) throw await responseError(response);
        const rows = (await response.json()) as Refund[];
        if (active) setRefunds(rows);
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : "Unable to load refunds.");
      }
    }
    void loadRefunds();
    return () => {
      active = false;
    };
  }, [apiFetch, selectedId, refresh]);

  function choosePayment(id: string) {
    setSelectedId(id);
    setAllocationId("");
    setRefundAmount("");
    setRefundReason("");
    setRefundKey("");
    setRefundFingerprint("");
    setError("");
    setNotice("");
  }

  async function reconcile(payment: Payment) {
    setBusy(payment.id);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch(`/payments/${payment.id}/reconcile`, { method: "POST" });
      if (!response.ok) throw await responseError(response);
      const updated = (await response.json()) as Payment;
      setPayments((current) => current.map((item) => item.id === updated.id ? updated : item));
      setNotice(`Payment reconciliation finished: ${updated.status}.`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to reconcile payment.");
    } finally {
      setBusy("");
    }
  }

  async function createRefund(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const paise = parsePaise(refundAmount);
    if (!selectedPayment || !selectedAllocation || paise === null) {
      setError("Choose a payment allocation and enter a positive refund amount.");
      return;
    }
    if (paise > maxRefund) {
      setError(`Refund amount cannot exceed this allocation (${formatPaise(maxRefund)}).`);
      return;
    }
    const key = refundKey && refundFingerprint === fingerprint
      ? refundKey
      : crypto.randomUUID();
    setRefundKey(key);
    setRefundFingerprint(fingerprint);
    setBusy(selectedPayment.id);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch(`/payments/${selectedPayment.id}/refund`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          allocations: [{ payment_allocation_id: allocationId, amount: paise }],
          reason: refundReason.trim(),
          idempotency_key: key,
        }),
      });
      if (!response.ok) throw await responseError(response);
      setNotice("Refund request submitted to Razorpay. Its status will update after provider confirmation.");
      setRefundAmount("");
      setRefundReason("");
      setRefundKey("");
      setRefundFingerprint("");
      setRefresh((value) => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to submit refund.");
    } finally {
      setBusy("");
    }
  }

  async function downloadReceipt(payment: Payment) {
    setBusy(payment.id);
    setError("");
    try {
      const response = await apiFetch(`/payments/${payment.id}/receipt`);
      if (!response.ok) throw await responseError(response);
      const file = await response.blob();
      const url = URL.createObjectURL(file);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${payment.receipt_number ?? "receipt"}.pdf`;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to download receipt.");
    } finally {
      setBusy("");
    }
  }

  if (!["SUPER_ADMIN", "ADMIN", "ACCOUNTANT"].includes(user?.role ?? "")) {
    return <p className="rounded-2xl border border-red-200 bg-white p-6 text-sm text-stone-700">Payment administration is restricted to authorized accounting staff.</p>;
  }

  return (
    <section className="space-y-6">
      <header className="rounded-3xl bg-red-950 px-6 py-7 text-white sm:px-8">
        <p className="text-xs font-bold uppercase tracking-[0.2em] text-amber-300">Finance operations</p>
        <h1 className="mt-3 text-3xl font-bold">Payments and refunds</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-red-100/80">Review payment attempts, reconcile provider status, download receipts, and submit authorized refunds. Refunds are sent to Razorpay and are never simulated locally.</p>
      </header>
      {(error || notice) && <p className={`rounded-xl border px-4 py-3 text-sm ${error ? "border-red-200 bg-red-50 text-red-800" : "border-emerald-200 bg-emerald-50 text-emerald-800"}`} role={error ? "alert" : "status"}>{error || notice}</p>}

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)]">
        <section className="overflow-hidden rounded-3xl border border-stone-200 bg-white">
          <div className="border-b border-stone-100 px-5 py-5"><h2 className="text-xl font-bold">Payment history</h2><p className="mt-1 text-xs text-stone-500">Most recent 100 records</p></div>
          {loading ? <p className="p-6 text-sm text-stone-500">Loading payments…</p> : <ul className="divide-y divide-stone-100">{payments.map((payment) => <li className={`px-5 py-4 ${selectedId === payment.id ? "bg-amber-50/60" : ""}`} key={payment.id}><button className="w-full text-left" onClick={() => choosePayment(payment.id)} type="button"><div className="flex items-start justify-between gap-3"><span><span className="block font-semibold text-stone-900">{studentNames.get(payment.student_id) ?? payment.student_id}</span><span className="mt-1 block text-xs text-stone-500">{payment.created_at} · {payment.payment_method}</span></span><span className="text-right"><span className="block font-bold">{formatPaise(payment.amount)}</span><span className="text-xs text-stone-500">{payment.status}</span></span></div><span className="mt-2 block break-all font-mono text-[10px] text-stone-400">Payment {payment.id}</span></button><div className="mt-3 flex flex-wrap gap-3">{payment.status !== "CAPTURED" && <button className="text-xs font-semibold text-red-900 underline disabled:opacity-50" disabled={Boolean(busy)} onClick={() => void reconcile(payment)} type="button">{busy === payment.id ? "Working…" : "Reconcile with Razorpay"}</button>}{payment.status === "CAPTURED" && <button className="text-xs font-semibold text-red-900 underline disabled:opacity-50" disabled={Boolean(busy)} onClick={() => void downloadReceipt(payment)} type="button">{busy === payment.id ? "Working…" : "Download receipt"}</button>}</div><div className="mt-3 flex flex-wrap gap-2">{payment.allocations.map((allocation) => <span className="rounded-full bg-stone-100 px-2.5 py-1 text-[11px] text-stone-600" key={allocation.id}>{allocation.invoice_number}: {formatPaise(allocation.amount_allocated)}</span>)}</div>{payment.attempts.map((attempt, index) => <p className="mt-2 text-xs text-stone-500" key={`${attempt.created_at}-${index}`}>Attempt {attempt.status}{attempt.failure_reason ? ` · ${attempt.failure_reason}` : ""}</p>)}</li>)}{!payments.length && <li className="p-6 text-sm text-stone-500">No payment records found.</li>}</ul>}
        </section>

        <section className="space-y-6">
          <div className="rounded-3xl border border-stone-200 bg-white p-5 sm:p-7">
            <h2 className="text-xl font-bold">Submit refund</h2>
            <p className="mt-1 text-sm leading-6 text-stone-500">Only captured payments can be refunded. Refunds are allocated back to invoice payment allocations and require an auditable reason.</p>
            <form className="mt-5 space-y-4" onSubmit={createRefund}>
              <label className={labelClass}>Captured payment<select className={fieldClass} value={selectedId} onChange={(e) => choosePayment(e.target.value)} required><option value="">Choose payment</option>{payments.filter((payment) => payment.status === "CAPTURED").map((payment) => <option key={payment.id} value={payment.id}>{studentNames.get(payment.student_id) ?? payment.student_id} · {formatPaise(payment.amount)} · {payment.receipt_number ?? payment.id}</option>)}</select></label>
              <label className={labelClass}>Invoice allocation<select className={fieldClass} value={allocationId} onChange={(e) => { setAllocationId(e.target.value); setRefundKey(""); setRefundFingerprint(""); }} required disabled={!selectedPayment}><option value="">Choose allocation</option>{selectedPayment?.allocations.map((allocation) => <option key={allocation.id} value={allocation.id}>{allocation.invoice_number} · maximum {formatPaise(allocation.amount_allocated)}</option>)}</select></label>
              <label className={labelClass}>Refund amount in rupees<input className={fieldClass} inputMode="decimal" placeholder="0.00" required value={refundAmount} onChange={(e) => { setRefundAmount(e.target.value); setRefundKey(""); setRefundFingerprint(""); }} /></label>
              {maxRefund > 0 && <p className="text-xs text-stone-500">Maximum before prior refunds: {formatPaise(maxRefund)}</p>}
              <label className={labelClass}>Reason<textarea className={`${fieldClass} min-h-20`} maxLength={300} required value={refundReason} onChange={(e) => { setRefundReason(e.target.value); setRefundKey(""); setRefundFingerprint(""); }} /></label>
              <button className="w-full rounded-xl bg-red-900 px-4 py-3 text-sm font-bold text-white disabled:opacity-60" disabled={Boolean(busy) || !selectedPayment || selectedPayment.status !== "CAPTURED"} type="submit">{busy === selectedId ? "Submitting…" : "Submit refund request"}</button>
            </form>
          </div>

          {selectedPayment && <div className="rounded-3xl border border-stone-200 bg-white p-5 sm:p-7"><h2 className="text-xl font-bold">Refund history</h2><p className="mt-1 text-xs text-stone-500">Provider-confirmed status for {selectedPayment.receipt_number ?? selectedPayment.id}</p><ul className="mt-4 divide-y divide-stone-100">{refunds.map((refund) => <li className="py-3" key={refund.id}><p className="text-sm font-semibold">{formatPaise(refund.amount)} · {refund.status}</p><p className="mt-1 text-xs text-stone-500">{refund.reason} · {refund.created_at}</p></li>)}{!refunds.length && <li className="py-3 text-sm text-stone-500">No refunds recorded.</li>}</ul></div>}
        </section>
      </div>
    </section>
  );
}
