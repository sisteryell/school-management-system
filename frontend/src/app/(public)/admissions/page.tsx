import type { Metadata } from "next";
import Link from "next/link";

import { PageHeading } from "@/components/public-site/page-heading";
import { schoolProfile } from "@/lib/site-config";

export const metadata: Metadata = {
  title: "Admissions",
  description: `Contact ${schoolProfile.name} in ${schoolProfile.city} about admissions.`,
};

const enquirySteps = [
  ["Start an enquiry", "Tell us about the class or academic year you are asking about."],
  ["Speak with the school", "Our team can explain current availability and the admission process."],
  ["Confirm requirements", "Request the current forms, documents, dates, and any applicable fees."],
];

export default function AdmissionsPage() {
  return (
    <>
      <PageHeading
        description="We welcome enquiries from families who would like to learn more about SHEYN INTERNATIONAL SCHOOL."
        eyebrow="Admissions"
        title="Take the first step with a conversation."
      />
      <section className="mx-auto grid max-w-7xl gap-12 px-6 py-16 lg:grid-cols-[1fr_0.7fr]">
        <div>
          <ol className="grid gap-4">
            {enquirySteps.map(([title, description], index) => (
              <li className="flex gap-5 rounded-2xl border border-stone-200 p-6" key={title}>
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-amber-100 text-sm font-bold text-red-900">
                  {index + 1}
                </span>
                <div>
                  <h2 className="font-semibold text-red-950">{title}</h2>
                  <p className="mt-2 text-sm leading-6 text-stone-600">{description}</p>
                </div>
              </li>
            ))}
          </ol>
          <p className="mt-6 text-sm leading-6 text-stone-500">
            Admission availability, age criteria, required documents, and timelines may vary. The
            school will confirm the current requirements directly; this website does not accept or
            confirm an admission application.
          </p>
        </div>
        <aside className="h-fit rounded-3xl bg-red-950 p-8 text-white">
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-amber-300">
            Contact admissions
          </p>
          <h2 className="mt-3 text-2xl font-semibold">Ask us about the next steps.</h2>
          <p className="mt-3 text-sm leading-6 text-red-100/80">
            Share your enquiry and a member of the school team can follow up using the contact
            details you provide.
          </p>
          <Link
            className="mt-6 inline-flex rounded-full bg-amber-300 px-5 py-3 text-sm font-bold text-red-950 hover:bg-amber-200"
            href="/contact"
          >
            Send an enquiry
          </Link>
          <a
            className="mt-5 block break-all text-sm text-amber-200 underline underline-offset-4"
            href={`mailto:${schoolProfile.email}`}
          >
            {schoolProfile.email}
          </a>
        </aside>
      </section>
    </>
  );
}
