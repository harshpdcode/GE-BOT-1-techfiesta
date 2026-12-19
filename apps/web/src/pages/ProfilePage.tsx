import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { BadgeCheck, Mail, MapPin, Phone, UserRound } from "lucide-react";
import { useAppPrefs } from "../AppContext";
import { api } from "../lib/api";
import { Button, Card } from "../components/ui/Primitives";

export function ProfilePage() {
  const { t } = useTranslation();
  const { user, setUser } = useAppPrefs();
  const [name, setName] = useState(user?.name || "");
  const [email, setEmail] = useState(user?.email || "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    setName(user?.name || "");
    setEmail(user?.email || "");
  }, [user?.id, user?.name, user?.email]);

  const saveProfile = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await api.updateProfile({ name: name.trim(), email: email.trim() || null });
      setUser(result.user);
      setNotice(t("profile.saved"));
    } catch (e: any) {
      setError(e?.message || t("profile.save_error"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold text-ink"><UserRound className="h-6 w-6 text-accent"/>{t("profile.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("profile.subtitle")}</p>
      </div>

      <Card className="space-y-5">
        <div className="flex items-center gap-4 border-b border-borderline pb-4">
          <div className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-accent-soft text-xl font-bold text-accent-deep">{(user?.name || "?").trim().charAt(0).toUpperCase()}</div>
          <div className="min-w-0"><div className="truncate text-lg font-bold text-ink">{user?.name}</div><div className="text-sm capitalize text-muted">{user?.role}{user?.district ? ` · ${user.district}` : ""}</div></div>
          <BadgeCheck className="ml-auto h-5 w-5 shrink-0 text-accent" aria-label={user?.is_active ? t("profile.active") : t("profile.inactive")}/>
        </div>

        <form onSubmit={saveProfile} className="space-y-4">
          <label className="block text-sm font-semibold text-ink">{t("profile.name")}<input required minLength={2} maxLength={120} value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" className="mt-1 w-full rounded-xl border border-borderline bg-canvas px-3 py-2.5 font-normal"/></label>
          <label className="block text-sm font-semibold text-ink">{t("profile.email")}<input type="email" maxLength={160} value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" placeholder={t("profile.email_optional")} className="mt-1 w-full rounded-xl border border-borderline bg-canvas px-3 py-2.5 font-normal"/></label>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-borderline bg-canvas p-3"><div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-muted"><Phone className="h-4 w-4"/>{t("profile.phone")}</div><div className="mt-1 text-sm font-semibold text-ink">{user?.phone || "—"}</div></div>
            <div className="rounded-xl border border-borderline bg-canvas p-3"><div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-muted"><MapPin className="h-4 w-4"/>{t("profile.location")}</div><div className="mt-1 text-sm font-semibold text-ink">{[user?.village, user?.taluka, user?.district, user?.state].filter(Boolean).join(", ") || "—"}</div></div>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={busy || !name.trim()}>{busy ? t("profile.saving") : t("profile.save")}</Button>
            {notice && <span role="status" className="text-sm font-semibold text-accent-deep">{notice}</span>}
            {error && <span role="alert" className="text-sm font-semibold text-status-red">{error}</span>}
          </div>
        </form>
      </Card>
      <p className="flex items-center gap-2 text-xs text-muted"><Mail className="h-4 w-4"/>{t("profile.email_note")}</p>
    </div>
  );
}
