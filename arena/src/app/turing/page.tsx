import type { SealedTuringMatch } from "@/app/api/turing/match/route";
import { TuringDesk } from "@/components/TuringDesk";
import { loadLeaderboardSnapshot } from "@/lib/corpus-loader";
import { countWords } from "@/lib/format";
import { sealMatchPayload } from "@/lib/match-token";
import { listTuringVotes } from "@/lib/storage";
import {
  computeTuringStats,
  DEFAULT_LOCAL_TURING_REL_PATH,
  loadPrivateTuringCorpus,
  selectNextTuringItem,
} from "@/lib/turing-loader";
import type { TuringMatchResponse } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function TuringPage() {
  const [{ source, items }, votes] = await Promise.all([
    loadPrivateTuringCorpus(),
    listTuringVotes(),
  ]);

  const stats = computeTuringStats(votes);
  const snapshot = loadLeaderboardSnapshot();

  let initialData: TuringMatchResponse;

  if (!source || items.length === 0) {
    initialData = {
      available: false,
      track_b_v2: snapshot.track_b_v2 ?? null,
      setup_hint: {
        env_var: "CADENCIA_TURING_DIR",
        default_local_path: DEFAULT_LOCAL_TURING_REL_PATH,
        supabase_table: "turing_items",
        track_b_v2: snapshot.track_b_v2 ?? null,
      },
      stats,
    };
  } else {
    const picked = selectNextTuringItem(items, votes);
    if (!picked) {
      initialData = {
        available: false,
        track_b_v2: snapshot.track_b_v2 ?? null,
        stats,
      };
    } else {
      const { item, humanoSide } = picked;
      const textoA = humanoSide === "a" ? item.texto_humano : item.texto_ia;
      const textoB = humanoSide === "b" ? item.texto_humano : item.texto_ia;

      initialData = {
        available: true,
        source,
        total_items: items.length,
        track_b_v2: snapshot.track_b_v2 ?? null,
        match: {
          match_token: sealMatchPayload<SealedTuringMatch>({
            kind: "turing",
            prompt_id: item.id,
            categoria: item.categoria,
            humano_side: humanoSide,
            fuente_humana: item.fuente_original,
            anio_humano: item.anio_original,
            modelo_ia: item.modelo_ia,
            modelo_ia_nombre: item.modelo_ia_nombre,
            metricas_humano: item.metricas_humano,
            metricas_ia: item.metricas_ia,
          }),
          prompt_id: item.id,
          categoria: item.categoria,
          pauta_system: item.pauta_system,
          pauta_user: item.pauta_user,
          lado_a: { texto: textoA, palabras: countWords(textoA) },
          lado_b: { texto: textoB, palabras: countWords(textoB) },
        },
        stats,
      };
    }
  }

  return <TuringDesk initialData={initialData} />;
}
