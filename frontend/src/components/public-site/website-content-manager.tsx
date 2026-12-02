"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { useSession } from "@/components/auth/session-provider";

type Tab = "announcements" | "events" | "gallery" | "messages";
type Publishable = { id: string; is_published: boolean };
type AnnouncementItem = Publishable & {
  title: string;
  slug: string;
  summary: string | null;
  body: string;
  published_at: string | null;
};
type EventItem = Publishable & {
  title: string;
  slug: string;
  description: string;
  starts_at: string;
  ends_at: string | null;
  location: string | null;
  image_url: string | null;
};
type GalleryItem = Publishable & {
  title: string;
  caption: string | null;
  image_url: string;
  image_alt: string;
  display_order: number;
};
type ContactMessage = {
  id: string;
  name: string;
  email: string;
  phone: string | null;
  subject: string;
  message: string;
  status: "NEW" | "READ" | "CLOSED";
  created_at: string;
};

const tabs: { id: Tab; label: string }[] = [
  { id: "announcements", label: "Announcements" },
  { id: "events", label: "Events" },
  { id: "gallery", label: "Gallery" },
  { id: "messages", label: "Contact messages" },
];

const fieldClass =
  "mt-1 w-full rounded-xl border border-stone-300 bg-white px-3 py-2.5 text-sm text-stone-900 focus:border-red-800 focus:outline-none focus:ring-2 focus:ring-red-800/15";
const labelClass = "block text-sm font-medium text-stone-700";

async function responseError(response: Response): Promise<Error> {
  const body = (await response.json().catch(() => null)) as
    | { detail?: string | { msg?: string }[] }
    | null;
  if (typeof body?.detail === "string") return new Error(body.detail);
  if (Array.isArray(body?.detail)) {
    return new Error(body.detail.map((issue) => issue.msg).filter(Boolean).join(" "));
  }
  return new Error(`Request failed (${response.status})`);
}

function localDateTime(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
}

function utcDateTime(value: string): string {
  return value ? new Date(value).toISOString() : "";
}

function EditButton({ onClick }: { onClick: () => void }) {
  return (
    <button
      className="rounded-full border border-stone-300 px-3 py-1.5 text-xs font-semibold text-stone-700 hover:border-red-800 hover:text-red-900"
      onClick={onClick}
      type="button"
    >
      Edit
    </button>
  );
}

async function fetchSiteContent(
  apiFetch: (path: string, init?: RequestInit) => Promise<Response>,
) {
  const paths = [
    "/site-content/announcements",
    "/site-content/events",
    "/site-content/gallery",
    "/site-content/contact-messages",
  ];
  const responses = await Promise.all(paths.map((path) => apiFetch(path)));
  const failed = responses.find((response) => !response.ok);
  if (failed) throw await responseError(failed);
  const [announcements, events, gallery, messages] = await Promise.all(
    responses.map((response) => response.json()),
  );
  return {
    announcements: announcements as AnnouncementItem[],
    events: events as EventItem[],
    gallery: gallery as GalleryItem[],
    messages: messages as ContactMessage[],
  };
}

