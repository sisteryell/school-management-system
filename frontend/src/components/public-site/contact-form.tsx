"use client";

import { useState, type FormEvent } from "react";

const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

type ContactFields = {
  name: string;
  email: string;
  phone: string;
  subject: string;
  message: string;
};

const initialFields: ContactFields = {
  name: "",
  email: "",
  phone: "",
  subject: "",
  message: "",
};

async function getErrorMessage(response: Response): Promise<string> {
  const body = (await response.json().catch(() => null)) as
    | { detail?: string | { msg?: string }[] }
    | null;
  if (typeof body?.detail === "string") return body.detail;
  if (Array.isArray(body?.detail)) {
    return body.detail.map((issue) => issue.msg).filter(Boolean).join(" ");
  }
  return `Unable to send your message (${response.status}). Please try again.`;
}

export function ContactForm() {
  const [fields, setFields] = useState(initialFields);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState(false);

  function updateField(field: keyof ContactFields, value: string) {
    setFields((current) => ({ ...current, [field]: value }));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setFeedback("");
    setError(false);
    try {
      const response = await fetch(`${apiBaseUrl}/public/contact`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(fields),
      });
      if (!response.ok) {
        throw new Error(await getErrorMessage(response));
      }
      const result = (await response.json()) as { message: string };
      setFields(initialFields);
      setFeedback(result.message);
    } catch (reason) {
      setError(true);
      setFeedback(
        reason instanceof Error ? reason.message : "Unable to send your message. Please retry.",
      );
    } finally {
      setBusy(false);
    }
  }

  const inputClass =
    "mt-2 w-full rounded-xl border border-stone-300 bg-white px-4 py-3 text-sm text-stone-900 outline-none transition placeholder:text-stone-400 focus:border-red-800 focus:ring-2 focus:ring-red-800/15";

  return (
    <form className="grid gap-5" onSubmit={submit}>
      <div className="grid gap-5 sm:grid-cols-2">
        <label className="text-sm font-semibold text-stone-800">
          Your name
          <input
            autoComplete="name"
            className={inputClass}
            maxLength={120}
            onChange={(event) => updateField("name", event.target.value)}
            required
            value={fields.name}
          />
        </label>
        <label className="text-sm font-semibold text-stone-800">
          Email address
          <input
            autoComplete="email"
            className={inputClass}
            maxLength={320}
            onChange={(event) => updateField("email", event.target.value)}
            required
            type="email"
            value={fields.email}
          />
        </label>
      </div>
      <div className="grid gap-5 sm:grid-cols-2">
        <label className="text-sm font-semibold text-stone-800">
          Phone <span className="font-normal text-stone-500">(optional)</span>
          <input
            autoComplete="tel"
            className={inputClass}
            maxLength={32}
            onChange={(event) => updateField("phone", event.target.value)}
            value={fields.phone}
          />
        </label>
        <label className="text-sm font-semibold text-stone-800">
          Subject
          <input
            className={inputClass}
            maxLength={180}
            onChange={(event) => updateField("subject", event.target.value)}
            required
            value={fields.subject}
          />
        </label>
      </div>
      <label className="text-sm font-semibold text-stone-800">
        Message
        <textarea
          className={`${inputClass} min-h-36 resize-y`}
          maxLength={5000}
          onChange={(event) => updateField("message", event.target.value)}
          required
          value={fields.message}
        />
      </label>
      {feedback && (
        <p
          aria-live="polite"
          className={`rounded-xl px-4 py-3 text-sm ${
            error ? "bg-red-50 text-red-800" : "bg-green-50 text-green-800"
          }`}
          role={error ? "alert" : "status"}
        >
          {feedback}
        </p>
      )}
      <button
        className="w-fit rounded-full bg-red-900 px-6 py-3 text-sm font-semibold text-white transition hover:bg-red-950 disabled:cursor-not-allowed disabled:opacity-60"
        disabled={busy}
        type="submit"
      >
        {busy ? "Sending…" : "Send message"}
      </button>
      <p className="text-xs leading-5 text-stone-500">
        Please do not include sensitive student or payment information in this form.
      </p>
    </form>
  );
}
