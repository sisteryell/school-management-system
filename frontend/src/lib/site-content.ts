const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export type Announcement = {
  id: string;
  title: string;
  slug: string;
  summary: string | null;
  body: string;
  published_at: string | null;
};

export type SchoolEvent = {
  id: string;
  title: string;
  slug: string;
  description: string;
  starts_at: string;
  ends_at: string | null;
  location: string | null;
  image_url: string | null;
};

export type GalleryItem = {
  id: string;
  title: string;
  caption: string | null;
  image_url: string;
  image_alt: string;
};

async function getPublishedContent<T>(resource: string): Promise<T[]> {
  const response = await fetch(`${apiBaseUrl}/public/${resource}`, {
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(`Unable to load public ${resource} (${response.status})`);
  }
  const data = (await response.json()) as T[];
  if (!Array.isArray(data)) {
    throw new Error(`The public ${resource} response was invalid`);
  }
  return data;
}

export function getAnnouncements(): Promise<Announcement[]> {
  return getPublishedContent<Announcement>("announcements");
}

export function getEvents(upcomingOnly = true): Promise<SchoolEvent[]> {
  const query = upcomingOnly ? "?upcoming_only=true" : "?upcoming_only=false";
  return getPublishedContent<SchoolEvent>(`events${query}`);
}

export function getGalleryItems(): Promise<GalleryItem[]> {
  return getPublishedContent<GalleryItem>("gallery");
}

export function formatSiteDate(value: string): string {
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "long",
    timeZone: "Asia/Kolkata",
  }).format(new Date(value));
}
