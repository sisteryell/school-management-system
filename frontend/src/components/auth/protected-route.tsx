"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useSession } from "./session-provider";

type Role =
  | "SUPER_ADMIN"
  | "ADMIN"
  | "ACCOUNTANT"
  | "TEACHER"
  | "PARENT"
  | "STUDENT";

const navigation: {
  href: string;
  label: string;
  description: string;
  roles?: Role[];
}[] = [
  { href: "/dashboard", label: "Overview", description: "Your school home" },
  {
    href: "/dashboard/students",
    label: "Students and families",
    description: "Profiles, guardians, enrollments",
    roles: ["SUPER_ADMIN", "ADMIN"],
  },
  {
    href: "/dashboard/academics",
    label: "Academic setup",
    description: "Years, classes, and sections",
    roles: ["SUPER_ADMIN", "ADMIN"],
  },
  {
    href: "/dashboard/fees",
    label: "Fee setup",
    description: "Categories and structures",
    roles: ["SUPER_ADMIN", "ACCOUNTANT"],
  },
  {
    href: "/dashboard/fee-operations",
    label: "Assignments and invoices",
    description: "Assign fees and manage invoices",
    roles: ["SUPER_ADMIN", "ACCOUNTANT"],
  },
  {
    href: "/dashboard/payments",
    label: "Payment administration",
    description: "Reconcile payments and refunds",
    roles: ["SUPER_ADMIN", "ADMIN", "ACCOUNTANT"],
  },
  {
    href: "/dashboard/reports",
    label: "Financial reports",
    description: "Collections and balances",
    roles: ["SUPER_ADMIN", "ACCOUNTANT"],
  },
  {
    href: "/dashboard/users",
    label: "User accounts",
    description: "Create school accounts",
    roles: ["SUPER_ADMIN"],
  },
  {
    href: "/dashboard/website-content",
    label: "Website content",
    description: "Manage public updates",
    roles: ["SUPER_ADMIN", "ADMIN"],
  },
  {
    href: "/dashboard/school-life",
    label: "School operations",
    description: "Staff, attendance, exams, timetable",
    roles: ["SUPER_ADMIN", "ADMIN", "TEACHER"],
  },
  {
    href: "/dashboard/my-school",
    label: "My school",
    description: "Attendance, results, notices",
    roles: ["PARENT", "STUDENT"],
  },
];

function roleTitle(role: string): string {
  return role.replaceAll("_", " ");
}

function isActivePath(pathname: string, href: string): boolean {
  return href === "/dashboard"
    ? pathname === href
    : pathname === href || pathname.startsWith(`${href}/`);
}

