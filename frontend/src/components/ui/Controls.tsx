import type { ComponentProps, ReactNode } from "react";
export function Button({
  type = "button",
  className = "va-button",
  ...props
}: ComponentProps<"button">) {
  return <button type={type} className={className} {...props} />;
}
export function Field({
  label,
  ...props
}: ComponentProps<"input"> & { label: string }) {
  return (
    <label className="analysis-field">
      {label}
      <input {...props} />
    </label>
  );
}
export function DataTable({
  headers,
  children,
}: {
  headers: ReactNode[];
  children: ReactNode;
}) {
  return (
    <table>
      <thead>
        <tr>
          {headers.map((label, i) => (
            <th scope="col" key={i}>
              {label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>{children}</tbody>
    </table>
  );
}
export function Metrics({
  items,
}: {
  items: { label: string; value: number | undefined; note?: string }[];
}) {
  return (
    <dl className="analysis-metrics">
      {items.map(({ label, value, note }) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>
            {value?.toLocaleString("vi-VN") ?? "—"}
            {note && <small>{note}</small>}
          </dd>
        </div>
      ))}
    </dl>
  );
}
