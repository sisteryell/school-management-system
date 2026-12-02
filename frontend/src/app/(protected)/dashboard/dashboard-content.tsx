"use client";

import Link from "next/link";
import Script from "next/script";
import { useEffect, useState } from "react";

import { useSession } from "@/components/auth/session-provider";
import { FinancialDashboard } from "@/components/reports/financial-dashboard";

type Enrollment = {
  id: string;
  academic_year: { name: string };
  school_class: { name: string };
  section: { name: string };
  roll_number: string;
  status: string;
};

type Student = {
  id: string;
  admission_number: string;
  first_name: string;
  last_name: string;
  date_of_birth: string;
  admission_date: string;
  status: string;
  enrollments: Enrollment[];
};

type ParentStudent = {
  relationship: string;
  is_primary: boolean;
  can_pay_fees: boolean;
  student: Student;
};

type InvoiceDue = {
  id: string;
  invoice_number: string;
  installment_number: number;
  installment_name: string;
  due_date: string;
  total_amount: number;
  paid_amount: number;
  outstanding_amount: number;
  status: string;
  items: { description: string; fee_category: { name: string } }[];
};

type StudentDues = {
  student: {
    id: string;
    first_name: string;
    last_name: string;
  };
  invoices: InvoiceDue[];
  total_outstanding: number;
};

type PaymentRecord = {
  id: string;
  student_id: string;
  amount: number;
  currency: "INR";
  status: string;
  created_at: string;
  receipt_number: string | null;
  allocations: { invoice_id: string; invoice_number: string; amount_allocated: number }[];
  attempts: { status: string }[];
};

type PaymentOrder = {
  payment_id: string;
  order_id: string;
  key_id: string;
  amount: number;
  currency: "INR";
};

type CheckoutResult = {
  razorpay_payment_id: string;
  razorpay_signature: string;
};

type CheckoutOptions = {
  key: string;
  amount: number;
  currency: "INR";
  name: string;
  description: string;
  order_id: string;
  prefill: { name?: string; email?: string };
  handler: (result: CheckoutResult) => void | Promise<void>;
  modal: { ondismiss: () => void };
};

type CheckoutFailure = {
  error?: {
    code?: string;
    description?: string;
    reason?: string;
  };
};

type RazorpayCheckout = {
  open: () => void;
  on: (event: "payment.failed", handler: (response: CheckoutFailure) => void) => void;
};

declare global {
  interface Window {
    Razorpay?: new (options: CheckoutOptions) => RazorpayCheckout;
  }
}

async function responseError(response: Response): Promise<Error> {
  const body = (await response.json().catch(() => null)) as
    | { detail?: string }
    | null;
  return new Error(body?.detail ?? `Request failed (${response.status})`);
}

function formatPaise(amount: number): string {
  const rupees = Math.floor(amount / 100);
  const paise = (amount % 100).toString().padStart(2, "0");
  return `₹${new Intl.NumberFormat("en-IN").format(rupees)}.${paise}`;
}

function inputValueFromPaise(amount: number): string {
  return `${Math.floor(amount / 100)}.${(amount % 100).toString().padStart(2, "0")}`;
}

function parsePaiseInput(value: string): number | null {
  const trimmed = value.trim();
  if (!/^\d+(?:\.\d{0,2})?$/.test(trimmed)) return null;
  const [rupees, fractional = ""] = trimmed.split(".");
  const paise = Number(rupees) * 100 + Number((fractional + "00").slice(0, 2));
  return Number.isSafeInteger(paise) && paise > 0 ? paise : null;
}

