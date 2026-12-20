import type { Metadata } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans, Newsreader } from "next/font/google";
import Link from "next/link";
import { SiteHeader } from "@/components/SiteHeader";
import "./globals.css";

const ibmPlexSans = IBM_Plex_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-ibm-plex-sans",
  display: "swap",
});

const newsreader = Newsreader({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  style: ["normal", "italic"],
  variable: "--font-newsreader",
  display: "swap",
});

const ibmPlexMono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-ibm-plex-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Arena Cadencia-CL | Evaluación ciega de prosa chilena",
  description:
    "Mesa editorial y laboratorio empírico para evaluar prosa natural en español de Chile mediante duelos ciegos A/B, Test de Turing pre-2022 y Leaderboard Bench v5.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="es-CL"
      className={`${ibmPlexSans.variable} ${newsreader.variable} ${ibmPlexMono.variable}`}
    >
      <body className="flex min-h-dvh flex-col bg-[#F4F6F4] text-[#14191F] antialiased">
        <SiteHeader />
        <main className="mx-auto w-full max-w-[1260px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>
        <footer className="border-t border-[#D5DDE2] bg-[#FFFFFF]">
          <div className="mx-auto flex w-full max-w-[1260px] flex-col gap-2 px-4 py-4 text-[13px] text-[#4F5D6B] sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
            <p>
              Arena Cadencia-CL. Corpus Bench v5 de 40 encargos en 11 géneros
              chilenos.
            </p>
            <div className="flex items-center gap-5">
              <Link
                href="/leaderboard"
                className="underline-offset-4 hover:text-[#0E4D92] hover:underline"
              >
                Leaderboard
              </Link>
              <a
                href="/api/export"
                className="underline-offset-4 hover:text-[#0E4D92] hover:underline"
              >
                Exportar votos JSONL
              </a>
            </div>
          </div>
        </footer>
      </body>
    </html>
  );
}
