"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  getSessionVoteCount,
  subscribeSessionVoteCount,
} from "@/lib/session-counter";

const NAV_ITEMS = [
  { href: "/", label: "Arena ciega" },
  { href: "/turing", label: "Test de Turing" },
  { href: "/leaderboard", label: "Leaderboard" },
];

export function SiteHeader() {
  const pathname = usePathname();
  const [sessionVotes, setSessionVotes] = useState<number>(0);

  useEffect(() => {
    setSessionVotes(getSessionVoteCount());
    return subscribeSessionVoteCount(setSessionVotes);
  }, []);

  const voteLabel = `${sessionVotes} ${sessionVotes === 1 ? "voto" : "votos"}`;

  return (
    <header className="sticky top-0 z-30 border-b border-[#D5DDE2] bg-[#FFFFFF]/95 backdrop-blur-xs">
      <div className="mx-auto w-full max-w-[1260px] px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col md:flex-row md:items-center md:justify-between">
          <div className="flex items-center justify-between gap-4 border-b border-[#E5ECEF] py-3 md:border-b-0 md:py-0">
            <div className="flex items-center gap-8">
              <Link
                href="/"
                className="flex shrink-0 items-center gap-2.5 whitespace-nowrap text-[#14191F] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0E4D92] md:py-3.5"
              >
                <span
                  className="h-5 w-[3px] shrink-0 bg-[#0E4D92]"
                  aria-hidden="true"
                />
                <span className="font-editorial text-[19px] font-medium tracking-[-0.015em]">
                  Arena Cadencia-CL
                </span>
              </Link>

              <nav
                aria-label="Navegación principal"
                className="hidden items-center gap-2 md:flex"
              >
                {NAV_ITEMS.map((item) => {
                  const active =
                    item.href === "/"
                      ? pathname === "/"
                      : pathname.startsWith(item.href);
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      className={`relative whitespace-nowrap px-3 py-4 text-[14px] font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[#0E4D92] ${
                        active
                          ? "text-[#0E4D92]"
                          : "text-[#4F5D6B] hover:text-[#14191F]"
                      }`}
                    >
                      {item.label}
                      {active ? (
                        <span
                          className="absolute inset-x-3 bottom-0 h-[2px] bg-[#0E4D92]"
                          aria-hidden="true"
                        />
                      ) : null}
                    </Link>
                  );
                })}
              </nav>
            </div>

            <div className="flex shrink-0 items-center gap-1.5 whitespace-nowrap text-[12px] text-[#4F5D6B] tabular-nums md:hidden">
              <span>Sesión:</span>
              <span className="font-medium text-[#14191F]">{voteLabel}</span>
            </div>
          </div>

          {/* Mobile single-row navigation bar */}
          <nav
            aria-label="Navegación principal móvil"
            className="-mx-1 flex items-center gap-1 md:hidden"
          >
            {NAV_ITEMS.map((item) => {
              const active =
                item.href === "/"
                  ? pathname === "/"
                  : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`relative flex-1 whitespace-nowrap px-2 py-2.5 text-center text-[13px] font-medium transition-colors ${
                    active
                      ? "text-[#0E4D92]"
                      : "text-[#4F5D6B] hover:text-[#14191F]"
                  }`}
                >
                  {item.label}
                  {active ? (
                    <span
                      className="absolute inset-x-2 bottom-0 h-[2px] bg-[#0E4D92]"
                      aria-hidden="true"
                    />
                  ) : null}
                </Link>
              );
            })}
          </nav>

          <div className="hidden shrink-0 items-center gap-2 whitespace-nowrap text-[13px] text-[#4F5D6B] tabular-nums md:flex">
            <span>Sesión:</span>
            <span className="font-medium text-[#14191F]">{voteLabel}</span>
          </div>
        </div>
      </div>
    </header>
  );
}
