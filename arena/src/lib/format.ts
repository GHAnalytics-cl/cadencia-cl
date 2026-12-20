import type { League } from "./types";

const GENRE_LABELS: Record<string, string> = {
  columna: "Columna",
  noticia: "Noticia",
  editorial: "Editorial",
  reportaje: "Reportaje",
  reescritura: "Reescritura",
  correo: "Correo",
  chat: "Chat",
  minuta: "Minuta",
  comunicado: "Comunicado",
  linkedin: "LinkedIn",
  formato: "Formato JSON",
};

const SOURCE_LABELS: Record<string, string> = {
  latercera: "La Tercera",
  ciper: "CIPER Chile",
  elmostrador: "El Mostrador",
  biobiochile: "BioBioChile",
  cooperativa: "Cooperativa",
  diarioantofagasta: "Diario Antofagasta",
  elciudadano: "El Ciudadano",
  interferencia: "Interferencia",
  theclinic: "The Clinic",
  eldinamo: "El Dínamo",
  eldesconcierto: "El Desconcierto",
  radio_uchile: "Radio U. de Chile",
  radiouchile: "Radio U. de Chile",
  emol: "Emol",
  df: "Diario Financiero",
  lasegunda: "La Segunda",
  pulso: "Pulso",
  pauta: "Radio Pauta",
  exante: "Ex-Ante",
  cnnchile: "CNN Chile",
  t13: "T13",
  meganoticias: "Meganoticias",
  adnradio: "ADN Radio",
  elmercurio: "El Mercurio",
  lanacion: "La Nación",
  laizquierdadiario: "La Izquierda Diario",
};

export const CANONICAL_CATEGORIES = [
  "columna",
  "noticia",
  "editorial",
  "reportaje",
  "reescritura",
  "correo",
  "chat",
  "minuta",
  "comunicado",
  "linkedin",
  "formato",
] as const;

export function formatGenre(slug: string): string {
  return (
    GENRE_LABELS[slug.toLowerCase()] ??
    slug.charAt(0).toUpperCase() + slug.slice(1)
  );
}

export function formatMediaSource(slug: string | null | undefined): string {
  if (!slug) return "Prensa chilena";
  const key = slug.toLowerCase().trim();
  if (SOURCE_LABELS[key]) return SOURCE_LABELS[key];
  return slug
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (m) => m.toUpperCase());
}

export function formatLeague(liga: League): string {
  return liga === "frontier" ? "Frontier" : "Local Apple Silicon";
}

export function formatNum(
  value: number | null | undefined,
  decimals = 1
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toFixed(decimals).replace(".", ",");
}

export function formatPct(
  value: number | null | undefined,
  decimals = 1
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value.toFixed(decimals).replace(".", ",")}%`;
}

export function countWords(text: string): number {
  const trimmed = text.trim();
  if (!trimmed) return 0;
  return trimmed.split(/\s+/).length;
}
