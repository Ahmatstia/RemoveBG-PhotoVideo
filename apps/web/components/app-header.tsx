"use client";

import { Layers, Menu, Search } from "lucide-react";
import { useEffect, useState } from "react";
import type { ToolCategory } from "@/features/tool-catalog/catalog";
import type { MediaTool } from "@/components/tool-navigation";
import { ToolCommandDialog } from "@/components/tool-command-dialog";

export type HeaderNavKey = "Beranda" | ToolCategory;

const NAV_LINKS: Array<{ key: HeaderNavKey; label: string; href: string }> = [
  { key: "Beranda", label: "Beranda", href: "/" },
  { key: "Media", label: "Media", href: "/?category=Media" },
  { key: "Dokumen", label: "Dokumen", href: "/?category=Dokumen" },
  { key: "Riset & Data", label: "Riset & Data", href: "/?category=Riset%20%26%20Data" },
];

type Props = {
  activeNav?: HeaderNavKey;
  showSidebarToggle?: boolean;
  onOpenSidebar?: () => void;
  onSelectNav?: (key: HeaderNavKey) => void;
  onNavigateHome?: () => void;
  onSelectMedia?: (tool: MediaTool) => void;
};

export function AppHeader({
  activeNav = "Beranda",
  showSidebarToggle = false,
  onOpenSidebar,
  onSelectNav,
  onNavigateHome,
  onSelectMedia,
}: Props) {
  const [commandOpen, setCommandOpen] = useState(false);

  useEffect(() => {
    const handleShortcut = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen((current) => !current);
      }
    };
    window.addEventListener("keydown", handleShortcut);
    return () => window.removeEventListener("keydown", handleShortcut);
  }, []);

  return (
    <>
      <header className="app-header">
        <div className="app-header-inner">
          <div className="app-header-left">
            {showSidebarToggle && onOpenSidebar && (
              <button
                type="button"
                className="header-menu-btn"
                onClick={onOpenSidebar}
                aria-label="Buka daftar alat"
              >
                <Menu size={18} />
              </button>
            )}
            <a
              href="/"
              className="app-brand"
              onClick={(event) => {
                if (onNavigateHome && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
                  event.preventDefault();
                  onNavigateHome();
                }
              }}
            >
              <span className="app-brand-mark" aria-hidden="true">
                <Layers size={17} strokeWidth={2.2} />
              </span>
              <span className="app-brand-wordmark">MyTools</span>
            </a>
          </div>

          <nav className="app-header-nav" aria-label="Navigasi utama">
            {NAV_LINKS.map((item) => {
              const isActive = activeNav === item.key;
              return (
                <a
                  key={item.key}
                  href={item.href}
                  className={`app-header-link${isActive ? " is-active" : ""}`}
                  aria-current={isActive ? "page" : undefined}
                  onClick={(event) => {
                    if (onSelectNav && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
                      event.preventDefault();
                      onSelectNav(item.key);
                    }
                  }}
                >
                  {item.label}
                </a>
              );
            })}
          </nav>

          <div className="app-header-right">
            <button
              type="button"
              className="header-search-btn"
              onClick={() => setCommandOpen(true)}
              aria-label="Cari alat cepat"
            >
              <Search size={15} aria-hidden="true" />
              <span>Cari alat</span>
              <kbd aria-hidden="true">Ctrl K</kbd>
            </button>
          </div>
        </div>
      </header>

      <ToolCommandDialog
        open={commandOpen}
        onClose={() => setCommandOpen(false)}
        onSelectMedia={onSelectMedia}
      />
    </>
  );
}
