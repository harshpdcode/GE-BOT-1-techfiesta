import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { MapPin, Plus } from "lucide-react";
import { api, CropItem, FieldItem } from "../lib/api";
import { useAppPrefs } from "../AppContext";
import { Button, Card, StatusPill } from "../components/ui/Primitives";

export function FieldsPage() {
  const { t } = useTranslation();
  const { includeSimulated, lang } = useAppPrefs();
  const [fields, setFields] = useState<FieldItem[]>([]);
  const [crops, setCrops] = useState<CropItem[]>([]);
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ name: "", crop_id: "tomato", stage: "vegetative", district: "Pune", state: "Maharashtra", lat: 18.5204, lon: 73.8567 });

  const load = () => {
    api.fields(includeSimulated).then((r) => setFields(r.fields)).catch(() => {});
  };

  useEffect(() => {
    load();
    api.crops(lang).then((r) => setCrops(r.crops)).catch(() => {});
  }, [includeSimulated, lang]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) return;
    await api.createField({ ...form, simulated: false });
    setShowAdd(false);
    setForm({ ...form, name: "" });
    load();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-ink">{t("nav.fields")}</h1>
        <Button onClick={() => setShowAdd((s) => !s)}>
          <Plus className="w-5 h-5" /> Add Field
        </Button>
      </div>

      {showAdd && (
        <Card>
          <form onSubmit={handleAdd} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              required
              placeholder="Field name (e.g. Narayangaon Plot 1)"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-ink"
            />
            <select
              value={form.crop_id}
              onChange={(e) => setForm({ ...form, crop_id: e.target.value })}
              className="rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-ink"
            >
              {crops.map((c) => (
                <option key={c.crop_id} value={c.crop_id}>{c.display_name}</option>
              ))}
            </select>
            <select
              value={form.state}
              onChange={(e) =>
                setForm({
                  ...form,
                  state: e.target.value,
                  district: e.target.value === "Gujarat" ? "Anand" : "Pune",
                  lat: e.target.value === "Gujarat" ? 22.5645 : 18.5204,
                  lon: e.target.value === "Gujarat" ? 72.9289 : 73.8567,
                })
              }
              className="rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-ink"
            >
              <option value="Maharashtra">Maharashtra</option>
              <option value="Gujarat">Gujarat</option>
            </select>
            <input
              placeholder="District"
              value={form.district}
              onChange={(e) => setForm({ ...form, district: e.target.value })}
              className="rounded-[12px] border border-borderline bg-canvas px-3 py-2 text-ink"
            />
            <Button type="submit" className="sm:col-span-2">Save Field</Button>
          </form>
        </Card>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {fields.map((f) => (
          <Link key={f.id} to={`/fields/${f.id}`}>
            <Card className="h-full hover:border-accent/60 transition-colors space-y-2">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="font-bold text-ink">{f.name}</h3>
                  <p className="text-sm text-muted flex items-center gap-1">
                    <MapPin className="w-4 h-4" /> {f.village_or_block ? `${f.village_or_block}, ` : ""}{f.district}, {f.state}
                  </p>
                </div>
                <StatusPill tone={f.risk_level} label={f.risk_level.toUpperCase()} />
              </div>
              <div className="flex items-center justify-between text-sm pt-2 border-t border-borderline/60">
                <span>Crop: <strong className="capitalize">{f.crop_id}</strong> ({f.stage})</span>
                {f.simulated && <span className="text-xs px-2 py-0.5 rounded bg-amber-100 text-amber-900 font-semibold">SIMULATED</span>}
              </div>
            </Card>
          </Link>
        ))}
      </div>
    </div>
  );
}
