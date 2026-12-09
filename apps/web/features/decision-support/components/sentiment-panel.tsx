"use client";

import { useEffect, useRef, useState } from "react";
import { analyzeProductSentiment, getSentimentReport, sentimentExportUrl } from "../api/client";
import type { SentimentReport } from "../types";

const LABELS = [["positive", "Positif"], ["negative", "Negatif"], ["neutral", "Netral"]] as const;

export function SentimentPanel({ productId }: { productId: number }) {
  const [report, setReport] = useState<SentimentReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  const request = useRef(0);
  const stop = useRef(false);

  useEffect(() => {
    const current = ++request.current;
    setReport(null); setBusy(false); setStopping(false);
    setLoading(true); setError("");
    getSentimentReport(productId).then((result) => {
      if (current === request.current) setReport(result);
    }).catch((reason) => {
      if (current === request.current) setError(reason instanceof Error ? reason.message : "Laporan belum bisa dimuat.");
    }).finally(() => {
      if (current === request.current) setLoading(false);
    });
    return () => { stop.current = true; request.current++; };
  }, [productId, reload]);

  async function analyze() {
    const current = request.current;
    stop.current = false;
    setBusy(true); setStopping(false); setError("");
    let previous = report?.analyzed ?? -1;
    try {
      while (!stop.current) {
        const result = await analyzeProductSentiment(productId);
        if (current !== request.current) return;
        setReport(result);
        if (!result.pending) break;
        if (result.analyzed <= previous) throw new Error("Analisis belum bertambah. Coba lanjutkan kembali.");
        previous = result.analyzed;
      }
    } catch (reason) {
      if (current === request.current) setError(reason instanceof Error ? reason.message : "Analisis terhenti.");
    } finally {
      if (current === request.current) { setBusy(false); setStopping(false); }
    }
  }

  return <section className="pd-sentiment" aria-labelledby="sentiment-title">
    <div className="pd-section-title"><h3 id="sentiment-title">Analisis sentimen otomatis</h3>
      {report && report.analyzed > 0 && <a className="pd-text-button" href={sentimentExportUrl(productId)}>Unduh hasil CSV</a>}
    </div>
    <p className="pd-muted">Komentar seluruh varian dengan kategori, merek, dan model yang sama dianalisis memakai model bahasa Indonesia yang sudah dilatih. Penilaian bintang tanpa teks masuk statistik rating.</p>
    {loading ? <p role="status">Memuat hasil analisis…</p> : report && <>
      <div className="pd-sentiment-coverage">
        <span><b>{report.total.toLocaleString("id-ID")}</b> penilaian</span>
        <span><b>{report.analyzed.toLocaleString("id-ID")} / {report.with_text.toLocaleString("id-ID")}</b> komentar dianalisis</span>
        <span><b>{report.rating_only.toLocaleString("id-ID")}</b> tanpa teks</span>
      </div>
      {report.pending > 0 && <button className="pd-primary" type="button" disabled={busy} onClick={analyze}>
        {busy ? "Menganalisis…" : report.analyzed ? "Lanjutkan analisis" : "Analisis otomatis sekarang"}
      </button>}
      {busy && <div role="status" className="pd-notice">
        {stopping ? "Menyelesaikan batch aktif. Hasil tetap tersimpan." : "Model diproses secara lokal. Unduhan pertama dan komentar yang banyak membutuhkan waktu."}
        <button type="button" className="pd-text-button" disabled={stopping} onClick={() => { stop.current = true; setStopping(true); }}>Hentikan</button>
      </div>}
      <p className="pd-sentiment-headline">{report.headline}</p>
      {report.analyzed > 0 && <>
        <div className="pd-sentiment-counts">{LABELS.map(([key, name]) => <div className={"pd-sentiment-count " + key} key={key}>
          <b>{report.counts[key].toLocaleString("id-ID")}</b><span>{name}</span>
          <small>{(report.counts[key] / report.analyzed * 100).toFixed(1)}% dari komentar yang dianalisis</small>
        </div>)}</div>
        {report.pending > 0 && <p className="pd-muted">Ringkasan sementara. Masih ada {report.pending} komentar yang belum dianalisis.</p>}
        {LABELS.map(([key, name]) => <div className="pd-sentiment-examples" key={key}>
          <h4>Contoh ulasan {name.toLowerCase()}</h4>
          {report.examples[key].length ? report.examples[key].map((review) => <blockquote key={review.id}>
            <p>{review.text}</p>
            <small>Ulasan #{review.id} · {review.variant || "Model standar"} · rating {review.rating ?? "—"} · skor model {(review.confidence * 100).toFixed(1)}%</small>
            {/^https?:\/\//i.test(review.source_url) && <a href={review.source_url} target="_blank" rel="noopener noreferrer">Buka sumber</a>}
          </blockquote>) : <p className="pd-muted">Belum ada komentar dalam kelompok ini.</p>}
        </div>)}
      </>}
      <details className="pd-model-note"><summary>Tentang model dan interpretasi hasil</summary>
        <p>Model pralatih menghasilkan prediksi sentimen keseluruhan komentar. Skor per ulasan menunjukkan keyakinan model. Akurasi pada dataset ini memerlukan pengujian dengan label acuan. Ringkasan membantu membaca pendapat pembeli, dan keputusan beli juga mempertimbangkan kebutuhan, harga, serta spesifikasi.</p>
        <a href={"https://huggingface.co/" + report.model_id} target="_blank" rel="noopener noreferrer">Model dan sumber pelatihan</a>
      </details>
    </>}
    {error && <div role="alert" className="pd-error">{error}<button className="pd-text-button" type="button" disabled={busy} onClick={() => setReload((value) => value + 1)}>Muat ulang</button></div>}
  </section>;
}
