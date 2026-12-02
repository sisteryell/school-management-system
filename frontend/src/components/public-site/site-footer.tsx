import Link from "next/link";
import { connection } from "next/server";

import { publicNavigation, schoolProfile } from "@/lib/site-config";

export async function SiteFooter() {
  await connection();

  return (
    <footer className="mt-20 bg-red-950 text-red-50">
      <div className="mx-auto grid max-w-7xl gap-10 px-6 py-12 md:grid-cols-[1.4fr_1fr_1fr]">
        <div>
          <p className="text-sm font-extrabold tracking-[0.12em]">{schoolProfile.name}</p>
          <p className="mt-3 max-w-md text-sm leading-6 text-red-100/80">
            {schoolProfile.tagline}. Growing through knowledge, purpose, and care.
          </p>
          <p className="mt-4 text-sm text-amber-300">{schoolProfile.address}</p>
        </div>
        <div>
          <h2 className="text-sm font-bold text-amber-300">Explore</h2>
          <nav aria-label="Footer navigation" className="mt-3 grid grid-cols-2 gap-2">
            {publicNavigation.map((item) => (
              <Link
                className="text-sm text-red-100/80 hover:text-white"
                href={item.href}
                key={item.href}
              >
                {item.label}
              </Link>
            ))}
          </nav>
        </div>
        <div>
          <h2 className="text-sm font-bold text-amber-300">Get in touch</h2>
          <a
            className="mt-3 block break-all text-sm text-red-100/80 hover:text-white"
            href={`mailto:${schoolProfile.email}`}
          >
            {schoolProfile.email}
          </a>
          <div className="mt-3 grid gap-2">
            {schoolProfile.phones.map((phone) => (
              <a
                className="text-sm text-red-100/80 hover:text-white"
                href={`tel:${phone.replaceAll(" ", "")}`}
                key={phone}
              >
                {phone}
              </a>
            ))}
          </div>
          <Link
            className="mt-5 inline-block text-sm font-semibold text-amber-300 hover:text-amber-200"
            href="/login"
          >
            Parent and student portal
          </Link>
        </div>
      </div>
      <div className="border-t border-white/10">
        <p className="mx-auto max-w-7xl px-6 py-4 text-xs text-red-100/60">
          © {new Date().getFullYear()} {schoolProfile.name}. All rights reserved.
        </p>
      </div>
    </footer>
  );
}
