"use client";

import { useEffect, useState } from "react";

export function useApi<T>(path: string | null, showServerError = false) {
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState<{ path: string; revision: number; data?: T; error?: string }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    fetch(`/api/v1${path}`, { signal: controller.signal, cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) {
          if (showServerError) {
            const body = await response.json().catch(() => null);
            if (typeof body?.detail === "string") {
              setResult({ path, revision, error: body.detail });
              return;
            }
          }
          throw new Error(response.status === 404 ? "Aucune donnée disponible pour cette sélection." : "Les données sont momentanément indisponibles.");
        }
        const data: T = await response.json();
        setResult({ path, revision, data });
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setResult({
          path, revision, error: error instanceof Error && error.message.startsWith("Aucune")
            ? error.message : "Impossible de charger les données. Vérifiez que l’API est démarrée.",
        });
      });
    return () => controller.abort();
  }, [path, revision, showServerError]);
  const current = result?.path === path && result.revision === revision ? result : undefined;
  return { data: current?.data, error: current?.error, loading: Boolean(path && !current), retry: () => setRevision((n) => n + 1) };
}

export function query(filters: Record<string, string | number | undefined>) {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => {
    if (value !== undefined && value !== "") params.set(key, String(value));
  });
  return `?${params}`;
}

export function dateParams(start: string, end: string) {
  return { start: start && `${start}T00:00:00`, end: end && `${end}T23:59:59` };
}