export function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { status, user, logout, refresh } = useSession();
  const router = useRouter();
  const pathname = usePathname();
  const [logoutError, setLogoutError] = useState("");

  useEffect(() => {
    if (status === "unauthenticated") {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    }
  }, [pathname, router, status]);

  if (status === "loading") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#f7f5f0] px-6">
        <div className="rounded-2xl border border-stone-200 bg-white px-6 py-5 text-sm text-stone-600 shadow-sm">
          Checking your secure school session…
        </div>
      </main>
    );
  }
  if (status === "error") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#f7f5f0] px-6">
        <section className="w-full max-w-md rounded-3xl border border-stone-200 bg-white p-8 shadow-sm">
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-800">
            Connection issue
          </p>
          <h1 className="mt-3 text-2xl font-bold text-stone-900">
            We couldn&apos;t verify your session
          </h1>
          <p className="mt-2 text-sm leading-6 text-stone-600">
            Check your connection to the school service and try again.
          </p>
          <button
            className="mt-6 rounded-xl bg-red-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-red-950"
            onClick={() => void refresh()}
            type="button"
          >
            Try again
          </button>
        </section>
      </main>
    );
  }
  if (!user) return null;

  const roleNavigation = navigation.filter(
    (item) => !item.roles || item.roles.includes(user.role),
  );

  function signOut() {
    setLogoutError("");
    void logout()
      .then(() => router.replace("/login"))
      .catch(() => setLogoutError("Could not sign out. Please try again."));
  }

  function renderNavigation(mobile = false) {
    return roleNavigation.map((item) => {
      const active = isActivePath(pathname, item.href);
      return (
        <Link
          aria-current={active ? "page" : undefined}
          className={
            mobile
              ? `shrink-0 rounded-full px-4 py-2 text-sm font-semibold transition ${
                  active
                    ? "bg-red-900 text-white"
                    : "text-stone-600 hover:bg-stone-100 hover:text-red-950"
                }`
              : `flex items-start gap-3 rounded-2xl px-3 py-3 transition ${
                  active
                    ? "bg-red-50 text-red-950 ring-1 ring-red-100"
                    : "text-stone-600 hover:bg-stone-50 hover:text-red-950"
                }`
          }
          href={item.href}
          key={item.href}
        >
          {!mobile && (
            <span
              aria-hidden="true"
              className={`mt-1 h-2.5 w-2.5 shrink-0 rounded-full ${
                active ? "bg-amber-500" : "bg-stone-300"
              }`}
            />
          )}
          <span>
            <span className="block text-sm font-semibold">{item.label}</span>
            {!mobile && (
              <span className="mt-0.5 block text-xs text-stone-500">
                {item.description}
              </span>
            )}
          </span>
        </Link>
      );
    });
  }

  return (
    <div className="min-h-screen bg-[#f7f5f0] text-stone-900">
      <header className="sticky top-0 z-30 border-b border-stone-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-[1600px] items-center justify-between gap-4 px-4 py-3 sm:px-6 lg:px-8">
          <Link className="flex min-w-0 items-center gap-3" href="/dashboard">
            <Image
              alt=""
              className="h-11 w-11 shrink-0 rounded-xl object-cover"
              height={96}
              src="/sheyn-logo.jpg"
              width={96}
            />
            <span className="min-w-0">
              <span className="block truncate text-sm font-extrabold tracking-wide text-red-950">
                SHEYN INTERNATIONAL SCHOOL
              </span>
              <span className="mt-0.5 hidden text-xs text-stone-500 sm:block">
                School management portal
              </span>
            </span>
          </Link>

          <div className="flex shrink-0 items-center gap-3">
            <div className="hidden text-right sm:block">
              <p className="max-w-48 truncate text-sm font-semibold text-stone-800">
                {user.name}
              </p>
              <p className="text-[11px] font-semibold uppercase tracking-wide text-red-800">
                {roleTitle(user.role)}
              </p>
            </div>
            <button
              className="rounded-xl border border-stone-300 px-3 py-2 text-xs font-bold text-stone-700 transition hover:border-red-800 hover:text-red-900 sm:px-4 sm:text-sm"
              onClick={signOut}
              type="button"
            >
              Sign out
            </button>
          </div>
        </div>
        <nav
          aria-label="Portal navigation"
          className="flex gap-2 overflow-x-auto border-t border-stone-100 px-4 py-2 lg:hidden"
        >
          {renderNavigation(true)}
        </nav>
      </header>

      {logoutError && (
        <p
          aria-live="polite"
          className="mx-auto mt-4 max-w-[1600px] px-4 text-sm text-red-800 sm:px-6 lg:px-8"
          role="alert"
        >
          {logoutError}
        </p>
      )}

      <div className="mx-auto flex min-h-[calc(100vh-4.25rem)] max-w-[1600px]">
        <aside className="sticky top-[4.25rem] hidden h-[calc(100vh-4.25rem)] w-64 shrink-0 flex-col border-r border-stone-200 bg-white px-4 py-7 lg:flex">
          <p className="mb-3 px-3 text-[11px] font-bold uppercase tracking-[0.2em] text-stone-400">
            Workspace
          </p>
          <nav aria-label="Main navigation" className="space-y-1">
            {renderNavigation()}
          </nav>
          <div className="mt-auto rounded-2xl bg-[#fff9ed] p-4">
            <p className="text-xs font-bold text-red-950">Pursuit of Excellence</p>
            <p className="mt-1 text-xs leading-5 text-stone-600">
              A shared space for the SHEYN school community.
            </p>
          </div>
        </aside>

        <main className="min-w-0 flex-1 px-4 py-6 sm:px-6 sm:py-8 lg:px-10 lg:py-10">
          {children}
        </main>
      </div>
    </div>
  );
}
