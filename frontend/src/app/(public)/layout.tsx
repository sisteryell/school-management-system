import type { Metadata } from "next";
import { Suspense } from "react";

import { SiteFooter } from "@/components/public-site/site-footer";
import { SiteHeader } from "@/components/public-site/site-header";
import { schoolProfile } from "@/lib/site-config";

export const metadata: Metadata = {
  title: {
    default: schoolProfile.name,
    template: `%s | ${schoolProfile.name}`,
  },
  description: `${schoolProfile.name} in ${schoolProfile.city}. ${schoolProfile.tagline}.`,
};

export default function PublicLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <div className="min-h-screen bg-white text-stone-900">
      <SiteHeader />
      <main>
        <Suspense
          fallback={
            <div className="mx-auto max-w-7xl px-6 py-16" role="status">
              Loading school information...
            </div>
          }
        >
          {children}
        </Suspense>
      </main>
      <Suspense fallback={null}>
        <SiteFooter />
      </Suspense>
    </div>
  );
}
