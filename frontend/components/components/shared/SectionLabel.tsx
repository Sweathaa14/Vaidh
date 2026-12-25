
import type { ReactNode } from "react";

interface SectionLabelProps {
  children: ReactNode;
}

export default function SectionLabel({ children }: SectionLabelProps) {
  return (
    <>
      <p className="mb-3 px-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-[#9ba196]">
        {children}
      </p>
    </>
  );
}
