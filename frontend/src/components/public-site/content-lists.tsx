import Image from "next/image";

import { formatSiteDate, type Announcement, type GalleryItem, type SchoolEvent } from "@/lib/site-content";

export function AnnouncementList({ items }: { items: Announcement[] }) {
  if (!items.length) {
    return (
      <p className="rounded-2xl bg-stone-50 p-6 text-sm text-stone-600">
        No announcements have been published yet. Please check back for school updates.
      </p>
    );
  }
  return (
    <div className="grid gap-4">
      {items.map((item) => (
        <article className="rounded-2xl border border-stone-200 bg-white p-6" key={item.id}>
          <p className="text-xs font-semibold uppercase tracking-wide text-amber-800">
            {item.published_at ? formatSiteDate(item.published_at) : "School update"}
          </p>
          <h2 className="mt-2 text-xl font-semibold text-red-950">{item.title}</h2>
          {item.summary && <p className="mt-2 font-medium text-stone-700">{item.summary}</p>}
          <p className="mt-3 whitespace-pre-wrap text-sm leading-7 text-stone-600">{item.body}</p>
        </article>
      ))}
    </div>
  );
}

export function EventList({ items }: { items: SchoolEvent[] }) {
  if (!items.length) {
    return (
      <p className="rounded-2xl bg-stone-50 p-6 text-sm text-stone-600">
        There are no upcoming events published at this time.
      </p>
    );
  }
  return (
    <div className="grid gap-5 md:grid-cols-2">
      {items.map((item) => (
        <article className="overflow-hidden rounded-3xl border border-stone-200 bg-white" key={item.id}>
          {item.image_url && (
            <Image
              alt=""
              className="h-52 w-full object-cover"
              height={520}
              src={item.image_url}
              unoptimized
              width={900}
            />
          )}
          <div className="p-6">
            <p className="text-xs font-bold uppercase tracking-wide text-amber-800">
              {formatSiteDate(item.starts_at)}
            </p>
            <h2 className="mt-2 text-xl font-semibold text-red-950">{item.title}</h2>
            {item.location && <p className="mt-1 text-sm font-medium text-stone-600">{item.location}</p>}
            <p className="mt-3 whitespace-pre-wrap text-sm leading-7 text-stone-600">
              {item.description}
            </p>
          </div>
        </article>
      ))}
    </div>
  );
}

export function GalleryGrid({ items }: { items: GalleryItem[] }) {
  if (!items.length) {
    return (
      <p className="rounded-2xl bg-stone-50 p-6 text-sm text-stone-600">
        The school gallery is being prepared. Published photographs will appear here.
      </p>
    );
  }
  return (
    <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
      {items.map((item) => (
        <figure className="overflow-hidden rounded-3xl border border-stone-200 bg-white" key={item.id}>
          <Image
            alt={item.image_alt}
            className="aspect-[4/3] w-full object-cover"
            height={600}
            src={item.image_url}
            unoptimized
            width={800}
          />
          <figcaption className="p-5">
            <h2 className="font-semibold text-red-950">{item.title}</h2>
            {item.caption && <p className="mt-1 text-sm leading-6 text-stone-600">{item.caption}</p>}
          </figcaption>
        </figure>
      ))}
    </div>
  );
}
