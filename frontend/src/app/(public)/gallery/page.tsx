import type { Metadata } from "next";
import { Suspense } from "react";

import { GalleryGrid } from "@/components/public-site/content-lists";
import { PageHeading } from "@/components/public-site/page-heading";
import { getGalleryItems } from "@/lib/site-content";
import { schoolProfile } from "@/lib/site-config";

export const metadata: Metadata = {
  title: "Gallery",
  description: `Photographs and moments from ${schoolProfile.name}.`,
};

export default function GalleryPage() {
  return (
    <>
      <PageHeading
        description="A collection of moments shared by the school community."
        eyebrow="School life"
        title="The SHEYN gallery"
      />
      <Suspense
        fallback={
          <section className="mx-auto max-w-7xl px-6 py-14" role="status">
            Loading gallery...
          </section>
        }
      >
        <GalleryContent />
      </Suspense>
    </>
  );
}

async function GalleryContent() {
  const items = await getGalleryItems();
  return (
    <section className="mx-auto max-w-7xl px-6 py-14">
      <GalleryGrid items={items} />
    </section>
  );
}
