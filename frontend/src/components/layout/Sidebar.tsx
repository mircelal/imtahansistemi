import type { CSSProperties } from "react";
import { NavLink, useLocation } from "react-router-dom";
import type { NavItem } from "./navConfig";
import {
  IconChevronSidebar,
  IconLogout
} from "../icons";
import { useCourseMenuPermissions } from "./courseMenu";
import { getNavGroupsForRole } from "./navConfig";
import SidebarUserCard from "./SidebarUserCard";
import ChangePasswordForm from "./ChangePasswordForm";
import PoweredByMirTech from "../PoweredByMirTech";

type SidebarProps = {
  collapsed: boolean;
  onToggleCollapsed: () => void;
  onNavClick: () => void;
  systemName: string;
  hasLogo: boolean;
  logoVersion: number;
  user: { full_name: string; role: string } | null;
  onLogout: () => void;
  sidebarWidthPx: number;
  menuOpen: boolean;
  bookletCourseSalesEnabled?: boolean;
  courseExamB2cSalesEnabled?: boolean;
};

function navItemActive(item: NavItem, pathname: string, search: string, routeActive: boolean) {
  const selling = pathname === "/" && new URLSearchParams(search).get("tab") === "satish";
  if (item.to.includes("tab=satish")) return selling;
  if (item.end && item.to === "/") return pathname === "/" && !selling;
  return routeActive;
}

function navLinkClass({ isActive }: { isActive: boolean }) {
  const base =
    "group/nav relative flex h-8 items-center gap-2.5 rounded-lg px-2.5 text-[13px] font-medium leading-none tracking-tight transition-colors duration-200 ease-out";
  if (isActive) {
    return `${base} bg-white/[0.22] text-white shadow-[inset_0_0_0_1px_rgba(255,255,255,0.3)]`;
  }
  return `${base} text-sidebar-text hover:bg-white/[0.1] hover:text-sidebar-active`;
}

function NavGroupLabel({ label, collapsed }: { label: string; collapsed: boolean }) {
  if (collapsed) {
    return <div className="mx-2 my-2 h-px bg-white/[0.08]" aria-hidden />;
  }
  return (
    <p className="mb-1 mt-3 px-2.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-sidebar-muted first:mt-0">
      {label}
    </p>
  );
}

