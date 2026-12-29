import type { Metadata, Viewport } from "next";
import React from "react";
import "./globals.css";
import { AppShell } from "./_shell/AppShell";

export const metadata: Metadata = {
  title: "TrueP&L | Indian Telegram Paper-Trade Forensic Audit",
  description:
    "Audited 3-Line paper-trade comparison across Tipster Claimed, Realistic Follower (t+60s), and Took Tip & Forgot (15:15 IST) on Indian Telegram channels.",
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
