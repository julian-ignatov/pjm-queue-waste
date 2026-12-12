import type { Metadata } from "next";
import Link from "next/link";
import { ViewTransition } from "react";
import { Geist_Mono, Plus_Jakarta_Sans } from "next/font/google";
import { HeaderIllustration } from "@/components/HeaderIllustration";
import { InlineScript } from "@/components/InlineScript";
import { LegacyBanner } from "@/components/LegacyBanner";
import { Sidebar } from "@/components/Sidebar";
import { THEME_INIT_SCRIPT } from "@/components/theme";
import { ThemeToggle } from "@/components/ThemeToggle";
import "./globals.css";

const sans = Plus_Jakarta_Sans({
  variable: "--font-sans-face",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Queue Outlook · PJM beta",
  description:
    "Quarterly interconnection forecasts for PJM projects: queue environment, project outlook and timing-related present-value sensitivity.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${sans.variable} ${geistMono.variable} h-full antialiased`}
      // The inline script below sets data-theme before React hydrates.
      suppressHydrationWarning
    >
      <head>
        {/* Applies the saved theme (else light) before first paint, so a dark choice never flashes light. */}
        <InlineScript html={THEME_INIT_SCRIPT} />
      </head>
      <body className="flex min-h-full flex-col">
        <header className="flex items-center justify-between gap-4 border-b border-line px-4 py-3 md:px-6">
          <h1 className="text-lg font-semibold">
            <Link href="/" className="flex items-center gap-2.5 rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent">
              <HeaderIllustration className="h-9 w-9 shrink-0" />
              <span>
                Queue Outlook <span className="font-normal text-muted">· PJM beta</span>
              </span>
            </Link>
          </h1>
          <ThemeToggle />
        </header>
        <div className="flex flex-1 flex-col md:flex-row">
          <Sidebar />
          <main className="min-w-0 flex-1 p-4 md:p-6">
            <LegacyBanner />
            {/* Animates only for the landing page's "Explore the queue" link (transitionTypes ["landing-exit"]);
                every other navigation is unchanged. CSS: .lp-fade in globals.css. */}
            <ViewTransition default="none" update={{ "landing-exit": "lp-fade", default: "none" }}>
              <div>{children}</div>
            </ViewTransition>
          </main>
        </div>
        {/* Ticket 27: CC BY 4.0 attribution for the LBNL queue data (and the FERC IA-date repair). */}
        <footer className="border-t border-line px-4 py-3 text-xs text-muted md:px-6">
          Interconnection queue data: Lawrence Berkeley National Laboratory and GridTracker, <i>Queued Up: 2026 Edition</i>{" "}
          (<a href="https://creativecommons.org/licenses/by/4.0/" className="underline underline-offset-2 hover:text-foreground">CC BY 4.0</a>),
          modified with IA dates recovered from FERC filings.
        </footer>
      </body>
    </html>
  );
}
