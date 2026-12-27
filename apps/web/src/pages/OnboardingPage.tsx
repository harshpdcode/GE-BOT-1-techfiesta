import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Bot, CheckCircle2, Droplets, LocateFixed, MapPin, Sprout, User, Volume2 } from "lucide-react";
import { useAppPrefs } from "../AppContext";
import { api, CropItem } from "../lib/api";
import { Button, Card } from "../components/ui/Primitives";
import { FarmMapEditor } from "../components/map/FarmMapEditor";
import { SUPPORTED_LANGUAGES } from "../i18n";
import { PageSkeleton } from "../components/ui/PageSkeleton";

export function OnboardingPage() {
  const { t, i18n } = useTranslation();
  const nav = useNavigate();
  const { user, refreshUser, setActiveFarmId } = useAppPrefs();

  const [step, setStep] = useState(1);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [crops, setCrops] = useState<CropItem[]>([]);
  const [loadingPage, setLoadingPage] = useState(true);

  // Step 1
  const [name, setName] = useState(user?.name || "");
  const [language, setLanguage] = useState(user?.language || i18n.language || "en");
  const [altContact, setAltContact] = useState("");

  // Step 2 (LGD Tree)
  const [lgdTree, setLgdTree] = useState<any[]>([]);
  const [stateName, setStateName] = useState("Maharashtra");
  const [districtName, setDistrictName] = useState("Pune");
  const [talukaName, setTalukaName] = useState("Junnar");
  const [villageName, setVillageName] = useState("Narayangaon");
  const [gpsCenter, setGpsCenter] = useState<[number, number]>([19.1204, 73.9749]);

  // Step 3 (Farm Basics)
  const [farmName, setFarmName] = useState("My Primary Farm");
  const [landArea, setLandArea] = useState("2.5");
  const [landUnit, setLandUnit] = useState<"acres" | "hectares" | "guntha">("acres");
  const [landType, setLandType] = useState("irrigated");
  const [waterSource, setWaterSource] = useState("borewell");
  const [irrigationMethod, setIrrigationMethod] = useState("drip");
  const [soilType, setSoilType] = useState("black_cotton");
  const [practice, setPractice] = useState("organic");

  // Step 4 (Crops + Optional SHC)
  const [currentCrop, setCurrentCrop] = useState("tomato");
  const [previousCrop, setPreviousCrop] = useState("soybean");
  const [sowingDate, setSowingDate] = useState("");
  const [hasShc, setHasShc] = useState(false);
  const [shcPh, setShcPh] = useState("6.8");
  const [shcN, setShcN] = useState("240");
  const [shcP, setShcP] = useState("14");
  const [shcK, setShcK] = useState("220");
  const [shcOc, setShcOc] = useState("0.55");

  // Step 5 (Map boundary)
  const [boundaryGeojson, setBoundaryGeojson] = useState<any>(null);

  // Step 6 (Robot)
  const [robotChoice, setRobotChoice] = useState<"own" | "request" | "skip">("skip");

  useEffect(() => {
    let current = true;
    Promise.allSettled([api.crops(language), api.onboardingLgd(), api.getOnboarding()]).then(([cropResult, lgdResult, onboardingResult]) => {
      if (!current) return;
      if (cropResult.status === "fulfilled") setCrops(cropResult.value.crops || []);
      if (lgdResult.status === "fulfilled") setLgdTree(lgdResult.value.states || []);
      if (onboardingResult.status !== "fulfilled") return;
      const res = onboardingResult.value;
      if (res.user) {
        setName(res.user.name || "");
        setLanguage(res.user.language || "en");
      }
      const st = res.user?.onboarding_status || "step_1";
      if (st.startsWith("step_")) {
        const n = Number(st.replace("step_", ""));
        if (n >= 1 && n <= 6) setStep(n);
      }
      if (res.farm) {
        setFarmName(res.farm.name || farmName);
        if (res.farm.state) setStateName(res.farm.state);
        if (res.farm.district) setDistrictName(res.farm.district);
        if (res.farm.taluka) setTalukaName(res.farm.taluka);
        if (res.farm.village) setVillageName(res.farm.village);
        if (res.farm.centroid_lat && res.farm.centroid_lon) {
          setGpsCenter([res.farm.centroid_lat, res.farm.centroid_lon]);
        }
        if (res.farm.boundary_geojson) {
          setBoundaryGeojson(res.farm.boundary_geojson);
        }
      }
    }).finally(() => { if (current) setLoadingPage(false); });
    return () => { current = false; };
  }, [language]);

  if (loadingPage) return <PageSkeleton kind="onboarding" />;

  const stateObj = lgdTree.find((s) => s.name === stateName) || lgdTree[0];
  const distList = stateObj?.districts || [];
  const distObj = distList.find((d: any) => d.name === districtName) || distList[0];
  const talukaList = distObj?.talukas || [];
  const talukaObj = talukaList.find((tk: any) => tk.name === talukaName) || talukaList[0];
  const villageList = talukaObj?.villages || [];
  const villageObj = villageList.find((v: any) => v.name === villageName) || villageList[0];

  const speakStep = () => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const titles = [
      t("onboarding.step1"),
      t("onboarding.step2"),
      t("onboarding.step3"),
      t("onboarding.step4"),
      t("onboarding.step5"),
      t("onboarding.step6"),
    ];
    const u = new SpeechSynthesisUtterance(`${t("onboarding.title")}. ${titles[step - 1]}`);
    u.lang = language === "en" ? "en-IN" : `${language}-IN`;
    window.speechSynthesis.speak(u);
  };

  const useBrowserGps = () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition((pos) => {
      setGpsCenter([pos.coords.latitude, pos.coords.longitude]);
    });
  };

  const saveAndNext = async (explicitBoundary?: any) => {
    setError("");
    setSaving(true);
    try {
      let payload: any = {};
      if (step === 1) {
        payload = { name, language, village: villageName || undefined, alternate_contact: altContact || undefined };
        i18n.changeLanguage(language);
        localStorage.setItem("kr_lang", language);
      } else if (step === 2) {
        payload = {
          state: stateObj?.name || stateName,
          district: distObj?.name || districtName,
          taluka: talukaObj?.name || talukaName,
          village: villageObj?.name || villageName,
          state_lgd: stateObj?.state_lgd || "",
          district_lgd: distObj?.district_lgd || "",
          taluka_lgd: talukaObj?.taluka_lgd || "",
          village_lgd: villageObj?.village_lgd || "",
          lat: gpsCenter[0] || villageObj?.lat,
          lon: gpsCenter[1] || villageObj?.lon,
        };
      } else if (step === 3) {
        const unitMap: Record<string, string> = { acres: "acre", hectares: "hectare", guntha: "guntha" };
        payload = {
          farm_name: farmName,
          declared_area: Number(landArea) || 1,
          area_unit: unitMap[landUnit] || "acre",
          land_type: landType,
          water_source: waterSource,
          irrigation_method: irrigationMethod,
          soil_type: soilType,
          practice,
        };
      } else if (step === 4) {
        payload = {
          current_crop_id: currentCrop,
          previous_crop_id: previousCrop || null,
          sowing_date: sowingDate || null,
          has_soil_health_card: hasShc,
          sample_date: hasShc ? new Date().toISOString().slice(0, 10) : null,
          ph: hasShc ? Number(shcPh) : null,
          n_kg_ha: hasShc ? Number(shcN) : null,
          p_kg_ha: hasShc ? Number(shcP) : null,
          k_kg_ha: hasShc ? Number(shcK) : null,
          oc_pct: hasShc ? Number(shcOc) : null,
        };
      } else if (step === 5) {
        const b = explicitBoundary || boundaryGeojson;
        if (!b) {
          setError("Please draw your farm corner lines on the map first, or skip to draw later.");
          setSaving(false);
          return;
        }
        payload = { boundary_geojson: b, default_plot_name: "Plot 1" };
      } else if (step === 6) {
        payload = {
          mode: robotChoice === "skip" ? "skip" : "request_visit",
          notes: robotChoice === "own" ? "Farmer already has a robot and requests secure account and farm assignment." : "Farmer requests a robot visit and assignment.",
        };
      }

      const res = await api.saveOnboardingStep(step, payload);
      if (res.farm_id) setActiveFarmId(res.farm_id);
      if (step < 6) {
        setStep(step + 1);
      } else {
        await refreshUser();
        nav("/");
      }
    } catch (e: any) {
      setError(e.message || "Could not save step");
    } finally {
      setSaving(false);
    }
  };

  const stepMeta = [
    { id: 1, title: t("onboarding.step1"), icon: <User className="w-4 h-4" /> },
    { id: 2, title: t("onboarding.step2"), icon: <MapPin className="w-4 h-4" /> },
    { id: 3, title: t("onboarding.step3"), icon: <Droplets className="w-4 h-4" /> },
    { id: 4, title: t("onboarding.step4"), icon: <Sprout className="w-4 h-4" /> },
    { id: 5, title: t("onboarding.step5"), icon: <MapPin className="w-4 h-4" /> },
    { id: 6, title: t("onboarding.step6"), icon: <Bot className="w-4 h-4" /> },
  ];

  return (
    <div className="max-w-4xl mx-auto py-4 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-accent">
            {t("onboarding.step_label", { step })}
          </span>
          <h1 className="text-2xl font-bold text-ink">{t("onboarding.title")}</h1>
        </div>
        <Button variant="secondary" onClick={speakStep} className="text-sm py-2 min-h-[42px]">
          <Volume2 className="w-4 h-4" />
          {t("result.listen")}
        </Button>
      </div>

      {/* Step Bar */}
      <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">
        {stepMeta.map((s) => (
          <button
            key={s.id}
            type="button"
            onClick={() => s.id <= step && setStep(s.id)}
            className={`p-2.5 rounded-xl border text-left text-xs font-semibold flex items-center gap-1.5 min-h-[44px] ${
              s.id === step
                ? "border-accent bg-accent-soft text-accent-deep"
                : s.id < step
                ? "border-accent/30 bg-surface text-ink"
                : "border-borderline bg-canvas text-muted"
            }`}
          >
            {s.id < step ? <CheckCircle2 className="w-4 h-4 text-accent shrink-0" /> : s.icon}
            <span className="truncate">{s.title}</span>
          </button>
        ))}
      </div>

      <Card className="space-y-4">
        {step === 1 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("auth.full_name")}</label>
              <input value={name} onChange={(e) => setName(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas" />
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("settings.language")}</label>
              <select value={language} onChange={(e) => setLanguage(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas">
                {SUPPORTED_LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.nativeName} ({l.englishName})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">Alternate Contact (optional)</label>
              <input value={altContact} onChange={(e) => setAltContact(e.target.value)} placeholder="Family / FPO number" className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas" />
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm text-muted">Select your official Local Government Directory (LGD) location or tap GPS.</p>
              <Button variant="secondary" onClick={useBrowserGps} className="text-xs py-2 min-h-[40px]">
                <LocateFixed className="w-4 h-4 text-accent" />
                {t("onboarding.use_gps")}
              </Button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-bold uppercase text-muted">{t("onboarding.state")}</label>
                <select
                  value={stateObj?.name || stateName}
                  onChange={(e) => {
                    const sName = e.target.value;
                    setStateName(sName);
                    const st = lgdTree.find((x) => x.name === sName);
                    if (st?.districts?.[0]) {
                      setDistrictName(st.districts[0].name);
                      if (st.districts[0].talukas?.[0]) {
                        setTalukaName(st.districts[0].talukas[0].name);
                        if (st.districts[0].talukas[0].villages?.[0]) {
                          const v0 = st.districts[0].talukas[0].villages[0];
                          setVillageName(v0.name);
                          setGpsCenter([v0.lat, v0.lon]);
                        }
                      }
                    }
                  }}
                  className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas"
                >
                  {lgdTree.map((s) => <option key={s.name} value={s.name}>{s.name}</option>)}
                </select>
              </div>
              <div>
                <label className="text-xs font-bold uppercase text-muted">{t("onboarding.district")}</label>
                <select
                  value={distObj?.name || districtName}
                  onChange={(e) => {
                    const dName = e.target.value;
                    setDistrictName(dName);
                    const dt = distList.find((x: any) => x.name === dName);
                    if (dt?.talukas?.[0]) {
                      setTalukaName(dt.talukas[0].name);
                      if (dt.talukas[0].villages?.[0]) {
                        const v0 = dt.talukas[0].villages[0];
                        setVillageName(v0.name);
                        setGpsCenter([v0.lat, v0.lon]);
                      }
                    }
                  }}
                  className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas"
                >
                  {distList.map((d: any) => <option key={d.name} value={d.name}>{d.name}</option>)}
                </select>
              </div>
              <div>
                <label className="text-xs font-bold uppercase text-muted">{t("onboarding.taluka")}</label>
                <select
                  value={talukaObj?.name || talukaName}
                  onChange={(e) => {
                    const tkName = e.target.value;
                    setTalukaName(tkName);
                    const tk = talukaList.find((x: any) => x.name === tkName);
                    if (tk?.villages?.[0]) {
                      setVillageName(tk.villages[0].name);
                      setGpsCenter([tk.villages[0].lat, tk.villages[0].lon]);
                    }
                  }}
                  className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas"
                >
                  {talukaList.map((tk: any) => <option key={tk.name} value={tk.name}>{tk.name}</option>)}
                </select>
              </div>
              <div>
                <label className="text-xs font-bold uppercase text-muted">{t("onboarding.village")}</label>
                <select
                  value={villageObj?.name || villageName}
                  onChange={(e) => {
                    setVillageName(e.target.value);
                    const v = villageList.find((item: any) => item.name === e.target.value);
                    if (v) setGpsCenter([v.lat, v.lon]);
                  }}
                  className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas"
                >
                  {villageList.map((v: any) => <option key={v.village_lgd} value={v.name}>{v.name}</option>)}
                </select>
              </div>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("onboarding.farm_name")}</label>
              <input value={farmName} onChange={(e) => setFarmName(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas" />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="text-xs font-bold uppercase text-muted">{t("onboarding.land_area")}</label>
                <input type="number" step="0.1" value={landArea} onChange={(e) => setLandArea(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas" />
              </div>
              <div>
                <label className="text-xs font-bold uppercase text-muted">Unit</label>
                <select value={landUnit} onChange={(e) => setLandUnit(e.target.value as any)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas">
                  <option value="acres">{t("map.acres")}</option>
                  <option value="hectares">{t("map.hectares")}</option>
                  <option value="guntha">{t("map.guntha")}</option>
                </select>
              </div>
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("onboarding.land_type")}</label>
              <select value={landType} onChange={(e) => setLandType(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas">
                <option value="irrigated">Irrigated</option>
                <option value="rainfed">Rainfed</option>
                <option value="mixed">Mixed</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("onboarding.water_source")}</label>
              <select value={waterSource} onChange={(e) => setWaterSource(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas">
                <option value="borewell">Borewell</option>
                <option value="canal">Canal</option>
                <option value="farm_pond">Farm Pond</option>
                <option value="river">River</option>
                <option value="rain">Rainfed Only</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("onboarding.irrigation")}</label>
              <select value={irrigationMethod} onChange={(e) => setIrrigationMethod(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas">
                <option value="drip">Drip</option>
                <option value="sprinkler">Sprinkler</option>
                <option value="flood">Flood / Furrow</option>
                <option value="none">None</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("onboarding.soil_type")}</label>
              <select value={soilType} onChange={(e) => setSoilType(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas">
                <option value="black_cotton">Black Cotton (Vertisol)</option>
                <option value="alluvial">Alluvial</option>
                <option value="red">Red Soil</option>
                <option value="sandy">Sandy</option>
                <option value="loamy">Loamy</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-bold uppercase text-muted">{t("onboarding.practice")}</label>
              <select value={practice} onChange={(e) => setPractice(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas">
                <option value="organic">Organic</option>
                <option value="conventional">Conventional</option>
                <option value="mixed">Integrated / Mixed</option>
              </select>
            </div>
          </div>
        )}

        {step === 4 && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="text-xs font-bold uppercase text-muted">Current Crop</label>
                <select value={currentCrop} onChange={(e) => setCurrentCrop(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas">
                  {crops.map((c) => <option key={c.crop_id} value={c.crop_id}>{c.display_name}</option>)}
                </select>
              </div>
              <div>
                <label className="text-xs font-bold uppercase text-muted">Previous Season Crop</label>
                <select value={previousCrop} onChange={(e) => setPreviousCrop(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas">
                  {crops.map((c) => <option key={c.crop_id} value={c.crop_id}>{c.display_name}</option>)}
                </select>
              </div>
              <div>
                <label className="text-xs font-bold uppercase text-muted">Sowing Date</label>
                <input type="date" value={sowingDate} onChange={(e) => setSowingDate(e.target.value)} className="w-full mt-1 px-3 py-2.5 rounded-xl border border-borderline bg-canvas" />
              </div>
            </div>

            <label className="inline-flex items-center gap-2 cursor-pointer text-sm font-semibold">
              <input type="checkbox" checked={hasShc} onChange={(e) => setHasShc(e.target.checked)} className="w-4 h-4 min-h-0 accent-accent" />
              <span>I have my Government Soil Health Card numbers (optional — you can add later)</span>
            </label>

            {hasShc && (
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 bg-canvas p-3 rounded-xl border border-borderline">
                <div><label className="text-[11px] font-bold text-muted">pH</label><input type="number" step="0.1" value={shcPh} onChange={(e) => setShcPh(e.target.value)} className="w-full mt-1 px-2 py-1.5 rounded-lg border border-borderline bg-surface" /></div>
                <div><label className="text-[11px] font-bold text-muted">OC %</label><input type="number" step="0.05" value={shcOc} onChange={(e) => setShcOc(e.target.value)} className="w-full mt-1 px-2 py-1.5 rounded-lg border border-borderline bg-surface" /></div>
                <div><label className="text-[11px] font-bold text-muted">N (kg/ha)</label><input type="number" value={shcN} onChange={(e) => setShcN(e.target.value)} className="w-full mt-1 px-2 py-1.5 rounded-lg border border-borderline bg-surface" /></div>
                <div><label className="text-[11px] font-bold text-muted">P (kg/ha)</label><input type="number" value={shcP} onChange={(e) => setShcP(e.target.value)} className="w-full mt-1 px-2 py-1.5 rounded-lg border border-borderline bg-surface" /></div>
                <div><label className="text-[11px] font-bold text-muted">K (kg/ha)</label><input type="number" value={shcK} onChange={(e) => setShcK(e.target.value)} className="w-full mt-1 px-2 py-1.5 rounded-lg border border-borderline bg-surface" /></div>
              </div>
            )}
          </div>
        )}

        {step === 5 && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm text-muted">
                Draw your field boundary corners on the satellite map at <strong>{villageObj?.name || districtName}</strong>, then click <strong>{t("map.save_boundary")}</strong>.
              </p>
              <Button variant="ghost" onClick={() => setStep(6)} className="text-xs">
                Skip drawing for now (no boundary created) →
              </Button>
            </div>
            <FarmMapEditor
              mode="draw"
              initialCenter={gpsCenter}
              onCoordinatesChange={(lat, lon) => setGpsCenter([lat, lon])}
              crops={crops}
              onSaveBoundary={async (gj) => {
                setBoundaryGeojson(gj);
                await saveAndNext(gj);
              }}
              heightClass="h-[360px]"
            />
          </div>
        )}

        {step === 6 && (
          <div className="space-y-3">
            <label className={`flex items-start gap-3 p-3.5 rounded-2xl border cursor-pointer ${robotChoice === "own" ? "border-accent bg-accent-soft/50" : "border-borderline"}`}>
              <input type="radio" name="robotChoice" checked={robotChoice === "own"} onChange={() => setRobotChoice("own")} className="w-4 h-4 min-h-0 mt-1 accent-accent" />
              <div className="flex-1 space-y-2">
                <div className="font-bold text-ink">{t("onboarding.robot_own")}</div>
                {robotChoice === "own" && <p className="text-xs text-muted">The administrator will securely assign the registered robot to your farm. You do not need to enter a serial number or code.</p>}
              </div>
            </label>
            <label className={`flex items-start gap-3 p-3.5 rounded-2xl border cursor-pointer ${robotChoice === "request" ? "border-accent bg-accent-soft/50" : "border-borderline"}`}>
              <input type="radio" name="robotChoice" checked={robotChoice === "request"} onChange={() => setRobotChoice("request")} className="w-4 h-4 min-h-0 mt-1 accent-accent" />
              <div>
                <div className="font-bold text-ink">{t("onboarding.robot_request")}</div>
                <div className="text-xs text-muted">Sends a robot visit and assignment request to GE-BOT-1 operators in your district.</div>
              </div>
            </label>
            <label className={`flex items-start gap-3 p-3.5 rounded-2xl border cursor-pointer ${robotChoice === "skip" ? "border-accent bg-accent-soft/50" : "border-borderline"}`}>
              <input type="radio" name="robotChoice" checked={robotChoice === "skip"} onChange={() => setRobotChoice("skip")} className="w-4 h-4 min-h-0 mt-1 accent-accent" />
              <div className="font-bold text-ink">{t("onboarding.robot_skip")}</div>
            </label>
          </div>
        )}

        {error && (
          <div className="rounded-xl bg-red-50 border border-status-red/30 p-3 text-sm text-red-900 font-medium">
            {error}
          </div>
        )}

        <div className="flex items-center justify-between pt-3 border-t border-borderline">
          <Button variant="secondary" disabled={step <= 1 || saving} onClick={() => setStep(Math.max(1, step - 1))}>
            {t("onboarding.back")}
          </Button>
          {step !== 5 && (
            <Button onClick={() => saveAndNext()} disabled={saving}>
              {saving ? "Saving..." : step === 6 ? t("onboarding.finish") : t("onboarding.next")}
            </Button>
          )}
        </div>
      </Card>
    </div>
  );
}
