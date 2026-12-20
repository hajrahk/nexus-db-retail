"use client";

import * as React from "react";
import { AlertTriangle, Info, Loader2 } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

export function LoadingState({ label = "Loading data..." }: { label?: string }) {
  return (
    <Card>
      <CardContent className="flex items-center gap-3 py-8 text-xs text-slate-400">
        <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
        <span>{label}</span>
      </CardContent>
    </Card>
  );
}

export function ErrorState({ title = "Request failed", message }: { title?: string; message: string }) {
  return (
    <Card className="border-rose-500/30 bg-rose-950/20">
      <CardContent className="flex items-start gap-3 py-5 text-xs">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
        <div>
          <p className="font-medium text-rose-200">{title}</p>
          <p className="mt-1 text-rose-300/80">{message}</p>
        </div>
      </CardContent>
    </Card>
  );
}

export function EmptyState({ title, description }: { title: string; description: string }) {
  return (
    <Card>
      <CardContent className="flex items-start gap-3 py-6 text-xs">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
        <div>
          <p className="font-medium text-slate-200">{title}</p>
          <p className="mt-1 text-slate-400">{description}</p>
        </div>
      </CardContent>
    </Card>
  );
}

export function MetricCard({
  label,
  value,
  hint,
  icon,
}: {
  label: string;
  value: string;
  hint?: string;
  icon?: React.ReactNode;
}) {
  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between text-xs text-slate-400">
          <span>{label}</span>
          {icon}
        </div>
        <div className="mt-2 text-2xl font-semibold tracking-tight text-slate-100">{value}</div>
        {hint ? <div className="mt-1 text-[11px] text-slate-400">{hint}</div> : null}
      </CardContent>
    </Card>
  );
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <Card className="w-full max-w-md border-slate-700">
        <CardContent className="p-5">
          <h4 className="text-sm font-semibold text-slate-100">{title}</h4>
          <p className="mt-2 text-xs text-slate-400">{description}</p>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="secondary" size="sm" onClick={onCancel}>
              Cancel
            </Button>
            <Button variant="danger" size="sm" onClick={onConfirm}>
              {confirmLabel}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
