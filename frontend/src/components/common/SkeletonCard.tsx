import React from "react";

export const SkeletonCard: React.FC<{ lines?: number }> = ({ lines = 3 }) => (
  <div className="card-surface p-5 animate-pulse space-y-3">
    <div className="h-4 bg-slate-200 rounded w-1/3" />
    {Array.from({ length: lines }).map((_, idx) => (
      <div key={idx} className="h-3 bg-slate-100 rounded w-full" />
    ))}
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="card-surface p-10 text-center flex flex-col items-center justify-center">
    <p className="text-base font-semibold text-slate-800">{title}</p>
    <p className="text-sm text-slate-500 mt-1 max-w-md">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);