export default function Sidebar({
  collapsed,
  onToggleCollapsed,
  onNavClick,
  systemName,
  hasLogo,
  logoVersion,
  user,
  onLogout,
  sidebarWidthPx,
  menuOpen,
  bookletCourseSalesEnabled = false,
  courseExamB2cSalesEnabled = false,
}: SidebarProps) {
  const menu = useCourseMenuPermissions();
  const navGroups = getNavGroupsForRole(user?.role, {
    bookletCourseSalesEnabled,
    courseExamB2cSalesEnabled,
    menuPermissions: menu.allowed,
  });
  const { pathname, search } = useLocation();

  return (
    <aside
      className={`app-sidebar fixed inset-y-0 left-0 z-50 flex h-full max-h-[100dvh] w-[min(85vw,288px)] flex-col border-r border-black/[0.08] bg-sidebar-bg shadow-[8px_0_32px_rgba(0,0,0,0.18)] transition-[transform,width] duration-300 ease-[cubic-bezier(0.4,0,0.2,1)] print:hidden md:static md:h-screen md:max-h-[100dvh] md:w-[var(--sidebar-w)] md:max-w-none md:shrink-0 md:translate-x-0 md:shadow-[4px_0_24px_rgba(0,0,0,0.06)] ${
        menuOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0"
      }`}
      style={{ ["--sidebar-w" as string]: `${sidebarWidthPx}px` } as CSSProperties}
    >
      <div className="flex h-full max-h-screen min-h-0 w-full flex-col md:max-h-screen md:shrink-0">
        <div className="flex min-h-0 flex-1 flex-col pt-3">
          {/* Brand — bir sətir: loqo + ad */}
          <div className={`shrink-0 ${collapsed ? "px-2" : "px-2.5"}`}>
            <div className={`flex items-center ${collapsed ? "flex-col gap-2" : "gap-2"}`}>
              <div className={`flex min-w-0 items-center ${collapsed ? "" : "flex-1 gap-2.5"}`}>
                {hasLogo ? (
                  <img
                    src={`/api/settings/public/logo?v=${logoVersion}`}
                    alt=""
                    className="h-8 w-8 shrink-0 object-contain"
                  />
                ) : (
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-b from-[#424245] to-[#2c2c2e] text-[10px] font-semibold tracking-tight text-white ring-1 ring-white/10">
                    OMR
                  </div>
                )}
                {!collapsed ? (
                  <div className="min-w-0">
                    <p className="truncate text-[13px] font-semibold leading-tight tracking-tight text-sidebar-active">{systemName}</p>
                    <p className="truncate text-[11px] leading-tight text-sidebar-muted">İmtahan sistemi</p>
                  </div>
                ) : null}
              </div>
              <button
                type="button"
                onClick={onToggleCollapsed}
                className="hidden h-7 w-7 shrink-0 items-center justify-center rounded-md text-sidebar-muted transition hover:bg-white/[0.08] hover:text-sidebar-active md:flex"
                title={collapsed ? "Paneli aç" : "Paneli bağla"}
                aria-label={collapsed ? "Paneli aç" : "Paneli bağla"}
              >
                <IconChevronSidebar collapsed={collapsed} />
              </button>
            </div>
          </div>

          {/* User card */}
          {user ? <SidebarUserCard fullName={user.full_name} role={user.role} collapsed={collapsed} onExpand={onToggleCollapsed} /> : null}

          {/* Navigation */}
          <nav className="sidebar-nav-scroll mt-3 min-h-0 flex-1 space-y-px overflow-x-hidden overflow-y-auto overscroll-y-contain px-2">
            {navGroups.map((group) => (
              <div key={group.id}>
                <NavGroupLabel label={group.label} collapsed={collapsed} />
                {group.items.map((item) => (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.end}
                    className={({ isActive }) =>
                      `${navLinkClass({ isActive: navItemActive(item, pathname, search, isActive) })} ${collapsed ? "justify-center px-2" : ""}`
                    }
                    title={collapsed ? item.label : undefined}
                    onClick={onNavClick}
                  >
                    {({ isActive }) => {
                      const active = navItemActive(item, pathname, search, isActive);
                      return (
                      <>
                        <span className={`shrink-0 ${active ? "text-white" : "text-sidebar-muted"}`}>{item.icon}</span>
                        {!collapsed ? <span className="truncate">{item.label}</span> : null}
                        {collapsed ? (
                          <span className="pointer-events-none absolute left-full z-50 ml-2 hidden whitespace-nowrap rounded-lg bg-[#2c2c2e] px-2.5 py-1.5 text-xs font-medium text-white opacity-0 shadow-lg ring-1 ring-white/10 transition-opacity group-hover/nav:opacity-100 md:group-hover/nav:block">
                            {item.label}
                          </span>
                        ) : null}
                      </>
                      );
                    }}
                  </NavLink>
                ))}
              </div>
            ))}
          </nav>
        </div>

        {/* Footer logout */}
        {user ? (
          <div className="shrink-0 border-t border-white/[0.08] px-2 py-2">
            <ChangePasswordForm collapsed={collapsed} onExpand={onToggleCollapsed} />
            <button
              type="button"
              aria-label="Çıxış"
              className={`flex h-8 w-full items-center gap-2 rounded-lg text-[13px] font-medium leading-none text-sidebar-text transition hover:bg-white/[0.06] hover:text-sidebar-active ${collapsed ? "justify-center px-2" : "px-2.5"}`}
              onClick={onLogout}
            >
              <IconLogout className="shrink-0" />
              {!collapsed ? <span>Çıxış</span> : null}
            </button>
            {!collapsed ? <PoweredByMirTech variant="sidebar" className="mt-1.5" /> : null}
          </div>
        ) : null}
      </div>
    </aside>
  );
}
