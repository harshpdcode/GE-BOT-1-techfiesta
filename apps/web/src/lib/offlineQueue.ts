import { openDB } from "idb";
import { api, ScanResult } from "./api";

export interface QueuedScan {
  id?: number;
  createdAt: string;
  imageBlob: Blob;
  filename: string;
  cropId: string;
  stage: string;
  fieldId?: string;
  language: string;
  symptomAnswers: Record<string, boolean>;
  exifConsent: boolean;
}

const DB_NAME = "khetraksha-offline";
const STORE_NAME = "scan_queue";

async function getDb() {
  return openDB(DB_NAME, 1, {
    upgrade(db) {
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: "id", autoIncrement: true });
      }
    },
  });
}

export async function enqueueOfflineScan(item: Omit<QueuedScan, "id" | "createdAt">): Promise<number> {
  const db = await getDb();
  return (await db.add(STORE_NAME, { ...item, createdAt: new Date().toISOString() })) as number;
}

export async function listQueuedScans(): Promise<QueuedScan[]> {
  const db = await getDb();
  return db.getAll(STORE_NAME);
}

export async function syncQueuedScans(): Promise<{ synced: ScanResult[]; remaining: number }> {
  const db = await getDb();
  const items = await db.getAll(STORE_NAME);
  const synced: ScanResult[] = [];

  for (const item of items) {
    const fd = new FormData();
    fd.append("image", item.imageBlob, item.filename || "leaf.jpg");
    if (item.cropId) fd.append("crop_id", item.cropId);
    fd.append("stage", item.stage);
    if (item.fieldId) fd.append("field_id", item.fieldId);
    fd.append("language", item.language);
    fd.append("symptom_answers", JSON.stringify(item.symptomAnswers || {}));
    fd.append("exif_consent", String(Boolean(item.exifConsent)));
    try {
      const res = await api.scan(fd);
      synced.push(res);
      if (item.id !== undefined) await db.delete(STORE_NAME, item.id);
    } catch {
      break;
    }
  }
  const remaining = (await db.getAll(STORE_NAME)).length;
  return { synced, remaining };
}
