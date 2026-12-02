import { Suspense } from "react";
import Image from "next/image";
import Link from "next/link";

import { AnnouncementList, EventList } from "@/components/public-site/content-lists";
import { getAnnouncements, getEvents } from "@/lib/site-content";
import { schoolProfile } from "@/lib/site-config";

export default function HomePage() {
  return (
    <>
      <HomeHero />
      <HomePhilosophy />
      <Suspense
        fallback={
          <section className="bg-[#fff9ed] px-6 py-16" role="status">
            Loading school updates...
          </section>
        }
      >
        <HomeUpdates />
      </Suspense>
      <HomeContact />
    </>
  );
}

function HomeHero() {
  return (
    <section className="relative isolate overflow-hidden bg-red-950">
      <div
        aria-hidden="true"
        className="absolute -right-36 -top-40 h-[34rem] w-[34rem] rounded-full border border-amber-300/20"
      />
      <div
        aria-hidden="true"
        className="absolute -right-14 -top-16 h-[27rem] w-[27rem] rounded-full border border-amber-300/20"
      />
      <div className="relative mx-auto grid max-w-7xl items-center gap-12 px-6 py-16 sm:py-24 lg:grid-cols-[1.25fr_0.75fr] lg:py-28">
        <div className="max-w-3xl">
          <p className="inline-flex items-center gap-2 rounded-full border border-amber-300/40 bg-white/5 px-4 py-2 text-xs font-semibold uppercase tracking-[0.2em] text-amber-200">
            <span className="h-1.5 w-1.5 rounded-full bg-amber-300" />
            {schoolProfile.city} · {schoolProfile.tagline}
          </p>
          <h1 className="mt-7 text-4xl font-semibold leading-tight tracking-tight text-white sm:text-6xl">
            Rooted in knowledge.
            <span className="block text-amber-300">Growing with purpose.</span>
          </h1>
          <p className="mt-6 max-w-2xl text-lg leading-8 text-red-100/85">
            A learning community shaped by curiosity, responsibility, and the confidence to follow
            every student&apos;s aspirations.
          </p>
          <div className="mt-9 flex flex-wrap gap-3">
            <Link
              className="rounded-full bg-amber-300 px-6 py-3 text-sm font-bold text-red-950 transition hover:bg-amber-200"
              href="/about"
            >
              Discover SHEYN
            </Link>
            <Link
              className="rounded-full border border-white/35 px-6 py-3 text-sm font-semibold text-white transition hover:bg-white/10"
              href="/login"
            >
              Parent and student portal
            </Link>
          </div>
          <div className="mt-12 flex flex-wrap gap-x-8 gap-y-3 border-t border-white/15 pt-5 text-sm text-red-100/75">
            <span>Knowledge with purpose</span>
            <span>Character and responsibility</span>
            <span>Aspirations without limits</span>
          </div>
        </div>
        <div className="relative mx-auto w-full max-w-sm">
          <div className="absolute -inset-4 rotate-3 rounded-[2rem] border border-amber-300/50" />
          <div className="relative overflow-hidden rounded-[1.7rem] bg-amber-300 p-3">
            <Image
              alt={`${schoolProfile.name} emblem and pursuit of excellence motto`}
              className="h-auto w-full rounded-2xl"
              height={960}
              priority
              src="/sheyn-logo.jpg"
              width={960}
            />
          </div>
          <p className="mt-5 text-center text-xs font-semibold uppercase tracking-[0.2em] text-amber-200">
            {schoolProfile.name}
          </p>
        </div>
      </div>
    </section>
  );
}

function HomePhilosophy() {
  return (
    <section className="mx-auto grid max-w-7xl gap-10 px-6 py-20 lg:grid-cols-[0.8fr_1.2fr]">
      <div>
        <p className="text-xs font-bold uppercase tracking-[0.22em] text-red-800">
          Our philosophy
        </p>
        <h2 className="mt-3 text-3xl font-semibold tracking-tight text-red-950 sm:text-4xl">
          Education that opens new branches of possibility.
        </h2>
        <p className="mt-5 leading-7 text-stone-600">{schoolProfile.about}</p>
        <Link
          className="mt-6 inline-flex font-semibold text-red-900 underline decoration-amber-500 decoration-2 underline-offset-4 hover:text-red-700"
          href="/about"
        >
          Read about our school
        </Link>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        {[
          ["Knowledge", "A strong foundation for asking questions and understanding the world."],
          ["Responsibility", "The values and care that help young people contribute to others."],
          ["Aspiration", "Encouragement to pursue meaningful goals with confidence."],
        ].map(([title, description], index) => (
          <article className="rounded-3xl border border-stone-200 bg-[#fffaf0] p-6" key={title}>
            <span className="text-sm font-bold text-amber-800">0{index + 1}</span>
            <h3 className="mt-7 text-xl font-semibold text-red-950">{title}</h3>
            <p className="mt-3 text-sm leading-6 text-stone-600">{description}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

async function HomeUpdates() {
  const [announcementResult, eventResult] = await Promise.allSettled([
    getAnnouncements(),
    getEvents(),
  ]);
  const announcements =
    announcementResult.status === "fulfilled" ? announcementResult.value : [];
  const events = eventResult.status === "fulfilled" ? eventResult.value : [];
  const updatesUnavailable =
    announcementResult.status === "rejected" || eventResult.status === "rejected";

  return (
    <section className="bg-[#fff9ed] py-16">
      <div className="mx-auto grid max-w-7xl gap-12 px-6 lg:grid-cols-2">
        {updatesUnavailable && (
          <p className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-stone-700 lg:col-span-2">
            School updates are temporarily unavailable. Please try again later or contact the
            school directly.
          </p>
        )}
        <div>
          <div className="mb-6 flex items-end justify-between gap-4">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-800">Stay informed</p>
              <h2 className="mt-2 text-2xl font-semibold text-red-950">Latest announcements</h2>
            </div>
            <Link className="text-sm font-semibold text-red-900 hover:underline" href="/announcements">
              All news
            </Link>
          </div>
          <AnnouncementList items={announcements.slice(0, 2)} />
        </div>
        <div>
          <div className="mb-6 flex items-end justify-between gap-4">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-800">Together at SHEYN</p>
              <h2 className="mt-2 text-2xl font-semibold text-red-950">Upcoming events</h2>
            </div>
            <Link className="text-sm font-semibold text-red-900 hover:underline" href="/events">
              All events
            </Link>
          </div>
          <EventList items={events.slice(0, 2)} />
        </div>
      </div>
    </section>
  );
}

function HomeContact() {
  return (
    <section className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-6 px-6 py-16 sm:flex-row sm:items-center">
      <div>
        <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-800">Begin a conversation</p>
        <h2 className="mt-2 text-2xl font-semibold text-red-950">
          Learn more about the SHEYN community.
        </h2>
      </div>
      <Link
        className="rounded-full bg-red-900 px-6 py-3 text-sm font-semibold text-white hover:bg-red-950"
        href="/contact"
      >
        Contact the school
      </Link>
    </section>
  );
}
