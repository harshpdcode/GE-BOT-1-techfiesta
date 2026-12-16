import { ActionCard, Button, Card, Gauge, MetricTile, SourceChip, StatusPill } from "../components/ui/Primitives";
import { LanguagePicker } from "../components/ui/LanguagePicker";
import { CameraGuide } from "../components/ui/CameraGuide";
import { ShieldAlert, Sprout } from "lucide-react";

export function DesignPage() {
  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <h1 className="text-3xl font-bold text-ink">GE-BOT-1 Design System (/design)</h1>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
        <MetricTile
          accent="green"
          label="SCANS VERIFIED"
          value="40 Plots"
          leftSub="Healthy Zone"
          rightSub="Pune & Gujarat"
          icon={<Sprout className="w-5 h-5" />}
        />
        <MetricTile
          accent="red"
          label="OUTBREAK RISK"
          value="Danger Zone"
          leftSub="Narayangaon Cluster"
          rightSub="Active Monitor"
          icon={<ShieldAlert className="w-5 h-5" />}
        />
      </div>

      <Card className="space-y-3">
        <h2 className="font-bold text-ink">Color Tokens &amp; Buttons (min 48px touch target)</h2>
        <div className="flex flex-wrap gap-3">
          <Button>Primary Action (#2F7D5B)</Button>
          <Button variant="secondary">Secondary Paper</Button>
          <Button variant="danger">High Risk Alert</Button>
          <Button variant="ghost">Ghost Action</Button>
        </div>
      </Card>

      <Card className="space-y-3">
        <h2 className="font-bold text-ink">Status Pills (Icon + Label)</h2>
        <div className="flex flex-wrap gap-2">
          <StatusPill tone="healthy" label="Healthy" />
          <StatusPill tone="watch" label="Possible / Watch" />
          <StatusPill tone="high" label="High Risk" />
          <StatusPill tone="info" label="Healthy at Weather Risk" />
          <StatusPill tone="uncertain" label="Uncertain (Escalated)" />
        </div>
      </Card>

      <Card className="space-y-4">
        <h2 className="font-bold text-ink">Severity Gauge &amp; Source Chip</h2>
        <Gauge valuePct={28} label="Moderate lesion coverage" sublabel="estimate from this photo" />
        <SourceChip tier="A" sourceName="CIB&RC MUP Fungicides (Sep 2026)" sourceUrl="https://ppqs.gov.in/" retrievedAt="2026-12-16" />
      </Card>

      <ActionCard
        index={1}
        item={{
          threat_id: "tomato_early_blight",
          crop_id: "tomato",
          type: "cultural",
          active_ingredient_or_practice: "Crop debris removal and non-solanaceous crop rotation",
          formulation: "Field sanitation",
          dose: "Remove and destroy infected lower leaves",
          water_volume: "N/A",
          waiting_period_days: "0",
          application_notes: "Start sanitation immediately on first concentric spots.",
          safety_notes: "Wear gloves when handling infected foliage.",
          evidence_tier: "A",
          source_name: "TNAU Agritech Portal",
          source_url: "https://agritech.tnau.ac.in/crop_protection/tomato_diseases_2.html",
          source_type: "university_pop",
          retrieved_at: "2026-12-16",
          status: "verified",
        }}
      />

      <Card className="space-y-3">
        <h2 className="font-bold text-ink">Language Picker</h2>
        <LanguagePicker />
      </Card>

      <Card className="space-y-3">
        <h2 className="font-bold text-ink">Guided Camera</h2>
        <CameraGuide onPhotoReady={() => {}} />
      </Card>
    </div>
  );
}
