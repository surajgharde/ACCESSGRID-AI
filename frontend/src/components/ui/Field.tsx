import { Children, cloneElement, isValidElement, useId } from "react";
import type {
  InputHTMLAttributes,
  LabelHTMLAttributes,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";
import { cn } from "@/lib/utils";

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cn("field", className)} {...props} />;
}

export function Textarea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea className={cn("field min-h-[110px] resize-y", className)} {...props} />;
}

export function Select({ className, children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select className={cn("field cursor-pointer", className)} {...props}>
      {children}
    </select>
  );
}

export function Label({ className, ...props }: LabelHTMLAttributes<HTMLLabelElement>) {
  return <label className={cn("label mb-1.5 block", className)} {...props} />;
}

export function Field({
  label,
  hint,
  children,
  className,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
  className?: string;
}) {
  const generatedId = useId();
  const controls = Children.toArray(children).filter(child =>
    isValidElement<{ id?: string; "aria-describedby"?: string }>(child) &&
    [Input, Textarea, Select].some(component => child.type === component),
  );
  const control = controls.length === 1 && isValidElement<{ id?: string; "aria-describedby"?: string }>(controls[0])
    ? controls[0] : null;
  const id = control?.props.id ?? generatedId;
  const hintId = `${generatedId}-hint`;
  return (
    <div className={className} role={control ? undefined : "group"} aria-labelledby={control ? undefined : `${generatedId}-label`}>
      {control ? <Label htmlFor={id}>{label}</Label> : <span id={`${generatedId}-label`} className="label mb-1.5 block">{label}</span>}
      {Children.toArray(children).map(child =>
        control && isValidElement(child) && child.key === control.key
          ? cloneElement(control, { id, "aria-describedby": [control.props["aria-describedby"], hint ? hintId : undefined].filter(Boolean).join(" ") || undefined })
          : child,
      )}
      {hint ? <p id={hintId} className="mt-1.5 text-xs text-muted-foreground">{hint}</p> : null}
    </div>
  );
}
