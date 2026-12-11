"use client";

import { ArrowUpRight, AudioLines, Database, FileText, Search, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { type CatalogTool, findTools } from "@/features/tool-catalog/catalog";
import type { MediaTool } from "@/components/tool-navigation";

type Props = {
  open: boolean;
  onClose: () => void;
  onSelectMedia?: (tool: MediaTool) => void;
};

export function ToolCommandDialog({ open, onClose, onSelectMedia }: Props) {
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const results = findTools(query, "Semua");

  useEffect(() => {
    if (!open) {
      setQuery("");
      setSelectedIndex(0);
      return;
    }
    const timer = window.setTimeout(() => inputRef.current?.focus(), 20);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open, onClose]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  if (!open) return null;

  function activateTool(tool: CatalogTool) {
    onClose();
    if (tool.mediaTool && onSelectMedia) {
      onSelectMedia(tool.mediaTool);
      return;
    }
    window.location.href = tool.href;
  }

  return (
    <div
      className="cmd-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Cari dan buka alat"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="cmd-panel">
        <div className="cmd-search-row">
          <Search size={18} className="cmd-search-icon" aria-hidden="true" />
          <input
            ref={inputRef}
            type="search"
            value={query}
            maxLength={120}
            autoComplete="off"
            placeholder="Cari alat, misalnya: gabung PDF, foto 500 KB, transkrip..."
            aria-label="Cari alat MyTools"
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "ArrowDown") {
                event.preventDefault();
                setSelectedIndex((current) => (results.length ? (current + 1) % results.length : 0));
              } else if (event.key === "ArrowUp") {
                event.preventDefault();
                setSelectedIndex((current) => (results.length ? (current - 1 + results.length) % results.length : 0));
              } else if (event.key === "Enter" && results[selectedIndex]) {
                event.preventDefault();
                activateTool(results[selectedIndex]);
              }
            }}
          />
          <button type="button" className="cmd-close" onClick={onClose} aria-label="Tutup pencarian">
            <X size={16} />
          </button>
        </div>

        <div className="cmd-results" role="listbox" aria-label="Hasil pencarian alat">
          {results.length === 0 ? (
            <div className="cmd-empty">
              <p>Tidak ada alat yang cocok untuk &ldquo;{query.trim()}&rdquo;.</p>
              <span>Coba kata kunci seperti PDF, foto, video, audio, atau ulasan.</span>
            </div>
          ) : (
            results.map((tool, index) => {
              const Icon = tool.category === "Dokumen" ? FileText : tool.category === "Media" ? AudioLines : Database;
              const isSelected = index === selectedIndex;
              return (
                <a
                  key={tool.id}
                  href={tool.href}
                  role="option"
                  aria-selected={isSelected}
                  className={`cmd-item${isSelected ? " is-selected" : ""}`}
                  onMouseEnter={() => setSelectedIndex(index)}
                  onClick={(event) => {
                    if (tool.mediaTool && onSelectMedia && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
                      event.preventDefault();
                      activateTool(tool);
                    } else {
                      onClose();
                    }
                  }}
                >
                  <span className="cmd-item-icon" aria-hidden="true">
                    <Icon size={16} />
                  </span>
                  <span className="cmd-item-copy">
                    <strong>{tool.title}</strong>
                    <small>{tool.description}</small>
                  </span>
                  <span className="cmd-item-meta">
                    <span>{tool.category}</span>
                    <ArrowUpRight size={14} aria-hidden="true" />
                  </span>
                </a>
              );
            })
          )}
        </div>

        <div className="cmd-foot">
          <span>Gunakan panah atas/bawah dan Enter untuk membuka alat</span>
          <kbd>ESC</kbd>
        </div>
      </div>
    </div>
  );
}
