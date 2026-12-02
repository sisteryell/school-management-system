import type { Metadata } from "next";

import { PageHeading } from "@/components/public-site/page-heading";
import { schoolProfile } from "@/lib/site-config";

export const metadata: Metadata = {
  title: "Academics",
  description: `Explore the learning philosophy of ${schoolProfile.name}.`,
};

const learningPillars = [
  {
    number: "01",
    title: "Build understanding",
    description:
      "Learning begins with curiosity. Students are encouraged to ask questions, connect ideas, and develop a sound foundation of knowledge.",
  },
  {
    number: "02",
    title: "Practice with purpose",
    description:
      "Thoughtful practice helps students strengthen skills, take responsibility for progress, and approach new challenges with confidence.",
  },
  {
    number: "03",
    title: "Grow beyond the classroom",
    description:
      "Education also develops communication, consideration for others, and the capacity to make responsible choices.",
  },
];

export default function AcademicsPage() {
  return (
    <>
      <PageHeading
        description="A learning approach rooted in knowledge and directed toward the confidence to follow each student's aspirations."
        eyebrow="Learning at SHEYN"
        title="Curiosity today. Capability for tomorrow."
      />
      <section className="mx-auto max-w-7xl px-6 py-16">
        <div className="grid gap-5 md:grid-cols-3">
          {learningPillars.map((pillar) => (
            <article className="rounded-3xl border border-stone-200 bg-white p-7" key={pillar.number}>
              <span className="text-sm font-bold text-amber-800">{pillar.number}</span>
              <h2 className="mt-5 text-xl font-semibold text-red-950">{pillar.title}</h2>
              <p className="mt-3 text-sm leading-7 text-stone-600">{pillar.description}</p>
            </article>
          ))}
        </div>
        <div className="mt-12 rounded-3xl bg-[#fff9ed] p-8 sm:p-10">
          <p className="max-w-3xl text-lg leading-8 text-stone-700">
            SHEYN&apos;s curriculum is deeply rooted in the fertile grounds of knowledge. For
            current class offerings, curriculum details, or academic enquiries, please contact
            the school.
          </p>
          <a
            className="mt-5 inline-flex font-semibold text-red-900 underline decoration-amber-500 decoration-2 underline-offset-4"
            href={`mailto:${schoolProfile.email}`}
          >
            Ask an academic question
          </a>
        </div>
      </section>
    </>
  );
}
