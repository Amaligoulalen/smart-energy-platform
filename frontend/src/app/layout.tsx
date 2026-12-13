import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Shell } from "@/components/Shell";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Énergie Pilotage", template: "%s | Énergie Pilotage" },
  description: "Pilotage de la consommation électrique des bâtiments du parc ASHRAE.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return <html lang="fr"><body><Shell>{children}</Shell></body></html>;
}
