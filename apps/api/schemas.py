"""Pydantic request and response schemas for KhetRaksha API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class FieldCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    crop_id: str = Field(..., min_length=1, max_length=48)
    stage: str = Field(default="vegetative", max_length=32)
    sowing_date: str | None = None
    state: str = Field(default="Maharashtra", max_length=64)
    district: str = Field(default="Pune", max_length=64)
    village_or_block: str | None = None
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    polygon: list[list[float]] | None = None
    simulated: bool = False


class EscalationCreate(BaseModel):
    scan_id: str
    reason: str = Field(default="Farmer requested expert review", max_length=240)
    urgency: str = Field(default="medium")
    farmer_consent_retrain: bool = False


class EscalationPatch(BaseModel):
    status: str | None = None  # pending|in_review|resolved
    confirmed_threat_id: str | None = None
    confirmed_label: str | None = None
    expert_reply: str | None = None
    reply_language: str | None = "en"


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=600)
    crop_id: str | None = None
    language: str = "en"


class TtsRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=1200)
    language: str = "en"
