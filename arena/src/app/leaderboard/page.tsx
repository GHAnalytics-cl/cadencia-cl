import { LeaderboardView } from "@/components/LeaderboardView";
import { loadCorpusSnapshot } from "@/lib/corpus-loader";
import { buildLiveLeaderboard } from "@/lib/live-leaderboard";

export const dynamic = "force-dynamic";

export default async function LeaderboardPage() {
  const [liveData, corpus] = await Promise.all([
    buildLiveLeaderboard(),
    Promise.resolve(loadCorpusSnapshot()),
  ]);

  return (
    <LeaderboardView
      initialData={liveData}
      prompts={corpus.prompts}
      corpusModels={corpus.modeloLista}
      respuestas={corpus.respuestas}
    />
  );
}
