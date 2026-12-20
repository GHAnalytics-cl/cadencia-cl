import { NextRequest, NextResponse } from "next/server";
import {
  formatExportJsonl,
  listArenaVotes,
  listTuringVotes,
} from "@/lib/storage";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  try {
    const modo = request.nextUrl.searchParams.get("modo");
    const [arenaVotes, turingVotes] = await Promise.all([
      modo === "turing" ? Promise.resolve([]) : listArenaVotes(),
      modo === "arena" ? Promise.resolve([]) : listTuringVotes(),
    ]);

    const jsonl = formatExportJsonl(arenaVotes, turingVotes);

    return new NextResponse(jsonl, {
      status: 200,
      headers: {
        "Content-Type": "application/x-ndjson; charset=utf-8",
        "Content-Disposition":
          'attachment; filename="arena-cadencia-votos.jsonl"',
        "Cache-Control": "no-store",
      },
    });
  } catch (err) {
    const message =
      err instanceof Error ? err.message : "Error al exportar votos.";
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
