import type { Metadata } from "next";

import { ContactForm } from "@/components/public-site/contact-form";
import { PageHeading } from "@/components/public-site/page-heading";
import { schoolProfile } from "@/lib/site-config";

export const metadata: Metadata = {
  title: "Contact",
  description: `Contact ${schoolProfile.name} in ${schoolProfile.city}.`,
};

export default function ContactPage() {
  return (
    <>
      <PageHeading
        description="For school, academic, or admissions enquiries, reach the team using the details below or send a message."
        eyebrow="Contact SHEYN"
        title="We would be glad to hear from you."
      />
      <section className="mx-auto grid max-w-7xl gap-12 px-6 py-14 lg:grid-cols-[0.7fr_1.3fr]">
        <aside className="h-fit rounded-3xl bg-red-950 p-8 text-white">
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-amber-300">
            School office
          </p>
          <h2 className="mt-3 text-2xl font-semibold">{schoolProfile.name}</h2>
          <p className="mt-2 text-sm text-red-100/80">{schoolProfile.address}</p>
          <a
            className="mt-7 block break-all text-sm text-amber-200 underline underline-offset-4"
            href={`mailto:${schoolProfile.email}`}
          >
            {schoolProfile.email}
          </a>
          <div className="mt-5 grid gap-3">
            {schoolProfile.phones.map((phone) => (
              <a
                className="text-sm text-red-100 hover:text-white"
                href={`tel:${phone.replaceAll(" ", "")}`}
                key={phone}
              >
                {phone}
              </a>
            ))}
          </div>
          <p className="mt-7 border-t border-white/15 pt-5 text-xs leading-5 text-red-100/70">
            Please contact the school to confirm its current address, office hours, and visiting
            arrangements.
          </p>
        </aside>
        <div className="rounded-3xl border border-stone-200 bg-white p-6 sm:p-9">
          <h2 className="text-xl font-semibold text-red-950">Send an enquiry</h2>
          <p className="mt-2 text-sm leading-6 text-stone-600">
            A school administrator can review your message. Avoid sending sensitive student or
            payment details.
          </p>
          <div className="mt-7">
            <ContactForm />
          </div>
        </div>
      </section>
    </>
  );
}
