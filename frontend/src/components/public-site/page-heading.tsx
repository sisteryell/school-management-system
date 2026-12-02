export function PageHeading({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <section className="border-b border-amber-200 bg-[#fff9ed]">
      <div className="mx-auto max-w-7xl px-6 py-14 sm:py-20">
        <p className="text-xs font-bold uppercase tracking-[0.24em] text-red-800">
          {eyebrow}
        </p>
        <h1 className="mt-3 max-w-4xl text-4xl font-semibold tracking-tight text-red-950 sm:text-5xl">
          {title}
        </h1>
        <p className="mt-5 max-w-2xl text-lg leading-8 text-stone-700">{description}</p>
      </div>
    </section>
  );
}
