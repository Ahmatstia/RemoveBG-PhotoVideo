"use client";
import { useEffect, useState } from "react";
import { CatalogLanding } from "./landing-pages";
import { CATEGORIES, mediaHref } from "./hierarchy";
import { type ToolCategory } from "./catalog";
import { API, apiFetch } from "@/local-api";
export default function LegacyHome() {
  const [error, setError] = useState("");
  useEffect(() => {
    const params = new URLSearchParams(window.location.search), kind = params.get("tool"), category = params.get("category");
    if (kind && ["video", "photo", "transcription", "download"].includes(kind)) {
      params.delete("tool"); window.location.replace(mediaHref(kind) + (params.size ? "?" + params.toString() : "")); return;
    }
    if (category && Object.hasOwn(CATEGORIES, category)) { window.location.replace(CATEGORIES[category as ToolCategory].href); return; }
    const id = params.get("job"); if (!id) return;
    const controller = new AbortController();
    void apiFetch(API + "/api/jobs/" + encodeURIComponent(id), { signal: controller.signal, cache: "no-store" }).then(async response => {
      if (!response.ok) throw new Error("Pekerjaan sudah tidak tersedia. Pilih alat untuk memulai lagi.");
      const job = await response.json(); if (controller.signal.aborted) return;
      const path = mediaHref(job.kind);
      if (path === "/") throw new Error("Pekerjaan ini berasal dari studio lain. Buka melalui Pekerjaan terbaru.");
      window.location.replace(path + "?job=" + encodeURIComponent(id));
    }).catch(reason => { if (!controller.signal.aborted) setError(reason.message); });
    return () => controller.abort();
  }, []);
  return <>{error && <p className="error-box" role="alert">{error}</p>}<CatalogLanding/></>;
}
