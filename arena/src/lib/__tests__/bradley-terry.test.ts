import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  computeBradleyTerryElo,
  wilsonCI95,
  type BradleyTerryDuel,
} from "../bradley-terry.ts";

describe("Bradley-Terry Elo solver", () => {
  it("preserves strict transitivity A > B > C centered at 1500", () => {
    const duels: BradleyTerryDuel[] = [
      ...Array.from({ length: 12 }, () => ({
        modelA: "A",
        modelB: "B",
        winner: "a" as const,
      })),
      ...Array.from({ length: 12 }, () => ({
        modelA: "B",
        modelB: "C",
        winner: "a" as const,
      })),
      ...Array.from({ length: 10 }, () => ({
        modelA: "A",
        modelB: "C",
        winner: "a" as const,
      })),
    ];

    const ratings = computeBradleyTerryElo(duels, {
      modelIds: ["A", "B", "C", "D"],
      bootstrapSamples: 200,
      seed: 2026,
    });

    const eloA = ratings.get("A")!.elo!;
    const eloB = ratings.get("B")!.elo!;
    const eloC = ratings.get("C")!.elo!;
    const eloD = ratings.get("D")!.elo;

    assert.ok(eloA > eloB, `Expected A (${eloA}) > B (${eloB})`);
    assert.ok(eloB > eloC, `Expected B (${eloB}) > C (${eloC})`);
    assert.equal(eloD, null, "Unplayed model must have null Elo");

    const mean = (eloA + eloB + eloC) / 3;
    assert.ok(
      Math.abs(mean - 1500) < 0.5,
      `Expected mean near 1500, got ${mean}`
    );
  });

  it("is symmetric under swapping A and B and deterministic across runs", () => {
    const duels: BradleyTerryDuel[] = [
      { modelA: "alpha", modelB: "beta", winner: "a" },
      { modelA: "alpha", modelB: "beta", winner: "a" },
      { modelA: "alpha", modelB: "beta", winner: "b" },
      { modelA: "alpha", modelB: "beta", winner: "empate" },
    ];
    const swapped: BradleyTerryDuel[] = duels.map((d) => ({
      modelA: d.modelB,
      modelB: d.modelA,
      winner: d.winner === "a" ? "b" : d.winner === "b" ? "a" : "empate",
    }));

    const r1 = computeBradleyTerryElo(duels, {
      bootstrapSamples: 300,
      seed: 2026,
    });
    const r2 = computeBradleyTerryElo(duels, {
      bootstrapSamples: 300,
      seed: 2026,
    });
    const rSwap = computeBradleyTerryElo(swapped, {
      bootstrapSamples: 300,
      seed: 2026,
    });

    assert.equal(r1.get("alpha")!.elo, r2.get("alpha")!.elo);
    assert.deepEqual(r1.get("alpha")!.ci95, r2.get("alpha")!.ci95);
    assert.equal(r1.get("alpha")!.elo, rSwap.get("alpha")!.elo);
    assert.equal(r1.get("beta")!.elo, rSwap.get("beta")!.elo);
  });

  it("assigns equal 1500 Elo on pure ties", () => {
    const duels: BradleyTerryDuel[] = [
      { modelA: "x", modelB: "y", winner: "empate" },
      { modelA: "x", modelB: "y", winner: "empate" },
      { modelA: "x", modelB: "y", winner: "empate" },
    ];
    const r = computeBradleyTerryElo(duels, { bootstrapSamples: 100 });
    assert.equal(r.get("x")!.elo, 1500);
    assert.equal(r.get("y")!.elo, 1500);
  });

  it("computes valid Wilson 95% CI bounds", () => {
    assert.equal(wilsonCI95(0, 0), null);
    const ci = wilsonCI95(20, 40)!;
    assert.ok(ci[0] > 30 && ci[0] < 40, `Unexpected lower bound ${ci[0]}`);
    assert.ok(ci[1] > 60 && ci[1] < 70, `Unexpected upper bound ${ci[1]}`);
  });
});
