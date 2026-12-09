"use client";

import { ArrowUpRight, AudioLines, ChevronDown, FileText, Search, Shapes, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { type CatalogTool, findTools, TOOL_CATALOG, TOOL_CATEGORIES, type ToolCategory } from "./catalog";
import "./tool-catalog.css";

type Props = { blocked: boolean; onSelectMedia: (tool: NonNullable<CatalogTool["mediaTool"]>) => void };
const EXAMPLES = ["foto 500 KB", "gabung PDF", "rekam presentasi", "ambil teks"];
export function ToolCatalog({ blocked, onSelectMedia }: Props) {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<ToolCategory | "Semua">("Semua");
  const [expanded, setExpanded] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const results = findTools(query, category);
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setExpanded(!params.has("tool") && !params.has("job"));
  }, []);
  function reset() { setQuery(""); setCategory("Semua"); input.current?.focus(); }
  return <details id="tool-catalog" className="tc-catalog" open={expanded} onToggle={event => setExpanded(event.currentTarget.open)}>
    <summary><span><Search size={20}/><strong>Temukan alat untuk pekerjaanmu</strong></span><span>{TOOL_CATALOG.length} alat <ChevronDown size={17}/></span></summary>
    <section className="tc-content" aria-label="Pencarian alat">
      <div className="tc-heading"><div><h2>Apa yang ingin kamu kerjakan?</h2><p>Cari dari kebutuhanmu, lalu buka alat yang sesuai.</p></div><a href="#media-workspace">Ke alat media aktif</a></div>
      <label className="tc-label" htmlFor="tool-search">Cari alat atau kebutuhan</label>
      <div className="tc-search"><Search size={22} aria-hidden="true"/><input ref={input} id="tool-search" type="search" value={query} maxLength={160} autoComplete="off" placeholder="Contoh: foto 500 KB, gabung PDF, rekam presentasi" aria-controls="tool-results" onChange={event => setQuery(event.target.value)}/>{query && <button type="button" aria-label="Hapus pencarian" onClick={() => { setQuery(""); input.current?.focus(); }}><X size={18}/></button>}</div>
      <div className="tc-examples"><span>Coba cari:</span>{EXAMPLES.map(example => <button key={example} type="button" onClick={() => { setQuery(example); setCategory("Semua"); input.current?.focus(); }}>{example}</button>)}</div>
      <div className="tc-filter" role="group" aria-label="Filter kategori alat">{(["Semua", ...TOOL_CATEGORIES] as const).map(item => <button key={item} type="button" aria-pressed={category === item} onClick={() => setCategory(item)}>{item}<span>{item === "Semua" ? TOOL_CATALOG.length : TOOL_CATALOG.filter(tool => tool.category === item).length}</span></button>)}</div>
      <div className="tc-result-heading"><p role="status" aria-live="polite" aria-atomic="true">{results.length} alat{query.trim() ? ` untuk “${query.trim()}”` : " tersedia"}{category !== "Semua" ? ` dalam ${category}` : ""}</p>{(query || category !== "Semua") && <button type="button" onClick={reset}>Tampilkan semua</button>}</div>
      {blocked && <p className="tc-busy" role="status">Tunggu unggahan atau pekerjaan media aktif selesai sebelum membuka alat lain.</p>}
      <div id="tool-results" className="tc-results">{results.map(tool => {
        const Icon = tool.category === "Dokumen" ? FileText : tool.category === "Media" ? AudioLines : Shapes;
        return <article key={tool.id} className="tc-tool" data-tool={tool.id}>
          <a className="tc-open" href={blocked ? undefined : tool.href} aria-disabled={blocked || undefined} tabIndex={blocked ? -1 : undefined} onClick={event => {
            if (blocked) { event.preventDefault(); return; }
            if (tool.mediaTool && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
              event.preventDefault(); setExpanded(false); onSelectMedia(tool.mediaTool);
            }
          }}><span className="tc-tool-top"><Icon size={20} aria-hidden="true"/><span>{tool.category}</span><ArrowUpRight size={17} aria-hidden="true"/></span><h3>{tool.title}</h3><p>{tool.description}</p><span className="tc-open-label">Buka alat</span></a>
          <details className="tc-guide"><summary>Cara pakai singkat</summary><ol>{tool.steps.map(step => <li key={step}>{step}</li>)}</ol></details>
        </article>;
      })}</div>
      {!results.length && <div className="tc-empty"><Search size={28}/><h3>Belum ada alat yang cocok</h3><p>Coba kata yang lebih singkat, seperti “PDF”, “foto”, atau “ulasan”. Kamu juga bisa mengganti kategori.</p><button type="button" onClick={reset}>Hapus filter dan lihat semua alat</button></div>}
      <p className="tc-note">Pencarian berjalan di browser. Mengetik atau membaca panduan tidak mengunggah file dan tidak menjalankan pekerjaan.</p>
    </section>
  </details>;
}
