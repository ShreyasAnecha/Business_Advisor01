import type { Metadata } from "next";
import { PointerGlow } from "@/components/pointer-glow";
import "./globals.css";

export const metadata: Metadata = {
  title: "Udyog Mitra",
  description: "Forecast your business. Explore cash decisions. Keep the evidence.",
};

// Restores an explicit choice before first paint, otherwise follows the OS theme.
const themeScript = `try{const t=localStorage.getItem('udyog-theme');if(t==='dark'||(!t&&window.matchMedia('(prefers-color-scheme: dark)').matches))document.documentElement.classList.add('dark')}catch(e){}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body><PointerGlow />{children}</body>
    </html>
  );
}
