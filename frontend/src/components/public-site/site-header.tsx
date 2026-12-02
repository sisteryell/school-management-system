"use client";

import Image from "next/image";
import Link from "next/link";
import { useState } from "react";

import { publicNavigation, schoolProfile } from "@/lib/site-config";

function NavigationLinks({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <>
      {publicNavigation.map((item) => (
        <Link
          className="rounded-full px-3 py-2 text-sm font-medium text-stone-700 transition hover:bg-red-50 hover:text-red-900"
          href={item.href}
          key={item.href}
          onClick={onNavigate}
        >
          {item.label}
        </Link>
      ))}
    </>
  );
}

export function SiteHeader() {
  const [menuOpen, setMenuOpen] = useState(false);
  return (
    <>
      <div className="hidden bg-red-950 text-xs text-white sm:block">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-6 py-2">
          <span>{schoolProfile.address}</span>
          <a className="hover:text-amber-300" href={`mailto:${schoolProfile.email}`}>
            {schoolProfile.email}
          </a>
        </div>
      </div>
      <header className="sticky top-0 z-30 border-b border-amber-200/80 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <Link
            aria-label={`${schoolProfile.name} home`}
            className="flex min-w-0 items-center gap-3"
            href="/"
          >
            <Image
              alt={`${schoolProfile.name} emblem`}
              className="h-12 w-12 shrink-0 rounded-xl object-cover"
              height={96}
              priority
              src="/sheyn-logo.jpg"
              width={96}
            />
            <span className="min-w-0">
              <span className="block truncate text-sm font-extrabold tracking-wide text-red-950 sm:text-base">
                {schoolProfile.name}
              </span>
              <span className="block text-xs font-medium uppercase tracking-[0.18em] text-amber-700">
                {schoolProfile.tagline}
              </span>
            </span>
          </Link>

          <nav aria-label="Main navigation" className="hidden items-center gap-1 2xl:flex">
            <NavigationLinks />
          </nav>

          <div className="hidden items-center gap-2 2xl:flex">
            <Link
              className="rounded-full px-4 py-2 text-sm font-semibold text-red-900 hover:bg-red-50"
              href="/login"
            >
              Portal login
            </Link>
            <Link
              className="rounded-full bg-red-900 px-4 py-2 text-sm font-semibold text-white transition hover:bg-red-950"
              href="/login"
            >
              Pay fees
            </Link>
          </div>

          <div className="relative 2xl:hidden">
            <button
              aria-controls="mobile-site-navigation"
              aria-expanded={menuOpen}
              className="rounded-full border border-stone-300 px-4 py-2 text-sm font-semibold text-red-950 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-800"
              onClick={() => setMenuOpen((open) => !open)}
              type="button"
            >
              {menuOpen ? "Close" : "Menu"}
            </button>
            {menuOpen && (
            <nav
              aria-label="Mobile navigation"
              className="absolute right-0 top-12 z-40 grid w-64 gap-1 rounded-2xl border border-stone-200 bg-white p-3 shadow-lg"
              id="mobile-site-navigation"
            >
              <NavigationLinks onNavigate={() => setMenuOpen(false)} />
              <Link
                className="mt-1 rounded-full bg-red-900 px-3 py-2 text-center text-sm font-semibold text-white"
                href="/login"
                onClick={() => setMenuOpen(false)}
              >
                Portal login and fee payment
              </Link>
            </nav>
            )}
          </div>
        </div>
      </header>
    </>
  );
}
