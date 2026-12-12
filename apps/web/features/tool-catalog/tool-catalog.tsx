"use client";

import { ArrowUpRight, ChevronDown, Search, X } from "lucide-react";
import { useRef, useState } from "react";
import { findTools, TOOL_CATEGORIES, type ToolCategory } from "./catalog";
import { CATEGORIES, studioOverview } from "./hierarchy";
import { toolIcon } from "./catalog-icons";
import "./tool-catalog.css";

type Props = {
  blocked: boolean;
  category: ToolCategory | "Semua";
  fixedCategory?: boolean;
  hideIntro?: boolean;
  onCategoryChange: (category: ToolCategory | "Semua") => void;
};

const EXAMPLES = ["foto 500 KB", "gabung PDF", "rekam presentasi", "ambil teks"];

export function ToolCatalog({ blocked, category, onCategoryChange, fixedCategory = false, hideIntro = false }: Props) {
  const [query, setQuery] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const results = findTools(query, category);

  function reset() {
    setQuery("");
    onCategoryChange(fixedCategory ? category : "Semua");
    input.current?.focus();
  }

  return (
    <section id="tool-catalog" className="tc-catalog" aria-label="Katalog alat MyTools">
      <div className="tc-hero">
        {!hideIntro && <div className="tc-hero-copy">
          <h2>Apa yang ingin kamu kerjakan hari ini?</h2>
          <p>
            Pilih alat untuk mengolah media, dokumen PDF, atau riset data. Cari alat berdasarkan pekerjaan yang ingin diselesaikan.
          </p>
        </div>}

        <div className="tc-search-block">
          <label className="sr-only" htmlFor="tool-search">
            Cari alat atau kebutuhan
          </label>
          <div className="tc-search">
            <Search size={19} className="tc-search-icon" aria-hidden="true" />
            <input
              ref={input}
              id="tool-search"
              type="search"
              value={query}
              maxLength={160}
              autoComplete="off"
              placeholder="Cari alat, misalnya: foto 500 KB, gabung PDF, rekam presentasi..."
              aria-controls="tool-results"
              onChange={(event) => setQuery(event.target.value)}
            />
            {query && (
              <button
                type="button"
                className="tc-search-clear"
                aria-label="Hapus pencarian"
                onClick={() => {
                  setQuery("");
                  input.current?.focus();
                }}
              >
                <X size={16} />
              </button>
            )}
          </div>
          <div className="tc-examples">
            <span>Sering dicari:</span>
            {EXAMPLES.map((example) => (
              <button
                key={example}
                type="button"
                onClick={() => {
                  setQuery(example);
                  onCategoryChange(fixedCategory ? category : "Semua");
                  input.current?.focus();
                }}
              >
                {example}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="tc-controls-bar">
        {!fixedCategory && <div className="tc-filter" role="tablist" aria-label="Filter kategori alat">
          {(["Semua", ...TOOL_CATEGORIES] as const).map((item) => {
            const count = findTools("", item).length;
            const active = category === item;
            return (
              <button
                key={item}
                type="button"
                role="tab"
                aria-selected={active}
                className={`tc-filter-tab${active ? " is-active" : ""}`}
                onClick={() => onCategoryChange(item)}
              >
                <span>{item === "Semua" ? item : CATEGORIES[item].title}</span>
                <small className="tabular-nums">{count}</small>
              </button>
            );
          })}
        </div>}

        <div className="tc-result-meta">
          <p role="status" aria-live="polite" aria-atomic="true">
            <span className="tabular-nums">{results.length}</span> alat
            {query.trim() ? ` untuk “${query.trim()}”` : ""}
            {category !== "Semua" ? ` · ${category}` : ""}
          </p>
          {(query || category !== "Semua") && (
            <button type="button" className="text-button" onClick={reset}>
              Tampilkan semua
            </button>
          )}
        </div>
      </div>

      {blocked && (
        <p className="tc-busy" role="status">
          Tunggu unggahan atau pekerjaan media aktif selesai sebelum membuka alat lain.
        </p>
      )}

      {results.length > 0 ? (
        <div id="tool-results" className="tc-results">
          {results.map((tool) => {
            const Icon = toolIcon(tool.id);
            return (
              <article key={tool.id} className="tc-tool" data-tool={tool.id}>
                <a
                  className="tc-open"
                  href={blocked ? undefined : tool.href}
                  aria-disabled={blocked || undefined}
                  tabIndex={blocked ? -1 : undefined}
                  onClick={(event) => {
                    if (blocked) {
                      event.preventDefault();
                      return;
                    }

                  }}
                >
                  <div className="tc-tool-top">
                    <span className="tc-tool-icon" aria-hidden="true">
                      <Icon size={18} strokeWidth={2} />
                    </span>
                    <span className="tc-tool-category">{tool.studio && !tool.overview ? studioOverview(tool.studio).title : CATEGORIES[tool.category].title}</span>
                    <ArrowUpRight size={16} className="tc-tool-arrow" aria-hidden="true" />
                  </div>
                  <h3>{tool.title}</h3>
                  <p>{tool.description}</p>
                </a>

                <details className="tc-guide">
                  <summary>
                    <span>Panduan singkat</span>
                    <ChevronDown size={14} className="tc-guide-chevron" aria-hidden="true" />
                  </summary>
                  <ol>
                    {tool.steps.map((step) => (
                      <li key={step}>{step}</li>
                    ))}
                  </ol>
                </details>
              </article>
            );
          })}
        </div>
      ) : (
        <div className="tc-empty">
          <Search size={26} aria-hidden="true" />
          <h3>Belum ada alat yang cocok</h3>
          <p>
            Coba kata kunci yang lebih singkat seperti &ldquo;PDF&rdquo;, &ldquo;foto&rdquo;, atau &ldquo;ulasan&rdquo;, atau pilih kategori lain.
          </p>
          <button type="button" className="secondary-button" onClick={reset}>
            Tampilkan semua alat
          </button>
        </div>
      )}
    </section>
  );
}
