import type { Metadata } from "next";

import { PageHeading } from "@/components/public-site/page-heading";
import { schoolProfile } from "@/lib/site-config";

export const metadata: Metadata = {
  title: "About the School",
  description: `Learn about the educational philosophy of ${schoolProfile.name}.`,
};

export default function AboutPage() {
  return (
    <>
      <PageHeading
        description="A school philosophy shaped by learning, responsibility, and the belief that every student can pursue a meaningful future."
        eyebrow="About SHEYN"
        title="Knowledge grows when it is shared."
      />
      <section className="mx-auto grid max-w-7xl gap-12 px-6 py-16 lg:grid-cols-[0.7fr_1.3fr]">
        <div className="rounded-3xl bg-red-950 p-8 text-white sm:p-10">
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-amber-300">Our motto</p>
          <p className="mt-5 text-3xl font-semibold leading-tight">{schoolProfile.tagline}</p>
          <div className="mt-8 h-1 w-16 bg-amber-300" />
          <p className="mt-6 text-sm leading-7 text-red-100/80">
            Learning can provide shelter, direction, and opportunity—like branches reaching outward
            from a strong foundation.
          </p>
        </div>
        <div className="space-y-6">
          <p className="text-lg leading-8 text-stone-700">{schoolProfile.about}</p>
          <div className="grid gap-4 sm:grid-cols-2">
            <article className="rounded-2xl border border-stone-200 p-6">
              <h2 className="font-semibold text-red-950">A foundation in knowledge</h2>
              <p className="mt-2 text-sm leading-6 text-stone-600">
                We value thoughtful learning that helps students understand ideas and apply them
                with purpose.
              </p>
            </article>
            <article className="rounded-2xl border border-stone-200 p-6">
              <h2 className="font-semibold text-red-950">A future shaped by character</h2>
              <p className="mt-2 text-sm leading-6 text-stone-600">
                We aim to nurture responsible, capable citizens who can contribute to their
                communities and follow their aspirations.
              </p>
            </article>
          </div>
          <p className="text-sm text-stone-500">{schoolProfile.address}</p>
        </div>
      </section>
    </>
  );
}
