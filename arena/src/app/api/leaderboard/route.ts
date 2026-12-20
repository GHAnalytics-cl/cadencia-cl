import { NextResponse } from "next/server";
import { buildLiveLeaderboard } from "@/lib/live-leaderboard";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const payload = await buildLiveLeaderboard();
    return NextResponse.json(payload, {
      headers: { "Cache-Control": "no-store" },
    });
  } catch (err) {
    const message =
      err instanceof Error
        ? err.message
        : "No se pudo calcular el leaderboard.";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
