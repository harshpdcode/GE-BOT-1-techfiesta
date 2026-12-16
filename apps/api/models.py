"""Relational database models for KhetRaksha (users, fields, scans, alerts, escalations, KB, audit)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="farmer")  # farmer|expert|admin
    language: Mapped[str] = mapped_column(String(12), nullable=False, default="en")
    district: Mapped[str | None] = mapped_column(String(80), nullable=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Field(Base):
    __tablename__ = "fields"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, default="farmer_demo")
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    crop_id: Mapped[str] = mapped_column(String(48), nullable=False)
    stage: Mapped[str] = mapped_column(String(32), nullable=False, default="vegetative")
    sowing_date: Mapped[str | None] = mapped_column(String(24), nullable=True)
    state: Mapped[str] = mapped_column(String(64), nullable=False, default="Maharashtra")
    district: Mapped[str] = mapped_column(String(64), nullable=False, default="Pune")
    village_or_block: Mapped[str | None] = mapped_column(String(80), nullable=True)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    polygon_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Scan(Base):
    __tablename__ = "scans"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    field_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("fields.id"), nullable=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, default="farmer_demo")
    image_path: Mapped[str | None] = mapped_column(String(260), nullable=True)
    exif_stripped: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    exif_consent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    crop_id: Mapped[str | None] = mapped_column(String(48), nullable=True)
    stage: Mapped[str] = mapped_column(String(32), nullable=False, default="vegetative")
    language: Mapped[str] = mapped_column(String(12), nullable=False, default="en")
    tier: Mapped[str] = mapped_column(String(24), nullable=False, default="trained")  # trained|advisory
    symptom_answers_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    quality_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    predictions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    severity_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    risk_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    decision_state: Mapped[str] = mapped_column(String(32), nullable=False)
    top_threat_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    gemini_second_opinion_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    localized_summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    field_id: Mapped[str] = mapped_column(String(64), ForeignKey("fields.id"), nullable=False)
    scan_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("scans.id"), nullable=True)
    threat_id: Mapped[str] = mapped_column(String(80), nullable=False)
    crop_id: Mapped[str] = mapped_column(String(48), nullable=False)
    level: Mapped[str] = mapped_column(String(24), nullable=False)  # low|watch|high|severe
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    reasons_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")  # active|acknowledged|resolved
    is_outbreak_alert: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Escalation(Base):
    __tablename__ = "escalations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scan_id: Mapped[str] = mapped_column(String(64), ForeignKey("scans.id"), nullable=False)
    field_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("fields.id"), nullable=True)
    farmer_id: Mapped[str] = mapped_column(String(64), nullable=False, default="farmer_demo")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")  # pending|in_review|resolved
    urgency: Mapped[str] = mapped_column(String(24), nullable=False, default="medium")  # low|medium|high|critical
    reason: Mapped[str] = mapped_column(String(240), nullable=False)
    confirmed_threat_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    confirmed_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    expert_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    expert_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    reply_language: Mapped[str | None] = mapped_column(String(12), nullable=True)
    farmer_consent_retrain: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WeatherCache(Base):
    __tablename__ = "weather_cache"

    cache_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class KnowledgeCrop(Base):
    __tablename__ = "kb_crops"

    crop_id: Mapped[str] = mapped_column(String(48), primary_key=True)
    common_name_en: Mapped[str] = mapped_column(String(80), nullable=False)
    scientific_name: Mapped[str] = mapped_column(String(120), nullable=False)
    tier: Mapped[str] = mapped_column(String(24), nullable=False)
    local_name_en: Mapped[str] = mapped_column(String(80), nullable=False)
    local_name_hi: Mapped[str] = mapped_column(String(120), nullable=False)
    local_name_mr: Mapped[str] = mapped_column(String(120), nullable=False)
    local_name_gu: Mapped[str] = mapped_column(String(120), nullable=False)
    advisory_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_url: Mapped[str] = mapped_column(String(300), nullable=False)
    retrieved_at: Mapped[str] = mapped_column(String(24), nullable=False)


class KnowledgeRegion(Base):
    __tablename__ = "kb_regions"

    region_id: Mapped[str] = mapped_column(String(48), primary_key=True)
    state: Mapped[str] = mapped_column(String(64), nullable=False)
    district: Mapped[str] = mapped_column(String(64), nullable=False)
    agro_climatic_zone: Mapped[str] = mapped_column(String(120), nullable=False)
    zone_number: Mapped[int] = mapped_column(Integer, nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    primary_demo_hub: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class KnowledgeThreat(Base):
    __tablename__ = "kb_threats"

    threat_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name_en: Mapped[str] = mapped_column(String(140), nullable=False)
    scientific_name: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    symptoms_leaf: Mapped[str] = mapped_column(Text, nullable=False, default="")
    symptoms_stem: Mapped[str] = mapped_column(Text, nullable=False, default="")
    symptoms_fruit_or_other: Mapped[str] = mapped_column(Text, nullable=False, default="")
    susceptible_stages: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    favourable_weather: Mapped[str] = mapped_column(Text, nullable=False, default="")
    spread_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_quarantine_or_notifiable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    quarantine_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    local_name_hi: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    local_name_mr: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    local_name_gu: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_url: Mapped[str] = mapped_column(String(300), nullable=False)
    retrieved_at: Mapped[str] = mapped_column(String(24), nullable=False)


class KnowledgeIntervention(Base):
    __tablename__ = "kb_interventions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    threat_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    crop_id: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(24), nullable=False)
    active_ingredient_or_practice: Mapped[str] = mapped_column(String(160), nullable=False)
    formulation: Mapped[str] = mapped_column(String(120), nullable=False)
    dose: Mapped[str] = mapped_column(String(160), nullable=False)
    water_volume: Mapped[str] = mapped_column(String(80), nullable=False)
    waiting_period_days: Mapped[str] = mapped_column(String(32), nullable=False)
    application_notes: Mapped[str] = mapped_column(Text, nullable=False)
    safety_notes: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_tier: Mapped[str] = mapped_column(String(8), nullable=False)
    source_name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_url: Mapped[str] = mapped_column(String(320), nullable=False)
    source_type: Mapped[str] = mapped_column(String(48), nullable=False)
    retrieved_at: Mapped[str] = mapped_column(String(24), nullable=False)
    verified_by: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str] = mapped_column(String(48), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
