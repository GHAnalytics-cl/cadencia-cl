"use client";

const SESSION_ID_KEY = "cadencia_arena_session_id";
const SESSION_COUNT_KEY = "cadencia_arena_vote_count";
const SESSION_EVENT = "cadencia-session-vote-updated";

function generateSessionId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `ses-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

export function getOrCreateSessionId(): string {
  if (typeof window === "undefined") return "ssr";
  try {
    const existing = window.localStorage.getItem(SESSION_ID_KEY);
    if (existing) return existing;
    const created = generateSessionId();
    window.localStorage.setItem(SESSION_ID_KEY, created);
    return created;
  } catch {
    return generateSessionId();
  }
}

export function getSessionVoteCount(): number {
  if (typeof window === "undefined") return 0;
  try {
    const raw = window.localStorage.getItem(SESSION_COUNT_KEY);
    const parsed = raw ? Number.parseInt(raw, 10) : 0;
    return Number.isFinite(parsed) && parsed >= 0 ? parsed : 0;
  } catch {
    return 0;
  }
}

export function incrementSessionVoteCount(): number {
  if (typeof window === "undefined") return 0;
  const next = getSessionVoteCount() + 1;
  try {
    window.localStorage.setItem(SESSION_COUNT_KEY, String(next));
    window.dispatchEvent(new CustomEvent(SESSION_EVENT, { detail: next }));
  } catch {
    // Ignore storage quota / private mode failures.
  }
  return next;
}

export function subscribeSessionVoteCount(
  listener: (count: number) => void
): () => void {
  if (typeof window === "undefined") return () => {};
  const onCustom = (event: Event) => {
    const custom = event as CustomEvent<number>;
    if (typeof custom.detail === "number") {
      listener(custom.detail);
    } else {
      listener(getSessionVoteCount());
    }
  };
  const onStorage = (event: StorageEvent) => {
    if (event.key === SESSION_COUNT_KEY) {
      listener(getSessionVoteCount());
    }
  };
  window.addEventListener(SESSION_EVENT, onCustom);
  window.addEventListener("storage", onStorage);
  return () => {
    window.removeEventListener(SESSION_EVENT, onCustom);
    window.removeEventListener("storage", onStorage);
  };
}
