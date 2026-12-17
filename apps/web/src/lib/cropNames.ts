import localNames from "../../../../knowledge/local_names_11.json";

const CROPS_MAP: Record<string, Record<string, string>> = (localNames as any).crops || {};

export function getLocalCropName(cropId: string | null | undefined, lang: string): string {
  if (!cropId) return "";
  const entry = CROPS_MAP[cropId.toLowerCase()];
  if (!entry) return cropId;
  return entry[lang] || entry["en"] || cropId;
}