function openCheckout(
  apiFetch: (path: string, init?: RequestInit) => Promise<Response>,
  order: PaymentOrder,
  payer: { name: string; email: string },
  onPaid: () => void,
  onMessage: (message: string) => void,
  onClose: () => void,
): boolean {
  if (!window.Razorpay) {
    onMessage("Secure checkout is not ready yet. Please try again.");
    return false;
  }
  let paymentFailureMessage = "";
  const checkout = new window.Razorpay({
    key: order.key_id,
    amount: order.amount,
    currency: order.currency,
    name: "School Fee Payment",
    description: "Online fee collection",
    order_id: order.order_id,
    prefill: { name: payer.name, email: payer.email },
    handler: async (result) => {
      try {
        const response = await apiFetch(`/payments/${order.payment_id}/verify`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            razorpay_payment_id: result.razorpay_payment_id,
            razorpay_signature: result.razorpay_signature,
          }),
        });
        if (!response.ok) throw await responseError(response);
        onMessage("Payment captured. Your receipt is available in payment history.");
        onPaid();
      } catch (reason) {
        onMessage(reason instanceof Error ? reason.message : "Unable to verify this payment.");
      } finally {
        onClose();
      }
    },
    modal: {
      ondismiss: () => {
        onMessage(paymentFailureMessage || "Checkout closed. You can resume this payment later.");
        onClose();
      },
    },
  });
  checkout.on("payment.failed", ({ error }) => {
    const reason = error?.description || error?.reason;
    paymentFailureMessage = reason
      ? `Payment was not completed: ${reason}`
      : "Payment was not completed. Check the test card details and try again.";
    onMessage(paymentFailureMessage);
  });
  checkout.open();
  return true;
}

