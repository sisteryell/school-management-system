export function EmptyContent({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="rounded-3xl border border-dashed border-amber-300 bg-amber-50/60 px-6 py-12 text-center">
      <p className="font-semibold text-red-950">{title}</p>
      <p className="mx-auto mt-2 max-w-xl text-sm leading-6 text-stone-600">{description}</p>
    </div>
  );
}
