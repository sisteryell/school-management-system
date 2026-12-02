"use client";

export default function PublicSiteError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <section className="mx-auto max-w-3xl px-6 py-24 text-center">
      <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-800">
        Temporary service issue
      </p>
      <h1 className="mt-3 text-3xl font-semibold text-red-950">
        We could not load this page
      </h1>
      <p className="mx-auto mt-4 max-w-xl text-sm leading-6 text-stone-600">
        Please check your connection and try again. If the problem continues, contact the school
        directly.
      </p>
      <button
        className="mt-7 rounded-full bg-red-900 px-5 py-3 text-sm font-semibold text-white hover:bg-red-950"
        onClick={reset}
        type="button"
      >
        Try again
      </button>
    </section>
  );
}
