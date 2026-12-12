import React from "react";

const BADGE_STYLES: Record<string, string> = {
  MATCHED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  EXACT: "bg-emerald-50 text-emerald-700 border-emerald-200",
  PARSED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  COMPLETED: "bg-blue-50 text-blue-700 border-blue-200",
  SIGNED_OFF: "bg-emerald-100 text-emerald-800 border-emerald-300",
  ACCEPTED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  RESOLVED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  APPROVED: "bg-emerald-50 text-emerald-700 border-emerald-200",

  TOLERANCE_MATCH: "bg-teal-50 text-teal-700 border-teal-200",
  MANUAL_MATCHED: "bg-indigo-50 text-indigo-700 border-indigo-200",
  IN_REVIEW: "bg-sky-50 text-sky-700 border-sky-200",
  INFO_ONLY: "bg-slate-100 text-slate-700 border-slate-300",
  NOT_APPLICABLE: "bg-slate-100 text-slate-600 border-slate-200",

  PROBABLE: "bg-amber-50 text-amber-800 border-amber-200",
  PENDING_REVIEW: "bg-amber-50 text-amber-800 border-amber-200",
  MANUAL_REVIEW: "bg-amber-50 text-amber-800 border-amber-200",
  MEDIUM: "bg-amber-50 text-amber-800 border-amber-200",
  DUPLICATE: "bg-orange-50 text-orange-800 border-orange-200",
  OPEN: "bg-amber-50 text-amber-800 border-amber-200",
  REOPENED: "bg-orange-50 text-orange-800 border-orange-200",

  MISMATCHED: "bg-rose-50 text-rose-700 border-rose-200",
  VALUE_MISMATCH: "bg-rose-50 text-rose-700 border-rose-200",
  TAX_MISMATCH: "bg-rose-50 text-rose-700 border-rose-200",
  MISSING: "bg-red-50 text-red-700 border-red-200",
  MISSING_IN_BOOKS: "bg-red-50 text-red-700 border-red-200",
  MISSING_IN_2B: "bg-red-50 text-red-700 border-red-200",
  FAILED: "bg-red-50 text-red-700 border-red-200",
  HIGH: "bg-red-100 text-red-800 border-red-300",
  REJECTED: "bg-rose-50 text-rose-700 border-rose-200",
  LOW: "bg-slate-100 text-slate-700 border-slate-200",
};

export const StatusBadge: React.FC<{ value: string }> = ({ value }) => {
  const cls = BADGE_STYLES[value] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border whitespace-nowrap ${cls}`}>
      {value.replace(/_/g, " ")}
    </span>
  );
};

export function formatInr(value: string | number | undefined | null): string {
  const num = Number(value ?? 0);
  if (Number.isNaN(num)) return "0.00";
  return num.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