export function WebsiteContentManager() {
  const { user, apiFetch } = useSession();
  const [activeTab, setActiveTab] = useState<Tab>("announcements");
  const [announcements, setAnnouncements] = useState<AnnouncementItem[]>([]);
  const [events, setEvents] = useState<EventItem[]>([]);
  const [gallery, setGallery] = useState<GalleryItem[]>([]);
  const [messages, setMessages] = useState<ContactMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [announcementDraft, setAnnouncementDraft] = useState({
    title: "",
    slug: "",
    summary: "",
    body: "",
    is_published: false,
  });
  const [eventDraft, setEventDraft] = useState({
    title: "",
    slug: "",
    description: "",
    starts_at: "",
    ends_at: "",
    location: "",
    image_url: "",
    is_published: false,
  });
  const [galleryDraft, setGalleryDraft] = useState({
    title: "",
    caption: "",
    image_url: "",
    image_alt: "",
    display_order: "0",
    is_published: false,
  });

  const refreshContent = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const content = await fetchSiteContent(apiFetch);
      setAnnouncements(content.announcements);
      setEvents(content.events);
      setGallery(content.gallery);
      setMessages(content.messages);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load website content.");
    } finally {
      setLoading(false);
    }
  }, [apiFetch]);

  useEffect(() => {
    if (user?.role !== "ADMIN" && user?.role !== "SUPER_ADMIN") return;
    let active = true;
    async function loadContent() {
      try {
        const content = await fetchSiteContent(apiFetch);
        if (!active) return;
        setAnnouncements(content.announcements);
        setEvents(content.events);
        setGallery(content.gallery);
        setMessages(content.messages);
      } catch (reason) {
        if (active) {
          setError(reason instanceof Error ? reason.message : "Unable to load website content.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadContent();
    return () => {
      active = false;
    };
  }, [apiFetch, user?.role]);

  async function saveContent(
    resource: "announcements" | "events" | "gallery",
    payload: Record<string, string | number | boolean | null>,
  ) {
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const url = `/site-content/${resource}${editingId ? `/${editingId}` : ""}`;
      const response = await apiFetch(url, {
        method: editingId ? "PATCH" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!response.ok) throw await responseError(response);
      setNotice(`${resource.slice(0, -1)} ${editingId ? "updated" : "created"}.`);
      setEditingId(null);
      await refreshContent();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save this item.");
    } finally {
      setSaving(false);
    }
  }

  async function setPublished(
    resource: "announcements" | "events" | "gallery",
    item: Publishable,
  ) {
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch(`/site-content/${resource}/${item.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_published: !item.is_published }),
      });
      if (!response.ok) throw await responseError(response);
      setNotice(item.is_published ? "Content unpublished." : "Content published.");
      await refreshContent();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to update publication status.");
    } finally {
      setSaving(false);
    }
  }

  async function updateMessageStatus(message: ContactMessage, status: ContactMessage["status"]) {
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await apiFetch(`/site-content/contact-messages/${message.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      if (!response.ok) throw await responseError(response);
      setNotice("Contact message status updated.");
      await refreshContent();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to update the message.");
    } finally {
      setSaving(false);
    }
  }

  function editAnnouncement(item: AnnouncementItem) {
    setActiveTab("announcements");
    setEditingId(item.id);
    setAnnouncementDraft({
      title: item.title,
      slug: item.slug,
      summary: item.summary ?? "",
      body: item.body,
      is_published: item.is_published,
    });
  }

  function editEvent(item: EventItem) {
    setActiveTab("events");
    setEditingId(item.id);
    setEventDraft({
      title: item.title,
      slug: item.slug,
      description: item.description,
      starts_at: localDateTime(item.starts_at),
      ends_at: localDateTime(item.ends_at),
      location: item.location ?? "",
      image_url: item.image_url ?? "",
      is_published: item.is_published,
    });
  }

  function editGalleryItem(item: GalleryItem) {
    setActiveTab("gallery");
    setEditingId(item.id);
    setGalleryDraft({
      title: item.title,
      caption: item.caption ?? "",
      image_url: item.image_url,
      image_alt: item.image_alt,
      display_order: String(item.display_order),
      is_published: item.is_published,
    });
  }

  function cancelEdit() {
    setEditingId(null);
    setAnnouncementDraft({
      title: "",
      slug: "",
      summary: "",
      body: "",
      is_published: false,
    });
    setEventDraft({
      title: "",
      slug: "",
      description: "",
      starts_at: "",
      ends_at: "",
      location: "",
      image_url: "",
      is_published: false,
    });
    setGalleryDraft({
      title: "",
      caption: "",
      image_url: "",
      image_alt: "",
      display_order: "0",
      is_published: false,
    });
  }

  if (!user) {
    return <p className="text-sm text-stone-600">Checking your account…</p>;
  }
  if (user.role !== "ADMIN" && user.role !== "SUPER_ADMIN") {
    return (
      <div className="rounded-2xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">
        Website content is available to school administrators only.
      </div>
    );
  }

  const textInput = (label: string, value: string, onChange: (value: string) => void) => (
    <label className={labelClass}>
      {label}
      <input className={fieldClass} onChange={(event) => onChange(event.target.value)} value={value} />
    </label>
  );

  function handleAnnouncementSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void saveContent("announcements", {
      ...announcementDraft,
      summary: announcementDraft.summary.trim() || null,
    });
  }

  function handleEventSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void saveContent("events", {
      ...eventDraft,
      starts_at: utcDateTime(eventDraft.starts_at),
      ends_at: utcDateTime(eventDraft.ends_at) || null,
      location: eventDraft.location.trim() || null,
      image_url: eventDraft.image_url.trim() || null,
    });
  }

  function handleGallerySubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void saveContent("gallery", {
      ...galleryDraft,
      caption: galleryDraft.caption.trim() || null,
      display_order: Number(galleryDraft.display_order),
    });
  }

  return (
    <section className="space-y-6">
      <div>
        <p className="text-xs font-bold uppercase tracking-[0.2em] text-red-800">Public website</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-red-950">
          Website content
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-stone-600">
          Create and publish school updates, events, and gallery items. Unpublished content remains
          visible only to authorized staff. Contact submissions are private to administrators.
        </p>
      </div>

      {(error || notice) && (
        <p
          aria-live="polite"
          className={`rounded-xl px-4 py-3 text-sm ${
            error ? "bg-red-50 text-red-800" : "bg-green-50 text-green-800"
          }`}
          role={error ? "alert" : "status"}
        >
          {error || notice}
        </p>
      )}

      <div className="flex flex-wrap gap-2 border-b border-stone-200 pb-3" role="tablist">
        {tabs.map((tab) => (
          <button
            aria-selected={activeTab === tab.id}
            className={`rounded-full px-4 py-2 text-sm font-semibold ${
              activeTab === tab.id
                ? "bg-red-900 text-white"
                : "bg-stone-100 text-stone-700 hover:bg-amber-100"
            }`}
            key={tab.id}
            onClick={() => {
              setActiveTab(tab.id);
              cancelEdit();
              setError("");
              setNotice("");
            }}
            role="tab"
            type="button"
          >
            {tab.label}
            {tab.id === "messages" && messages.length > 0 && (
              <span className="ml-2 rounded-full bg-white/20 px-2 py-0.5 text-xs">
                {messages.filter((message) => message.status === "NEW").length}
              </span>
            )}
          </button>
        ))}
      </div>

      {loading ? (
        <p className="py-8 text-sm text-stone-600">Loading website content…</p>
      ) : (
        <>
          {activeTab === "announcements" && (
            <div className="grid gap-8 xl:grid-cols-[0.9fr_1.1fr]">
              <form className="space-y-4 rounded-2xl border border-stone-200 p-5" onSubmit={handleAnnouncementSubmit}>
                <h2 className="font-semibold text-red-950">
                  {editingId ? "Edit announcement" : "Create announcement"}
                </h2>
                {textInput("Title", announcementDraft.title, (value) =>
                  setAnnouncementDraft((draft) => ({ ...draft, title: value })),
                )}
                {textInput("URL slug", announcementDraft.slug, (value) =>
                  setAnnouncementDraft((draft) => ({ ...draft, slug: value })),
                )}
                {textInput("Short summary", announcementDraft.summary, (value) =>
                  setAnnouncementDraft((draft) => ({ ...draft, summary: value })),
                )}
                <label className={labelClass}>
                  Announcement
                  <textarea
                    className={`${fieldClass} min-h-40`}
                    onChange={(event) =>
                      setAnnouncementDraft((draft) => ({ ...draft, body: event.target.value }))
                    }
                    required
                    value={announcementDraft.body}
                  />
                </label>
                <label className="flex items-center gap-2 text-sm text-stone-700">
                  <input
                    checked={announcementDraft.is_published}
                    onChange={(event) =>
                      setAnnouncementDraft((draft) => ({
                        ...draft,
                        is_published: event.target.checked,
                      }))
                    }
                    type="checkbox"
                  />
                  Publish immediately
                </label>
                <div className="flex gap-2">
                  <button
                    className="rounded-full bg-red-900 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
                    disabled={saving}
                    type="submit"
                  >
                    {saving ? "Saving…" : editingId ? "Save changes" : "Create"}
                  </button>
                  {editingId && (
                    <button className="rounded-full border px-4 py-2.5 text-sm" onClick={cancelEdit} type="button">
                      Cancel
                    </button>
                  )}
                </div>
              </form>
              <div className="space-y-3">
                {announcements.map((item) => (
                  <article className="rounded-2xl border border-stone-200 p-5" key={item.id}>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <h3 className="font-semibold text-red-950">{item.title}</h3>
                        <p className="mt-1 text-xs text-stone-500">/{item.slug}</p>
                        <p className="mt-2 text-xs font-semibold text-amber-800">
                          {item.is_published ? "Published" : "Draft"}
                        </p>
                      </div>
                      <div className="flex gap-2">
                        <EditButton onClick={() => editAnnouncement(item)} />
                        <button
                          className="rounded-full border border-stone-300 px-3 py-1.5 text-xs font-semibold text-stone-700"
                          disabled={saving}
                          onClick={() => void setPublished("announcements", item)}
                          type="button"
                        >
                          {item.is_published ? "Unpublish" : "Publish"}
                        </button>
                      </div>
                    </div>
                  </article>
                ))}
                {!announcements.length && <p className="text-sm text-stone-500">No announcements yet.</p>}
              </div>
            </div>
          )}

          {activeTab === "events" && (
            <div className="grid gap-8 xl:grid-cols-[0.9fr_1.1fr]">
              <form className="space-y-4 rounded-2xl border border-stone-200 p-5" onSubmit={handleEventSubmit}>
                <h2 className="font-semibold text-red-950">{editingId ? "Edit event" : "Create event"}</h2>
                {textInput("Title", eventDraft.title, (value) =>
                  setEventDraft((draft) => ({ ...draft, title: value })),
                )}
                {textInput("URL slug", eventDraft.slug, (value) =>
                  setEventDraft((draft) => ({ ...draft, slug: value })),
                )}
                <label className={labelClass}>
                  Description
                  <textarea
                    className={`${fieldClass} min-h-32`}
                    onChange={(event) =>
                      setEventDraft((draft) => ({ ...draft, description: event.target.value }))
                    }
                    required
                    value={eventDraft.description}
                  />
                </label>
                <div className="grid gap-4 sm:grid-cols-2">
                  <label className={labelClass}>
                    Starts
                    <input
                      className={fieldClass}
                      onChange={(event) =>
                        setEventDraft((draft) => ({ ...draft, starts_at: event.target.value }))
                      }
                      required
                      type="datetime-local"
                      value={eventDraft.starts_at}
                    />
                  </label>
                  <label className={labelClass}>
                    Ends <span className="font-normal text-stone-500">(optional)</span>
                    <input
                      className={fieldClass}
                      onChange={(event) =>
                        setEventDraft((draft) => ({ ...draft, ends_at: event.target.value }))
                      }
                      type="datetime-local"
                      value={eventDraft.ends_at}
                    />
                  </label>
                </div>
                {textInput("Location", eventDraft.location, (value) =>
                  setEventDraft((draft) => ({ ...draft, location: value })),
                )}
                {textInput("Image URL (HTTPS or site path)", eventDraft.image_url, (value) =>
                  setEventDraft((draft) => ({ ...draft, image_url: value })),
                )}
                <label className="flex items-center gap-2 text-sm text-stone-700">
                  <input
                    checked={eventDraft.is_published}
                    onChange={(event) =>
                      setEventDraft((draft) => ({ ...draft, is_published: event.target.checked }))
                    }
                    type="checkbox"
                  />
                  Publish immediately
                </label>
                <div className="flex gap-2">
                  <button className="rounded-full bg-red-900 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" disabled={saving} type="submit">
                    {saving ? "Saving…" : editingId ? "Save changes" : "Create"}
                  </button>
                  {editingId && <button className="rounded-full border px-4 py-2.5 text-sm" onClick={cancelEdit} type="button">Cancel</button>}
                </div>
              </form>
              <div className="space-y-3">
                {events.map((item) => (
                  <article className="rounded-2xl border border-stone-200 p-5" key={item.id}>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <h3 className="font-semibold text-red-950">{item.title}</h3>
                        <p className="mt-1 text-xs text-stone-500">{new Date(item.starts_at).toLocaleString()}</p>
                        <p className="mt-2 text-xs font-semibold text-amber-800">{item.is_published ? "Published" : "Draft"}</p>
                      </div>
                      <div className="flex gap-2">
                        <EditButton onClick={() => editEvent(item)} />
                        <button className="rounded-full border border-stone-300 px-3 py-1.5 text-xs font-semibold text-stone-700" disabled={saving} onClick={() => void setPublished("events", item)} type="button">
                          {item.is_published ? "Unpublish" : "Publish"}
                        </button>
                      </div>
                    </div>
                  </article>
                ))}
                {!events.length && <p className="text-sm text-stone-500">No events yet.</p>}
              </div>
            </div>
          )}

          {activeTab === "gallery" && (
            <div className="grid gap-8 xl:grid-cols-[0.9fr_1.1fr]">
              <form className="space-y-4 rounded-2xl border border-stone-200 p-5" onSubmit={handleGallerySubmit}>
                <h2 className="font-semibold text-red-950">{editingId ? "Edit gallery item" : "Add gallery item"}</h2>
                {textInput("Title", galleryDraft.title, (value) =>
                  setGalleryDraft((draft) => ({ ...draft, title: value })),
                )}
                {textInput("Image URL (HTTPS or site path)", galleryDraft.image_url, (value) =>
                  setGalleryDraft((draft) => ({ ...draft, image_url: value })),
                )}
                {textInput("Alternative text", galleryDraft.image_alt, (value) =>
                  setGalleryDraft((draft) => ({ ...draft, image_alt: value })),
                )}
                {textInput("Caption (optional)", galleryDraft.caption, (value) =>
                  setGalleryDraft((draft) => ({ ...draft, caption: value })),
                )}
                <label className={labelClass}>
                  Display order
                  <input
                    className={fieldClass}
                    min="0"
                    onChange={(event) =>
                      setGalleryDraft((draft) => ({ ...draft, display_order: event.target.value }))
                    }
                    type="number"
                    value={galleryDraft.display_order}
                  />
                </label>
                <label className="flex items-center gap-2 text-sm text-stone-700">
                  <input
                    checked={galleryDraft.is_published}
                    onChange={(event) =>
                      setGalleryDraft((draft) => ({ ...draft, is_published: event.target.checked }))
                    }
                    type="checkbox"
                  />
                  Publish immediately
                </label>
                <div className="flex gap-2">
                  <button className="rounded-full bg-red-900 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" disabled={saving} type="submit">
                    {saving ? "Saving…" : editingId ? "Save changes" : "Create"}
                  </button>
                  {editingId && <button className="rounded-full border px-4 py-2.5 text-sm" onClick={cancelEdit} type="button">Cancel</button>}
                </div>
                <p className="text-xs leading-5 text-stone-500">
                  Store images with a persistent HTTPS URL or an existing site path. Image files are
                  not uploaded to the application server.
                </p>
              </form>
              <div className="grid content-start gap-3 sm:grid-cols-2">
                {gallery.map((item) => (
                  <article className="rounded-2xl border border-stone-200 p-4" key={item.id}>
                    <p className="font-semibold text-red-950">{item.title}</p>
                    <p className="mt-1 break-all text-xs text-stone-500">{item.image_url}</p>
                    <p className="mt-2 text-xs font-semibold text-amber-800">{item.is_published ? "Published" : "Draft"}</p>
                    <div className="mt-3 flex gap-2">
                      <EditButton onClick={() => editGalleryItem(item)} />
                      <button className="rounded-full border border-stone-300 px-3 py-1.5 text-xs font-semibold text-stone-700" disabled={saving} onClick={() => void setPublished("gallery", item)} type="button">
                        {item.is_published ? "Unpublish" : "Publish"}
                      </button>
                    </div>
                  </article>
                ))}
                {!gallery.length && <p className="text-sm text-stone-500">No gallery items yet.</p>}
              </div>
            </div>
          )}

          {activeTab === "messages" && (
            <div className="space-y-4">
              {messages.map((message) => (
                <article className="rounded-2xl border border-stone-200 bg-white p-5" key={message.id}>
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <p className="text-xs font-bold uppercase tracking-wide text-amber-800">{message.status}</p>
                      <h2 className="mt-1 font-semibold text-red-950">{message.subject}</h2>
                      <p className="mt-2 text-sm text-stone-700">{message.name}</p>
                      <a className="text-sm text-red-900 underline" href={`mailto:${message.email}`}>{message.email}</a>
                      {message.phone && <p className="mt-1 text-sm text-stone-600">{message.phone}</p>}
                      <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-stone-600">{message.message}</p>
                      <p className="mt-3 text-xs text-stone-500">{new Date(message.created_at).toLocaleString()}</p>
                    </div>
                    <label className={labelClass}>
                      Message status
                      <select
                        className={fieldClass}
                        disabled={saving}
                        onChange={(event) =>
                          void updateMessageStatus(message, event.target.value as ContactMessage["status"])
                        }
                        value={message.status}
                      >
                        <option value="NEW">New</option>
                        <option value="READ">Read</option>
                        <option value="CLOSED">Closed</option>
                      </select>
                    </label>
                  </div>
                </article>
              ))}
              {!messages.length && <p className="text-sm text-stone-500">There are no contact messages.</p>}
            </div>
          )}
        </>
      )}
    </section>
  );
}
