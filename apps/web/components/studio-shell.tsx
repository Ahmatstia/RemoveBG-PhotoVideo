"use client";

import { ChevronRight, ShieldCheck, X } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import type { ToolCategory } from "@/features/tool-catalog/catalog";
import { AppHeader } from "@/components/app-header";
import { type ActiveToolId, type MediaTool, ToolNavigation } from "@/components/tool-navigation";

type Props = {
  activeTool: ActiveToolId;
  category: ToolCategory;
  title: string;
  description: string;
  actions?: ReactNode;
  onSelectMediaTool?: (tool: MediaTool) => void;
  onNavigateHome?: () => void;
  navDisabled?: boolean;
  maxWidth?: "default" | "wide";
  children: ReactNode;
};

export function StudioShell({
  activeTool,
  category,
  title,
  description,
  actions,
  onSelectMediaTool,
  onNavigateHome,
  navDisabled = false,
  maxWidth = "default",
  children,
}: Props) {
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [drawerOpen]);

  const categoryHref = `/?category=${encodeURIComponent(category)}`;

  return (
    <div className="studio-root">
      <AppHeader
        activeNav={category}
        showSidebarToggle
        onOpenSidebar={() => setDrawerOpen(true)}
        onNavigateHome={onNavigateHome}
        onSelectMedia={onSelectMediaTool}
      />

      {drawerOpen && (
        <div
          className="studio-drawer-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Navigasi alat kerja"
          onClick={(event) => {
            if (event.target === event.currentTarget) setDrawerOpen(false);
          }}
        >
          <div className="studio-drawer">
            <div className="studio-drawer-head">
              <strong>Daftar alat</strong>
              <button
                type="button"
                className="studio-drawer-close"
                onClick={() => setDrawerOpen(false)}
                aria-label="Tutup daftar alat"
              >
                <X size={18} />
              </button>
            </div>
            <div className="studio-drawer-body">
              <ToolNavigation
                activeTool={activeTool}
                onSelectTool={onSelectMediaTool}
                onNavigate={() => setDrawerOpen(false)}
                disabled={navDisabled}
              />
            </div>
          </div>
        </div>
      )}

      <div className={`studio-container${maxWidth === "wide" ? " is-wide" : ""}`}>
        <div className="studio-layout">
          <aside className="studio-sidebar" aria-label="Menu alat">
            <ToolNavigation
              activeTool={activeTool}
              onSelectTool={onSelectMediaTool}
              disabled={navDisabled}
            />
            <div className="studio-sidebar-note">
              <ShieldCheck size={14} aria-hidden="true" />
              <span>Diproses lokal di perangkat ini tanpa mengunggah file ke server luar.</span>
            </div>
          </aside>

          <main className="studio-main">
            <div className="studio-page-header">
              <div className="studio-page-heading">
                <nav className="studio-breadcrumb" aria-label="Jejak halaman">
                  <a
                    href="/"
                    onClick={(event) => {
                      if (onNavigateHome && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
                        event.preventDefault();
                        onNavigateHome();
                      }
                    }}
                  >
                    Beranda
                  </a>
                  <ChevronRight size={13} aria-hidden="true" />
                  <a href={categoryHref}>{category}</a>
                  <ChevronRight size={13} aria-hidden="true" />
                  <span aria-current="page">{title}</span>
                </nav>
                <h1>{title}</h1>
                <p>{description}</p>
              </div>
              {actions && <div className="studio-page-actions">{actions}</div>}
            </div>

            <div className="studio-content">{children}</div>
          </main>
        </div>

        <footer className="app-footer">MyTools · Studio lokal pribadi</footer>
      </div>
    </div>
  );
}
