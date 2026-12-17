import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NIDHI AI — Discover Hidden Value. Unlock Business Growth.",
  description: "Enterprise AI Agent and Business Intelligence Platform",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
