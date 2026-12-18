import React, { useEffect, useRef, useState } from "react";
import { Camera, RefreshCw, Upload } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button, StatusPill } from "./Primitives";

interface CameraGuideProps {
  onPhotoReady: (file: File | Blob, previewUrl: string) => void;
  autoStart?: boolean;
}

export function CameraGuide({ onPhotoReady, autoStart = false }: CameraGuideProps) {
  const { t } = useTranslation();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraError, setCameraError] = useState("");
  const [liveHint, setLiveHint] = useState<"ok" | "dark" | "bright" | "blur">("ok");

  useEffect(() => {
    return () => {
      streamRef.current?.getTracks().forEach((tr) => tr.stop());
    };
  }, []);

  useEffect(() => {
    if (!cameraOpen) return;
    const iv = window.setInterval(() => {
      const v = videoRef.current;
      if (!v || v.videoWidth === 0) return;
      const canvas = document.createElement("canvas");
      canvas.width = 96;
      canvas.height = 96;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.drawImage(v, 0, 0, 96, 96);
      const data = ctx.getImageData(0, 0, 96, 96).data;
      let sum = 0;
      let edgeSum = 0;
      for (let i = 0; i < data.length; i += 4) {
        const lum = 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
        sum += lum;
        if (i + 4 < data.length) {
          const nextLum = 0.299 * data[i + 4] + 0.587 * data[i + 5] + 0.114 * data[i + 6];
          edgeSum += Math.abs(lum - nextLum);
        }
      }
      const mean = sum / (96 * 96);
      const edgeMean = edgeSum / (96 * 96);
      if (mean < 45) setLiveHint("dark");
      else if (mean > 225) setLiveHint("bright");
      else if (edgeMean < 4.5) setLiveHint("blur");
      else setLiveHint("ok");
    }, 500);
    return () => window.clearInterval(iv);
  }, [cameraOpen]);

  const startCamera = async () => {
    setCameraError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 960 } },
        audio: false,
      });
      streamRef.current = stream;
      setCameraOpen(true);
      window.setTimeout(() => {
        if (videoRef.current) videoRef.current.srcObject = stream;
      }, 60);
    } catch {
      setCameraError("Camera unavailable in this browser/device — pick a photo from your device below.");
    }
  };

  useEffect(() => {
    if (autoStart) void startCamera();
  }, [autoStart]);

  const captureFrame = () => {
    const v = videoRef.current;
    if (!v) return;
    const canvas = document.createElement("canvas");
    canvas.width = v.videoWidth || 640;
    canvas.height = v.videoHeight || 480;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(v, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const url = URL.createObjectURL(blob);
        streamRef.current?.getTracks().forEach((tr) => tr.stop());
        setCameraOpen(false);
        onPhotoReady(blob, url);
      },
      "image/jpeg",
      0.92
    );
  };

  const onFilePick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    streamRef.current?.getTracks().forEach((tr) => tr.stop());
    streamRef.current = null;
    setCameraOpen(false);
    const url = URL.createObjectURL(f);
    onPhotoReady(f, url);
    e.target.value = "";
  };

  const hintText =
    liveHint === "ok"
      ? t("scan.quality_ok")
      : liveHint === "dark"
      ? t("scan.quality_dark")
      : liveHint === "bright"
      ? t("scan.quality_bright")
      : t("scan.quality_blur");

  return (
    <div className="space-y-4">
      {cameraOpen ? (
        <div className="relative rounded-[18px] overflow-hidden border-2 border-accent bg-black">
          <video ref={videoRef} autoPlay playsInline muted className="w-full max-h-[360px] object-cover" />
          <div className="pointer-events-none absolute inset-6 border-2 border-dashed border-white/80 rounded-[16px]" />
          <div className="absolute top-3 left-3 right-3 flex justify-center">
            <StatusPill tone={liveHint === "ok" ? "healthy" : "watch"} label={hintText} />
          </div>
          <div className="grid grid-cols-1 gap-2 bg-black/80 p-3 sm:grid-cols-[1fr_auto_auto] sm:items-center">
            <Button type="button" onClick={captureFrame} className="w-full sm:w-auto">
              <Camera className="w-5 h-5" /> {t("scan.capture_photo")}
            </Button>
            <Button type="button" variant="secondary" onClick={() => fileInputRef.current?.click()} className="w-full sm:w-auto">
              <Upload className="w-5 h-5" /> {t("scan.upload_photo")}
            </Button>
            <Button
              type="button"
              variant="secondary"
              aria-label={t("scan.retake")}
              onClick={() => {
                streamRef.current?.getTracks().forEach((tr) => tr.stop());
                streamRef.current = null;
                setCameraOpen(false);
              }}
              className="w-full sm:w-auto"
            >
              <RefreshCw className="w-4 h-4" />
            </Button>
          </div>
        </div>
      ) : (
        <div className="border-2 border-dashed border-accent/40 rounded-[18px] bg-accent-soft/25 p-6 text-center space-y-4">
          <p className="font-semibold text-ink">{t("scan.guide_tip")}</p>
          <div className="flex flex-col sm:flex-row gap-3 justify-center">
            <Button type="button" onClick={startCamera}>
              <Camera className="w-5 h-5" /> {t("scan.start_camera")}
            </Button>
            <Button type="button" variant="secondary" onClick={() => fileInputRef.current?.click()}>
              <Upload className="w-5 h-5" /> {t("scan.upload_photo")}
            </Button>
          </div>
          {cameraError && <p className="text-sm text-status-amber font-medium">{cameraError}</p>}
        </div>
      )}
      <input ref={fileInputRef} type="file" accept="image/*" className="hidden" onChange={onFilePick} />
    </div>
  );
}
