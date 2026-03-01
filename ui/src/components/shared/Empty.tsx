export function Empty({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="p-6 text-sm opacity-70">
      <div className="text-base font-medium">{title}</div>
      {hint && <div className="mt-1">{hint}</div>}
    </div>
  );
}
