import type { SealedArenaMatch } from "@/app/api/match/route";
import { ArenaDesk } from "@/components/ArenaDesk";
import { loadCorpusSnapshot } from "@/lib/corpus-loader";
import { sealMatchPayload } from "@/lib/match-token";
import { selectNextArenaPair } from "@/lib/matchmaker";
import { listArenaVotes } from "@/lib/storage";
import type { MatchCandidate } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const corpus = loadCorpusSnapshot();
  const votes = await listArenaVotes();
  const selected = selectNextArenaPair(corpus, votes);

  if (!selected) {
    return (
      <div className="border border-[#D5DDE2] bg-white p-8">
        <h1 className="font-editorial text-[26px] font-medium text-[#14191F]">
          No hay duelos disponibles todavía
        </h1>
        <p className="mt-2 max-w-[60ch] text-[15px] text-[#4F5D6B]">
          Ejecuta el exportador de datos del repositorio para poblar{" "}
          <code className="font-mono text-[13px]">arena/src/data/arena_corpus.json</code>{" "}
          con al menos dos modelos completos sobre Bench v5.
        </p>
      </div>
    );
  }

  const respA = corpus.respuestas[selected.prompt.id][selected.modeloA];
  const respB = corpus.respuestas[selected.prompt.id][selected.modeloB];

  const initialMatch: MatchCandidate = {
    match_token: sealMatchPayload<SealedArenaMatch>({
      kind: "arena",
      prompt_id: selected.prompt.id,
      categoria: selected.prompt.categoria,
      modelo_a: selected.modeloA,
      modelo_b: selected.modeloB,
    }),
    prompt: selected.prompt,
    lado_a: {
      texto: respA.texto,
      palabras: respA.metricas.palabras,
    },
    lado_b: {
      texto: respB.texto,
      palabras: respB.metricas.palabras,
    },
    generos: corpus.generos,
    total_pares_disponibles: selected.totalPairs,
    votos_totales_arena: votes.length,
  };

  return <ArenaDesk initialMatch={initialMatch} />;
}
