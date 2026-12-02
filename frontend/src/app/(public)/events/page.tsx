import type { Metadata } from "next";
import { Suspense } from "react";

import { EventList } from "@/components/public-site/content-lists";
import { PageHeading } from "@/components/public-site/page-heading";
import { getEvents } from "@/lib/site-content";
import { schoolProfile } from "@/lib/site-config";

export const metadata: Metadata = {
  title: "Events",
  description: `Upcoming events at ${schoolProfile.name}.`,
};

export default function EventsPage() {
  return (
    <>
      <PageHeading
        description="Find upcoming events and activities published by the school."
        eyebrow="School calendar"
        title="Events at SHEYN"
      />
      <Suspense
        fallback={
          <section className="mx-auto max-w-7xl px-6 py-14" role="status">
            Loading events...
          </section>
        }
      >
        <EventContent />
      </Suspense>
    </>
  );
}

async function EventContent() {
  const events = await getEvents();
  return (
    <section className="mx-auto max-w-7xl px-6 py-14">
      <EventList items={events} />
    </section>
  );
}
