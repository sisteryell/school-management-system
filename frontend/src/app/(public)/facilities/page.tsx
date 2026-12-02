import type { Metadata } from "next";
import Link from "next/link";

import { PageHeading } from "@/components/public-site/page-heading";
import { schoolProfile } from "@/lib/site-config";

export const metadata: Metadata = {
  title: "Facilities",
  description: `Learn about the learning environment at ${schoolProfile.name}.`,
};

export default function FacilitiesPage() {
  return (
    <>
      <PageHeading
        description="A positive learning environment supports curiosity, confidence, and a sense of belonging."
        eyebrow="Our environment"
        title="Room to learn, discover, and grow."
      />
      <section className="mx-auto grid max-w-7xl gap-12 px-6 py-16 lg:grid-cols-[1fr_0.75fr]">
        <div className="space-y-6 text-stone-700">
          <h2 className="text-2xl font-semibold text-red-950">A welcoming place to learn</h2>
          <p className="leading-7">
            SHEYN INTERNATIONAL SCHOOL is located in {schoolProfile.city}. The school is committed
            to a supportive environment where students can focus on learning, develop their
            abilities, and take part in the life of the school.
          </p>
          <p className="leading-7">
            Campus facilities and access arrangements can change. Please contact the school to
            confirm current facilities or arrange a visit before travelling.
          </p>
          <Link
            className="inline-flex rounded-full bg-red-900 px-5 py-3 text-sm font-semibold text-white hover:bg-red-950"
            href="/contact"
          >
            Ask about a campus visit
          </Link>
        </div>
        <aside className="rounded-3xl border border-amber-200 bg-[#fff9ed] p-8">
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-amber-800">Visit us</p>
          <h2 className="mt-3 text-2xl font-semibold text-red-950">{schoolProfile.city}</h2>
          <p className="mt-3 text-sm leading-6 text-stone-600">
            Contact our team to confirm the school address, visiting hours, and accessibility
            arrangements.
          </p>
          <a
            className="mt-5 inline-block break-all text-sm font-semibold text-red-900 underline underline-offset-4"
            href={`mailto:${schoolProfile.email}`}
          >
            {schoolProfile.email}
          </a>
        </aside>
      </section>
    </>
  );
}
