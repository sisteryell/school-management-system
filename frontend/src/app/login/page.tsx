"use client";

import Image from "next/image";
import Link from "next/link";
import { redirect, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";

import { useSession } from "@/components/auth/session-provider";

function LoginForm() {
  const { login, status } = useSession();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(email, password);
      const next = searchParams.get("next");
      const safeNext =
        next?.startsWith("/") && !next.startsWith("//") && !next.includes("\\")
          ? next
          : "/dashboard";
      router.replace(safeNext);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to sign in");
    } finally {
      setSubmitting(false);
    }
  }

  if (status === "authenticated") {
    redirect("/dashboard");
  }

  return (
    <main className="min-h-screen bg-[#f7f5f0] text-stone-900">
      <div className="mx-auto grid min-h-screen max-w-7xl items-stretch lg:grid-cols-[1.05fr_0.95fr] lg:px-8 lg:py-8">
        <section className="relative hidden overflow-hidden rounded-l-[2rem] bg-red-950 px-12 py-14 text-white lg:flex lg:flex-col lg:justify-between">
          <div
            aria-hidden="true"
            className="absolute -right-36 -top-32 h-[34rem] w-[34rem] rounded-full border border-amber-300/20"
          />
          <div
            aria-hidden="true"
            className="absolute -right-8 -top-4 h-[25rem] w-[25rem] rounded-full border border-amber-300/20"
          />
          <Link className="relative flex items-center gap-4" href="/">
            <Image
              alt=""
              className="h-14 w-14 rounded-2xl object-cover"
              height={96}
              priority
              src="/sheyn-logo.jpg"
              width={96}
            />
            <span>
              <span className="block text-sm font-extrabold tracking-wide">
                SHEYN INTERNATIONAL SCHOOL
              </span>
              <span className="mt-1 block text-xs text-amber-200">Pursuit of Excellence</span>
            </span>
          </Link>

          <div className="relative max-w-xl py-16">
            <p className="text-xs font-bold uppercase tracking-[0.24em] text-amber-300">
              School community portal
            </p>
            <h1 className="mt-5 text-5xl font-semibold leading-tight tracking-tight">
              Learning, growing, and moving forward together.
            </h1>
            <p className="mt-6 max-w-lg text-base leading-7 text-red-100/80">
              Sign in to access school updates, student information, fee details, and
              the services available to your role.
            </p>
            <div className="mt-10 flex flex-wrap gap-3 text-xs font-semibold text-red-100/80">
              <span className="rounded-full border border-white/20 px-4 py-2">
                Knowledge
              </span>
              <span className="rounded-full border border-white/20 px-4 py-2">
                Responsibility
              </span>
              <span className="rounded-full border border-white/20 px-4 py-2">
                Aspiration
              </span>
            </div>
          </div>

          <p className="relative text-xs text-red-100/60">Jamshedpur, Jharkhand</p>
        </section>

        <section className="flex min-h-screen flex-col justify-center px-5 py-10 sm:px-10 lg:min-h-0 lg:rounded-r-[2rem] lg:bg-white lg:px-14">
          <div className="mx-auto w-full max-w-md">
            <Link className="mb-9 flex items-center gap-3 lg:hidden" href="/">
              <Image
                alt=""
                className="h-12 w-12 rounded-xl object-cover"
                height={96}
                priority
                src="/sheyn-logo.jpg"
                width={96}
              />
              <span>
                <span className="block text-sm font-extrabold tracking-wide text-red-950">
                  SHEYN INTERNATIONAL SCHOOL
                </span>
                <span className="mt-1 block text-xs text-stone-500">Pursuit of Excellence</span>
              </span>
            </Link>

            <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-800">
              Welcome back
            </p>
            <h2 className="mt-3 text-3xl font-bold tracking-tight text-stone-950">
              Sign in to your account
            </h2>
            <p className="mt-2 text-sm leading-6 text-stone-600">
              Use the school account provided to you to continue.
            </p>

            <form className="mt-8 space-y-5" onSubmit={handleSubmit}>
              <label className="block text-sm font-semibold text-stone-700">
                Email address
                <input
                  autoComplete="email"
                  className="mt-2 w-full rounded-xl border border-stone-300 bg-white px-4 py-3 text-sm text-stone-900 outline-none transition placeholder:text-stone-400 focus:border-red-800 focus:ring-4 focus:ring-red-800/10"
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="name@example.com"
                  required
                  type="email"
                  value={email}
                />
              </label>
              <label className="block text-sm font-semibold text-stone-700">
                Password
                <input
                  autoComplete="current-password"
                  className="mt-2 w-full rounded-xl border border-stone-300 bg-white px-4 py-3 text-sm text-stone-900 outline-none transition placeholder:text-stone-400 focus:border-red-800 focus:ring-4 focus:ring-red-800/10"
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder="Enter your password"
                  required
                  type="password"
                  value={password}
                />
              </label>

              {error && (
                <p
                  aria-live="polite"
                  className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
                  role="alert"
                >
                  {error}
                </p>
              )}
              <button
                className="w-full rounded-xl bg-red-900 px-4 py-3.5 text-sm font-bold text-white shadow-sm transition hover:bg-red-950 focus:outline-none focus:ring-4 focus:ring-red-900/20 disabled:cursor-not-allowed disabled:opacity-60"
                disabled={submitting}
                type="submit"
              >
                {submitting ? "Signing in…" : "Sign in securely"}
              </button>
            </form>

            <div className="mt-6 flex items-center justify-between gap-4 text-sm">
              <Link className="font-semibold text-red-900 hover:underline" href="/forgot-password">
                Forgot password?
              </Link>
              <Link className="text-stone-500 hover:text-stone-800" href="/">
                Back to school website
              </Link>
            </div>
            <p className="mt-10 border-t border-stone-200 pt-5 text-xs leading-5 text-stone-500">
              Your access is limited to the information and services assigned to
              your school account.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<p className="p-8">Loading sign-in…</p>}>
      <LoginForm />
    </Suspense>
  );
}
