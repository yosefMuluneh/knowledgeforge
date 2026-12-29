import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import "./auth.css";

export const metadata: Metadata = {
  title: "KnowledgeForge — Evidence workspace",
  description: "Search your documents and get answers grounded in page-level evidence.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
