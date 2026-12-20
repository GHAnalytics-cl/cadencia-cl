import crypto from "node:crypto";
import type { ArenaPrompt, ArenaVoteRecord, CorpusSnapshot } from "./types";

export interface SelectedPair {
  prompt: ArenaPrompt;
  modeloA: string;
  modeloB: string;
  totalPairs: number;
}

function pairKey(promptId: string, m1: string, m2: string): string {
  const [lo, hi] = m1 < m2 ? [m1, m2] : [m2, m1];
  return `${promptId}::${lo}::${hi}`;
}

export function selectNextArenaPair(
  corpus: CorpusSnapshot,
  votes: ArenaVoteRecord[],
  options: {
    sessionId?: string | null;
    categoria?: string | null;
    excludePromptId?: string | null;
  } = {}
): SelectedPair | null {
  const { sessionId, categoria, excludePromptId } = options;

  const globalPairCounts = new Map<string, number>();
  const globalModelPairCounts = new Map<string, number>();
  const sessionSeen = new Set<string>();

  for (const v of votes) {
    const pk = pairKey(v.prompt_id, v.modelo_a, v.modelo_b);
    globalPairCounts.set(pk, (globalPairCounts.get(pk) ?? 0) + 1);
    const [lo, hi] =
      v.modelo_a < v.modelo_b
        ? [v.modelo_a, v.modelo_b]
        : [v.modelo_b, v.modelo_a];
    const mk = `${lo}::${hi}`;
    globalModelPairCounts.set(mk, (globalModelPairCounts.get(mk) ?? 0) + 1);
    if (sessionId && v.session_id === sessionId) {
      sessionSeen.add(pk);
    }
  }

  const candidates: Array<{
    prompt: ArenaPrompt;
    m1: string;
    m2: string;
    key: string;
    pairCount: number;
    modelPairCount: number;
    seenInSession: boolean;
    samePrompt: boolean;
  }> = [];

  for (const prompt of corpus.prompts) {
    if (categoria && categoria !== "todos" && prompt.categoria !== categoria) {
      continue;
    }
    const respMap = corpus.respuestas[prompt.id];
    if (!respMap) continue;
    const modelIds = Object.keys(respMap).filter(
      (id) => Boolean(respMap[id]?.texto?.trim())
    );
    if (modelIds.length < 2) continue;

    for (let i = 0; i < modelIds.length; i++) {
      for (let j = i + 1; j < modelIds.length; j++) {
        const m1 = modelIds[i];
        const m2 = modelIds[j];
        const pk = pairKey(prompt.id, m1, m2);
        const [lo, hi] = m1 < m2 ? [m1, m2] : [m2, m1];
        const mk = `${lo}::${hi}`;
        candidates.push({
          prompt,
          m1,
          m2,
          key: pk,
          pairCount: globalPairCounts.get(pk) ?? 0,
          modelPairCount: globalModelPairCounts.get(mk) ?? 0,
          seenInSession: sessionSeen.has(pk),
          samePrompt: Boolean(excludePromptId && prompt.id === excludePromptId),
        });
      }
    }
  }

  if (candidates.length === 0) return null;

  // Prefer unseen in session; if all seen, allow repeats cleanly.
  const unseen = candidates.filter((c) => !c.seenInSession);
  const poolStep1 = unseen.length > 0 ? unseen : candidates;

  // Avoid showing the same prompt twice in a row whenever possible.
  const differentPrompt = poolStep1.filter((c) => !c.samePrompt);
  const poolStep2 = differentPrompt.length > 0 ? differentPrompt : poolStep1;

  // Prioritize globally least-voted prompt+model pairs, breaking ties by least-voted model pair.
  poolStep2.sort((a, b) => {
    if (a.pairCount !== b.pairCount) return a.pairCount - b.pairCount;
    return a.modelPairCount - b.modelPairCount;
  });

  const minPairCount = poolStep2[0].pairCount;
  const minModelCount = poolStep2[0].modelPairCount;

  // Take from the top bucket of least-voted pairs to keep variety high.
  const topBucket = poolStep2.filter(
    (c) => c.pairCount === minPairCount && c.modelPairCount <= minModelCount + 1
  );
  const picked = topBucket[crypto.randomInt(topBucket.length)];

  // Randomize left/right side strictly on every draw.
  const swap = crypto.randomInt(2) === 1;
  return {
    prompt: picked.prompt,
    modeloA: swap ? picked.m2 : picked.m1,
    modeloB: swap ? picked.m1 : picked.m2,
    totalPairs: candidates.length,
  };
}