function FeeDues({
  due,
  canPayFees,
  apiFetch,
  payer,
  onPaid,
}: {
  due: StudentDues | undefined;
  canPayFees: boolean;
  apiFetch: (path: string, init?: RequestInit) => Promise<Response>;
  payer: { name: string; email: string };
  onPaid: () => void;
}) {
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [selectedInvoiceIds, setSelectedInvoiceIds] = useState<Set<string>>(new Set());
  const [working, setWorking] = useState(false);
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [pendingOrder, setPendingOrder] = useState<PaymentOrder | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState<string | null>(null);

  const selectedAmountTotal =
    due?.invoices.reduce((total, invoice) => {
      if (!selectedInvoiceIds.has(invoice.id)) return total;
      const amount = parsePaiseInput(
        amounts[invoice.id] ?? inputValueFromPaise(invoice.outstanding_amount),
      );
      return total + (amount ?? 0);
    }, 0) ?? 0;

  async function createOrder() {
    if (!due || !canPayFees) return;
    if (pendingOrder) {
      const opened = openCheckout(apiFetch, pendingOrder, payer, () => {
        setPendingOrder(null);
        setIdempotencyKey(null);
        onPaid();
      }, setMessage, () => setCheckoutOpen(false));
      setCheckoutOpen(opened);
      return;
    }
    const selectedInvoices = due.invoices.filter((invoice) =>
      selectedInvoiceIds.has(invoice.id),
    );
    if (!selectedInvoices.length) {
      setMessage("Select at least one fee to pay.");
      return;
    }
    const allocations: { invoice_id: string; amount: number }[] = [];
    for (const invoice of selectedInvoices) {
      const amount = parsePaiseInput(
        amounts[invoice.id] ?? inputValueFromPaise(invoice.outstanding_amount),
      );
      if (amount === null) {
        setMessage("Enter a valid amount for every selected fee.");
        return;
      }
      allocations.push({ invoice_id: invoice.id, amount });
    }
    setWorking(true);
    setMessage("");
    const requestKey = idempotencyKey ?? crypto.randomUUID();
    setIdempotencyKey(requestKey);
    try {
      const response = await apiFetch("/payments/create-order", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          allocations,
          idempotency_key: requestKey,
        }),
      });
      if (!response.ok) {
        if (response.status < 500) setIdempotencyKey(null);
        throw await responseError(response);
      }
      const order = (await response.json()) as PaymentOrder;
      setPendingOrder(order);
      const opened = openCheckout(apiFetch, order, payer, () => {
        setPendingOrder(null);
        setIdempotencyKey(null);
        onPaid();
      }, setMessage, () => setCheckoutOpen(false));
      setCheckoutOpen(opened);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "Unable to create a payment order.");
    } finally {
      setWorking(false);
    }
  }

  return (
    <div className="mt-5 border-t border-zinc-200 pt-4 dark:border-zinc-800">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-medium">Outstanding fees</h3>
        <span className="text-sm font-semibold">
          {formatPaise(due?.total_outstanding ?? 0)}
        </span>
      </div>
      {!due?.invoices.length ? (
        <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-400">
          No outstanding invoices.
        </p>
      ) : (
        <>
          {canPayFees && (
            <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-400">
              Select the fees to include in this payment. Unselected fees will not be charged.
              You can edit an amount to make a partial payment.
            </p>
          )}
          <ul className="mt-2 divide-y divide-zinc-200 dark:divide-zinc-800">
            {due.invoices.map((invoice) => (
              <li
                className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm"
                key={invoice.id}
              >
                <div className="flex items-start gap-3">
                  {canPayFees && (
                    <input
                      aria-label={`Select fee ${invoice.invoice_number}`}
                      checked={selectedInvoiceIds.has(invoice.id)}
                      className="mt-1 h-4 w-4 accent-red-900"
                      disabled={Boolean(pendingOrder)}
                      onChange={(event) =>
                        setSelectedInvoiceIds((current) => {
                          const next = new Set(current);
                          if (event.target.checked) next.add(invoice.id);
                          else next.delete(invoice.id);
                          return next;
                        })
                      }
                      type="checkbox"
                    />
                  )}
                  <div>
                    <p>
                      {invoice.items.map((item) => item.description).join(", ")} ·{" "}
                      {invoice.invoice_number} · {invoice.installment_name}
                    </p>
                    <p className="text-zinc-600 dark:text-zinc-400">
                      Due {invoice.due_date} · {invoice.status} · Outstanding{" "}
                      {formatPaise(invoice.outstanding_amount)}
                    </p>
                  </div>
                </div>
                {canPayFees && (
                  <label className="flex items-center gap-2">
                    <span className="sr-only">Payment amount for {invoice.invoice_number}</span>
                    <span aria-hidden="true">₹</span>
                    <input
                      className="w-32 rounded-md border border-zinc-300 bg-transparent px-2 py-1 disabled:opacity-50 dark:border-zinc-700"
                      disabled={
                        Boolean(pendingOrder) || !selectedInvoiceIds.has(invoice.id)
                      }
                      inputMode="decimal"
                      maxLength={14}
                      onChange={(event) =>
                        setAmounts((current) => ({
                          ...current,
                          [invoice.id]: event.target.value,
                        }))
                      }
                      value={
                        amounts[invoice.id] ??
                        inputValueFromPaise(invoice.outstanding_amount)
                      }
                    />
                  </label>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
      {canPayFees && due?.invoices.length ? (
        <div className="mt-3">
          <p className="mb-2 text-sm text-zinc-600 dark:text-zinc-400">
            Selected payment: {selectedInvoiceIds.size} fee
            {selectedInvoiceIds.size === 1 ? "" : "s"} · {formatPaise(selectedAmountTotal)}
          </p>
          <button
            className="rounded-xl bg-red-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-red-950 disabled:cursor-not-allowed disabled:opacity-50"
            disabled={
              working || checkoutOpen || (!pendingOrder && selectedInvoiceIds.size === 0)
            }
            onClick={() => void createOrder()}
            type="button"
          >
            {working
              ? "Preparing checkout…"
              : pendingOrder
                ? "Resume payment"
                : "Pay selected fees"}
          </button>
          {message && <p aria-live="polite" className="mt-2 text-sm">{message}</p>}
        </div>
      ) : null}
    </div>
  );
}

function PaymentHistory({
  payments,
  apiFetch,
  payer,
  onPaid,
  canResume = true,
}: {
  payments: PaymentRecord[];
  apiFetch: (path: string, init?: RequestInit) => Promise<Response>;
  payer: { name: string; email: string };
  onPaid: () => void;
  canResume?: boolean;
}) {
  const [workingId, setWorkingId] = useState("");
  const [message, setMessage] = useState("");

  async function resumePayment(payment: PaymentRecord) {
    setWorkingId(payment.id);
    setMessage("");
    try {
      const response = await apiFetch(`/payments/${payment.id}/retry`, { method: "POST" });
      if (!response.ok) throw await responseError(response);
      const order = (await response.json()) as PaymentOrder;
      const opened = openCheckout(
        apiFetch,
        order,
        payer,
        onPaid,
        setMessage,
        () => setWorkingId(""),
      );
      if (!opened) setWorkingId("");
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "Unable to resume payment.");
      setWorkingId("");
    }
  }

  async function downloadReceipt(payment: PaymentRecord) {
    setWorkingId(payment.id);
    setMessage("");
    try {
      const response = await apiFetch(`/payments/${payment.id}/receipt`);
      if (!response.ok) throw await responseError(response);
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${payment.receipt_number ?? "school-receipt"}.pdf`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "Unable to download receipt.");
    } finally {
      setWorkingId("");
    }
  }

  if (!payments.length) return null;
  return (
    <section className="mt-8 rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-7">
      <h2 className="text-xl font-bold text-stone-900">Payment history</h2>
      {message && <p aria-live="polite" className="mt-3 text-sm">{message}</p>}
      <ul className="mt-3 divide-y divide-zinc-200 rounded-lg border border-zinc-200 dark:divide-zinc-800 dark:border-zinc-800">
        {payments.map((payment) => (
          <li
            className="flex flex-wrap items-center justify-between gap-3 p-4"
            key={payment.id}
          >
            <div>
              <p className="font-medium">
                {formatPaise(payment.amount)} · {payment.status}
              </p>
              <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
                {payment.allocations.map((allocation) => allocation.invoice_number).join(", ")} ·{" "}
                {new Date(payment.created_at).toLocaleDateString("en-IN")}
                {payment.attempts.some((attempt) => attempt.status === "FAILED")
                  ? " · A prior attempt failed"
                  : ""}
              </p>
            </div>
            {payment.status === "CAPTURED" && payment.receipt_number ? (
              <button
                className="rounded-xl border border-stone-300 px-3 py-2 text-sm font-semibold text-stone-700 transition hover:border-red-800 hover:text-red-900 disabled:opacity-50"
                disabled={workingId === payment.id}
                onClick={() => void downloadReceipt(payment)}
                type="button"
              >
                {workingId === payment.id ? "Preparing…" : "Download receipt"}
              </button>
            ) : canResume && ["CREATED", "AUTHORIZED"].includes(payment.status) ? (
              <button
                className="rounded-xl border border-stone-300 px-3 py-2 text-sm font-semibold text-stone-700 transition hover:border-red-800 hover:text-red-900 disabled:opacity-50"
                disabled={workingId === payment.id}
                onClick={() => void resumePayment(payment)}
                type="button"
              >
                {workingId === payment.id ? "Opening checkout…" : "Resume payment"}
              </button>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

function EnrollmentList({ enrollments }: { enrollments: Enrollment[] }) {
  if (enrollments.length === 0) {
    return <p className="mt-2 text-sm text-zinc-600">No enrollments recorded.</p>;
  }

  return (
    <ul className="mt-3 divide-y divide-zinc-200 dark:divide-zinc-800">
      {enrollments.map((enrollment) => (
        <li className="py-3 text-sm" key={enrollment.id}>
          <span className="font-medium">
            {enrollment.academic_year.name} · {enrollment.school_class.name}-
            {enrollment.section.name}
          </span>
          <span className="ml-2 text-zinc-600 dark:text-zinc-400">
            Roll {enrollment.roll_number} · {enrollment.status}
          </span>
        </li>
      ))}
    </ul>
  );
}

export default function DashboardContent() {
  const { apiFetch, user } = useSession();
  const [children, setChildren] = useState<ParentStudent[]>([]);
  const [student, setStudent] = useState<Student | null>(null);
  const [dues, setDues] = useState<StudentDues[]>([]);
  const [payments, setPayments] = useState<PaymentRecord[]>([]);
  const [paymentRefresh, setPaymentRefresh] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    async function loadPortalData() {
      if (user?.role !== "PARENT" && user?.role !== "STUDENT") return;
      setLoading(true);
      setError("");
      try {
        const path =
          user.role === "PARENT" ? "/parents/me/students" : "/students/me";
        const response = await apiFetch(path);
        if (!response.ok) throw await responseError(response);
        const data = await response.json();
        const duesResponse = await apiFetch("/fees/my-dues");
        if (!duesResponse.ok) throw await responseError(duesResponse);
        const duesData = (await duesResponse.json()) as StudentDues[];
        let paymentData: PaymentRecord[] = [];
        const paymentResponse = await apiFetch("/payments/history");
        if (!paymentResponse.ok) throw await responseError(paymentResponse);
        paymentData = (await paymentResponse.json()) as PaymentRecord[];
        if (!active) return;
        setDues(duesData);
        if (user.role === "PARENT") {
          setChildren(data as ParentStudent[]);
          setPayments(paymentData);
        } else {
          setStudent(data as Student);
          setPayments(paymentData);
        }
      } catch (reason) {
        if (active) {
          setError(
            reason instanceof Error ? reason.message : "Unable to load portal data",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void loadPortalData();
    return () => {
      active = false;
    };
  }, [apiFetch, paymentRefresh, user]);

  if (loading) {
    return <p className="text-sm text-zinc-600">Loading your school records…</p>;
  }

  if (user?.role === "PARENT") {
    const refreshPaymentData = () => setPaymentRefresh((current) => current + 1);
    return (
      <section className="space-y-5">
        <header className="rounded-3xl bg-red-950 px-6 py-7 text-white shadow-sm sm:px-8">
          <p className="text-xs font-bold uppercase tracking-[0.22em] text-amber-300">
            Parent portal
          </p>
          <h1 className="mt-3 text-3xl font-bold tracking-tight">Your family at SHEYN</h1>
          <p className="mt-2 text-sm leading-6 text-red-100/80">
            View linked student information and keep track of school fee activity.
          </p>
        </header>
        {children.some((child) => child.can_pay_fees) && (
          <Script
            src="https://checkout.razorpay.com/v1/checkout.js"
            strategy="afterInteractive"
            onError={() => setError("Unable to load secure payment checkout.")}
          />
        )}
        <h2 className="text-xl font-bold text-stone-900">Linked students</h2>
        <PortalSummary
          dueCount={dues.reduce((count, item) => count + item.invoices.length, 0)}
          outstanding={dues.reduce((total, item) => total + item.total_outstanding, 0)}
          paymentCount={payments.filter((payment) => payment.status === "CAPTURED").length}
          studentCount={children.length}
        />
        {error && (
          <p className="mt-5 rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
            {error}
          </p>
        )}
        {!error && children.length === 0 && (
          <p className="mt-6 rounded-2xl border border-stone-200 bg-white p-5 text-sm text-stone-600">
            No children are linked to your account yet. Ask a school administrator
            to create the parent profile and guardian link.
          </p>
        )}
        <div className="mt-6 grid gap-4">
          {children.map(({ student: child, relationship, is_primary, can_pay_fees }) => {
            const childDues = dues.find((item) => item.student.id === child.id);
            return (
              <article
                className="rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-7"
                key={child.id}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="text-lg font-bold text-stone-900">
                      {child.first_name} {child.last_name}
                    </h3>
                    <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
                      Admission {child.admission_number} · {relationship}
                    </p>
                  </div>
                  <span className="text-sm text-zinc-600 dark:text-zinc-400">
                    {child.status}
                    {is_primary ? " · Primary guardian" : ""}
                    {can_pay_fees ? " · Fee payer" : ""}
                  </span>
                </div>
                <EnrollmentList enrollments={child.enrollments} />
                <FeeDues
                  apiFetch={apiFetch}
                  canPayFees={can_pay_fees}
                  due={childDues}
                  key={childDues?.invoices
                    .map(
                      (invoice) => `${invoice.id}:${invoice.outstanding_amount}`,
                    )
                    .join(",")}
                  onPaid={refreshPaymentData}
                  payer={{ name: user.name, email: user.email }}
                />
              </article>
            );
          })}
        </div>
        <PaymentHistory
          apiFetch={apiFetch}
          onPaid={refreshPaymentData}
          payments={payments}
          payer={{ name: user.name, email: user.email }}
        />
      </section>
    );
  }

  if (user?.role === "STUDENT") {
    const studentDues = dues.find((item) => item.student.id === student?.id);
    return (
      <section className="space-y-5">
        <header className="rounded-3xl bg-red-950 px-6 py-7 text-white shadow-sm sm:px-8">
          <p className="text-xs font-bold uppercase tracking-[0.22em] text-amber-300">
            Student portal
          </p>
          <h1 className="mt-3 text-3xl font-bold tracking-tight">Your school at a glance</h1>
          <p className="mt-2 text-sm leading-6 text-red-100/80">
            Review your profile, enrollment, and fee information.
          </p>
        </header>
        <PortalSummary
          dueCount={studentDues?.invoices.length ?? 0}
          outstanding={studentDues?.total_outstanding ?? 0}
          paymentCount={payments.filter((payment) => payment.status === "CAPTURED").length}
          studentCount={student ? 1 : 0}
        />
        {error && (
          <p className="mt-5 rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
            {error}
          </p>
        )}
        {!error && student && (
          <article className="rounded-3xl border border-stone-200 bg-white p-5 shadow-sm sm:p-7">
            <h2 className="text-lg font-bold text-stone-900">
              {student.first_name} {student.last_name}
            </h2>
            <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
              Admission {student.admission_number} · {student.status}
            </p>
            <h3 className="mt-6 font-medium">Enrollments</h3>
            <EnrollmentList enrollments={student.enrollments} />
            <FeeDues
              apiFetch={apiFetch}
              canPayFees={false}
              due={studentDues}
              key={studentDues?.invoices.map(
                  (invoice) => `${invoice.id}:${invoice.outstanding_amount}`,
                )
                .join(",")}
              onPaid={() => setPaymentRefresh((current) => current + 1)}
              payer={{ name: user.name, email: user.email }}
            />
            <PaymentHistory
              apiFetch={apiFetch}
              canResume={false}
              onPaid={() => setPaymentRefresh((current) => current + 1)}
              payments={payments}
              payer={{ name: user.name, email: user.email }}
            />
          </article>
        )}
      </section>
    );
  }

  if (user?.role === "SUPER_ADMIN" || user?.role === "ACCOUNTANT") {
    return <FinancialDashboard />;
  }

  return (
    <section className="rounded-3xl border border-stone-200 bg-white p-6 shadow-sm sm:p-8">
      <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-800">
        Staff workspace
      </p>
      <h1 className="mt-3 text-2xl font-bold text-stone-900">School management</h1>
      <p className="mt-2 max-w-2xl text-sm leading-6 text-stone-600">
        Student, academic, and fee management APIs are available for authorized
        school staff.
      </p>
      <Link
        className="mt-5 inline-block rounded-xl border border-stone-300 px-4 py-2.5 text-sm font-semibold text-stone-700 transition hover:border-red-800 hover:text-red-900"
        href="http://localhost:8000/docs"
        rel="noreferrer"
        target="_blank"
      >
        Open API documentation
      </Link>
    </section>
  );
}

function PortalSummary({
  dueCount,
  outstanding,
  paymentCount,
  studentCount,
}: {
  dueCount: number;
  outstanding: number;
  paymentCount: number;
  studentCount: number;
}) {
  const cards = [
    { label: "Linked students", value: studentCount.toLocaleString("en-IN") },
    { label: "Outstanding fees", value: formatPaise(outstanding) },
    { label: "Open invoices", value: dueCount.toLocaleString("en-IN") },
    { label: "Captured payments", value: paymentCount.toLocaleString("en-IN") },
  ];
  return (
    <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map((card) => (
        <article
          className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm"
          key={card.label}
        >
          <p className="text-sm text-zinc-600 dark:text-zinc-400">{card.label}</p>
          <p className="mt-2 text-xl font-semibold">{card.value}</p>
        </article>
      ))}
    </div>
  );
}
