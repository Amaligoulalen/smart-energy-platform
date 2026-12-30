"use client";

import { Leaf, Activity, Building2, ChartNoAxesCombined, ChevronRight, LayoutDashboard, Zap } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

const navigation = [
  { href: "/dashboard", label: "Vue d’ensemble", icon: LayoutDashboard },
  { href: "/buildings", label: "Parc de bâtiments", icon: Building2 },
  { href: "/forecast", label: "Prévisions", icon: ChartNoAxesCombined },
  { href: "/anomalies", label: "Anomalies", icon: Activity },
];

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const current = navigation.find(({ href }) => href === pathname)?.label;
  return <div className="shell">
    <aside className="sidebar">
      <Link href="/dashboard" className="brand"><span className="brand-mark"><Zap size={21} /></span>
        <span>Énergie<span className="brand-light"> Pilotage</span></span>
      </Link>
      <nav aria-label="Navigation principale">
        {navigation.map(({ href, label, icon: Icon }) => <Link key={href} href={href}
          aria-current={pathname === href ? "page" : undefined} className={pathname === href ? "active" : ""}>
          <Icon size={22} /><span>{label}</span>
        </Link>)}
      </nav>
      <div className="sidebar-footer"><Activity size={17} /><span>Source des données<br /><strong>ASHRAE · Électricité</strong></span></div>
    </aside>
    <div className="workspace">
      <header className="topbar"><span>Tableaux de bord</span><ChevronRight size={15} /><strong>{current}</strong><span className="energy-tag"><Leaf size={18}/> Suivi énergétique</span></header>
      <main className="content">{children}</main>
    </div>
  </div>;
}
