import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { LegacyBanner } from "@/components/LegacyBanner";
import { Sidebar } from "@/components/Sidebar";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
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
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="flex min-h-full flex-col">
        <header className="border-b border-line px-4 py-3 md:px-6">
          <h1 className="text-lg font-semibold">
            Queue Outlook <span className="font-normal text-muted">· PJM beta</span>
          </h1>
        </header>
        <div className="flex flex-1 flex-col md:flex-row">
          <Sidebar />
          <main className="min-w-0 flex-1 p-4 md:p-6">
            <LegacyBanner />
            {children}
          </main>
        </div>
      </body>
    </html>
  );
}
