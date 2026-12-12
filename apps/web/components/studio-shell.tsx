"use client";

import { ChevronRight, ShieldCheck, X } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { useModalFocus } from "./use-modal-focus";
import type { ToolCategory } from "@/features/tool-catalog/catalog";
import { CATEGORIES, studioForTool, studioOverview } from "@/features/tool-catalog/hierarchy";
import { AppHeader } from "@/components/app-header";
import { type ActiveToolId, ToolNavigation } from "@/components/tool-navigation";

type Props = {
  activeTool?: ActiveToolId;
  activeFeature?: string;
  category?: ToolCategory;
  allNavigation?: boolean;
  hideHeading?: boolean;
  title: string;
  description: string;
  actions?: ReactNode;
  navDisabled?: boolean;
  maxWidth?: "default" | "wide";
  children: ReactNode;
};

export function StudioShell({
  activeTool,
  activeFeature,
  category,
  allNavigation = false,
  hideHeading = false,
  title,
  description,
  actions,
  navDisabled = false,
  maxWidth = "default",
  children,
}: Props) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const drawer = useRef<HTMLDivElement>(null);
  useModalFocus(drawerOpen, drawer);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [drawerOpen]);

  const categoryHref = category ? CATEGORIES[category].href : "/";
  const studio = !allNavigation ? studioForTool(activeFeature ?? activeTool ?? "") : undefined;
  const overview = studio ? studioOverview(studio) : undefined;

  return (
    <div className="studio-root">
      <AppHeader
        activeNav={category ?? "Beranda"}
        showSidebarToggle
        onOpenSidebar={() => setDrawerOpen(true)}
        disabled={navDisabled}
      />

      {drawerOpen && (
        <div
          className="studio-drawer-backdrop"
          ref={drawer}
          role="dialog"
          aria-modal="true"
          aria-label="Navigasi alat kerja"
          onClick={(event) => {
            if (event.target === event.currentTarget) setDrawerOpen(false);
          }}
        >
          <div className="studio-drawer">
            <div className="studio-drawer-head">
              <strong>{overview?.title ?? (category ? CATEGORIES[category].title : "Semua alat")}</strong>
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
                activeFeature={activeFeature}
                category={category}
                allNavigation={allNavigation}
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
              activeFeature={activeFeature}
              category={category}
              allNavigation={allNavigation}
              disabled={navDisabled}
            />
            <div className="studio-sidebar-note">
              <ShieldCheck size={14} aria-hidden="true" />
              <div><strong>Ruang kerja lokal</strong><span>File diproses di perangkat ini.</span></div>
            </div>
          </aside>

          <main className="studio-main">
            {!hideHeading && <div className="studio-page-header">
              <div className="studio-page-heading">
                {!allNavigation && <nav className="studio-breadcrumb" aria-label="Jejak halaman">
                  <a
                    href={navDisabled ? undefined : "/"}
                    aria-disabled={navDisabled || undefined}
                    onClick={(event) => {
                      if (navDisabled) { event.preventDefault(); return; }
                    }}
                  >
                    Beranda
                  </a>
                  {category && (activeTool || activeFeature) && <><ChevronRight size={13} aria-hidden="true" />
                  <a href={navDisabled ? undefined : categoryHref} aria-disabled={navDisabled || undefined}>{CATEGORIES[category].title}</a></>}
                  {overview && activeFeature !== overview.id && <><ChevronRight size={13} aria-hidden="true"/><a href={navDisabled ? undefined : overview.href} aria-disabled={navDisabled || undefined}>{overview.title}</a></>}
                  <ChevronRight size={13} aria-hidden="true" />
                  <span aria-current="page">{title}</span>
                </nav>}
                <h1>{title}</h1>
                <p>{description}</p>
              </div>
              {actions && <div className="studio-page-actions">{actions}</div>}
            </div>}

            <div className="studio-content">{children}</div>
          </main>
        </div>

        <footer className="app-footer">MyTools · Studio lokal pribadi</footer>
      </div>
    </div>
  );
}
