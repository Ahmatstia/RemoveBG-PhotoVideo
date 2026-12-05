"use client";

import { useEffect, useRef, useState } from "react";
import { annotationExportUrl, getAnnotationQueue, saveAnnotation, saveCategoryAspects } from "../api/client";
import type { Annotation, AnnotationQueue } from "../types";

const SENTIMENTS = [
  ["not_mentioned", "Tidak dibahas"], ["positive", "Positif"], ["negative", "Negatif"],
  ["neutral", "Netral / fakta"], ["mixed", "Campuran positif dan negatif"],
];

export function AnnotationWorkspace({ category }: { category: string }) {
  const [queue, setQueue] = useState<AnnotationQueue | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [annotations, setAnnotations] = useState<Annotation[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const [includeReviewed, setIncludeReviewed] = useState(false);
  const [offset, setOffset] = useState(0);
  const [reload, setReload] = useState(0);
  const [aspectsText, setAspectsText] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const currentRequest = useRef(0);
  const active = queue?.reviews.find((review) => review.id === selectedId);

  useEffect(() => {
    setOffset(0); setSelectedId(null); setQueue(null); setMessage("");
  }, [category]);

  useEffect(() => {
    const request = ++currentRequest.current;
    setLoading(true); setError("");
    getAnnotationQueue(category, offset, includeReviewed).then((result) => {
      if (request !== currentRequest.current) return;
      setQueue(result);
      setSelectedId(result.reviews[0]?.id ?? null);
      setAspectsText(Object.entries(result.aspects).map(([key, name]) => key + "|" + name).join("\n"));
    }).catch((reason) => {
      if (request === currentRequest.current) setError(reason instanceof Error ? reason.message : "Gagal memuat ulasan.");
    }).finally(() => {
      if (request === currentRequest.current) setLoading(false);
    });
    return () => { currentRequest.current++; };
  }, [category, offset, includeReviewed, reload]);

  useEffect(() => {
    setConfirmed(false);
    setAnnotations(Object.keys(queue?.aspects || {}).map((key) =>
      active?.annotations.find((item) => item.aspect_key === key)
      || { aspect_key: key, sentiment: "not_mentioned", evidence: "" }));
  }, [active, queue]);

  async function save() {
    if (!active || !confirmed) return;
    setSaving(true); setError("");
    try {
      await saveAnnotation(active.id, annotations);
      setMessage("Label yang kamu periksa sudah tersimpan.");
      setOffset(0); setReload((value) => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Label belum tersimpan.");
    } finally { setSaving(false); }
  }

  async function updateAspects() {
    const pairs = aspectsText.split("\n").filter((line) => line.trim()).map((line) => {
      const separator = line.indexOf("|");
      return separator < 1 ? ["", ""] : [line.slice(0, separator).trim(), line.slice(separator + 1).trim()];
    });
    if (pairs.some(([key, name]) => !key || !name) || new Set(pairs.map(([key]) => key)).size !== pairs.length) {
      setError("Isi setiap baris sebagai kunci|Nama aspek dengan kunci berbeda.");
      return;
    }
    setSaving(true); setError("");
    try {
      await saveCategoryAspects(category, Object.fromEntries(pairs));
      setMessage("Aspek kategori diperbarui. Periksa ulang label yang terpengaruh.");
      setOffset(0); setReload((value) => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Aspek belum tersimpan.");
    } finally { setSaving(false); }
  }

  return <section className="pd-panel pd-annotation" aria-labelledby="annotation-title">
    <div className="pd-section-title"><h2 id="annotation-title">Tinjau data untuk AI</h2>
      <a className="pd-text-button" href={annotationExportUrl}>Unduh label terverifikasi</a></div>
    <p className="pd-muted">Baca komentar, pilih sentimen untuk setiap aspek, lalu konfirmasikan penilaianmu. Pilihan awal “Tidak dibahas” perlu diperiksa. Data tersimpan setelah kamu menekan Simpan.</p>
    {queue && <p className="pd-muted">{queue.reviewed} dari {queue.total} komentar sudah diperiksa untuk kategori ini. Penilaian tanpa teks tetap tersedia dalam statistik rating.</p>}
    <details className="pd-aspect-settings"><summary>Sesuaikan aspek kategori</summary>
      <label className="pd-field">Satu aspek per baris dengan format kunci|Nama aspek
        <textarea aria-label="Satu aspek per baris dengan format kunci|Nama aspek" rows={8} value={aspectsText} disabled={saving || loading} onChange={(event) => setAspectsText(event.target.value)} />
      </label>
      <p className="pd-muted">Kunci memakai huruf kecil, angka, dan _. Perubahan aspek meminta peninjauan ulang label terkait dan perhitungan ulang analisis AI.</p>
      <button className="pd-text-button" type="button" disabled={saving || loading} onClick={updateAspects}>Simpan aspek kategori</button>
    </details>
    <label className="pd-review-toggle"><input type="checkbox" disabled={saving} checked={includeReviewed} onChange={(event) => { setOffset(0); setIncludeReviewed(event.target.checked); }} /> Tampilkan juga komentar yang sudah diperiksa</label>
    {message && <p role="status" className="pd-notice">{message}</p>}
    {error && <p role="alert" className="pd-error">{error}</p>}
    {loading ? <p role="status">Memuat komentar…</p> : <div className="pd-annotation-grid">
      <div><div className="pd-review-list">{queue?.reviews.map((review) => <button type="button" key={review.id}
        disabled={saving} aria-pressed={selectedId === review.id} onClick={() => setSelectedId(review.id)}>
        <b>{review.brand} {review.model}</b><small>{review.variant} · rating {review.rating ?? "—"}</small>
        <span>{review.text.slice(0, 100)}</span>
      </button>)}</div>
      <nav aria-label="Halaman peninjauan label"><button type="button" disabled={saving || !offset} onClick={() => setOffset(Math.max(0, offset - 10))}>Sebelumnya</button>
        <button type="button" disabled={saving || (queue?.reviews.length ?? 0) < 10} onClick={() => setOffset(offset + 10)}>Berikutnya</button></nav></div>
      {active ? <fieldset disabled={saving} className="pd-annotation-form">
        <legend>Komentar #{active.id}</legend>
        <blockquote className="pd-original-review">{active.text}</blockquote>
        <p className="pd-muted">Sentimen menilai isi komentar. Gunakan Netral untuk fakta atau pernyataan tanpa penilaian. Campuran berarti aspek yang sama dipuji sekaligus dikeluhkan.</p>
        {annotations.map((annotation, index) => <div className="pd-annotation-aspect" key={annotation.aspect_key}>
          <label className="pd-field">{queue?.aspects[annotation.aspect_key]}
            <select aria-label={queue?.aspects[annotation.aspect_key]} value={annotation.sentiment} onChange={(event) => {
              const sentiment = event.target.value;
              setConfirmed(false);
              setAnnotations((current) => current.map((item, pos) => pos === index ? {
                ...item, sentiment, evidence: sentiment === "not_mentioned" ? "" : item.evidence || active.text,
              } : item));
            }}>{SENTIMENTS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select>
          </label>
          {annotation.sentiment !== "not_mentioned" && <label className="pd-field">Kutipan bukti untuk {queue?.aspects[annotation.aspect_key]}
            <textarea aria-label={"Kutipan bukti untuk " + queue?.aspects[annotation.aspect_key]} rows={2} value={annotation.evidence} onChange={(event) => {
              setConfirmed(false);
              setAnnotations((current) => current.map((item, pos) => pos === index ? { ...item, evidence: event.target.value } : item));
            }} />
          </label>}
        </div>)}
        <label className="pd-review-toggle"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /> Saya sudah memeriksa seluruh aspek dan kutipan buktinya.</label>
        <button type="button" className="pd-primary" disabled={!confirmed || saving} onClick={save}>{saving ? "Menyimpan…" : "Simpan label dan lanjut"}</button>
      </fieldset> : <p>Antrean ini sudah selesai. Kamu dapat meninjau komentar yang sudah diperiksa atau menambahkan data produk lain.</p>}
    </div>}
  </section>;
}
