import { useId, useLayoutEffect, useRef, type ReactNode } from "react";
export function Modal({
  title,
  children,
  onCancel,
}: {
  title: string;
  children: ReactNode;
  onCancel: () => void;
}) {
  const id = useId();
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    dialog.querySelector<HTMLElement>('[data-action="cancel"]')?.focus();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      className="va-confirm"
      onCancel={onCancel}
    >
      <h1 id={id}>{title}</h1>
      {children}
    </dialog>
  );
}
