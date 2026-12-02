import type { Metadata } from "next";
import { Suspense } from "react";

import { AnnouncementList } from "@/components/public-site/content-lists";
import { PageHeading } from "@/components/public-site/page-heading";
import { getAnnouncements } from "@/lib/site-content";
import { schoolProfile } from "@/lib/site-config";

export const metadata: Metadata = {
  title: "Announcements",
  description: `News and announcements from ${schoolProfile.name}.`,
};

export default function AnnouncementsPage() {
  return (
    <>
      <PageHeading
        description="Updates published by the school for families and the wider community."
        eyebrow="News and notices"
        title="Announcements"
      />
      <Suspense
        fallback={
          <section className="mx-auto max-w-4xl px-6 py-14" role="status">
            Loading announcements...
          </section>
        }
      >
        <AnnouncementContent />
      </Suspense>
    </>
  );
}

async function AnnouncementContent() {
  const announcements = await getAnnouncements();
  return (
    <section className="mx-auto max-w-4xl px-6 py-14">
      <AnnouncementList items={announcements} />
    </section>
  );
}
