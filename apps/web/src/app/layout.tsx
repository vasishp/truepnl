import type { Metadata, Viewport } from "next";
import React from "react";
import "./globals.css";
import { AppShell } from "./_shell/AppShell";

export const metadata: Metadata = {
  title: "TrueP&L | Telegram Option Tips, Paper-Traded",
  description:
    "See if Telegram option tips actually make money after a 60-second human delay, real NSE and BSE prices, brokerage, and taxes.",
  icons: {
    icon: "/favicon.svg",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#F8FAFC",
};

export default function RootLayout({
  children,
}: {
  readonly children: React.ReactNode;
}): React.JSX.Element {
  return (
    <html lang="en">
      <body className="min-h-screen bg-canvas font-sans text-ink-primary antialiased">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
