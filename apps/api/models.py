"""Relational database models for GE-BOT-1 multi-user farm monitoring product."""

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
    phone: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(256), nullable=True)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="farmer")  # farmer|admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_agronomist: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    onboarding_status: Mapped[str] = mapped_column(String(32), nullable=False, default="step_1")
    onboarding_data_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    consents_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    language: Mapped[str] = mapped_column(String(12), nullable=False, default="en")
    state: Mapped[str | None] = mapped_column(String(80), nullable=True)
    district: Mapped[str | None] = mapped_column(String(80), nullable=True)
    taluka: Mapped[str | None] = mapped_column(String(80), nullable=True)
    village: Mapped[str | None] = mapped_column(String(120), nullable=True)
    village_lgd_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    photo_url: Mapped[str | None] = mapped_column(String(260), nullable=True)
    alternate_contact: Mapped[str | None] = mapped_column(String(32), nullable=True)
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Farm(Base):
    __tablename__ = "farms"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(String(80), nullable=False, default="Maharashtra")
    district: Mapped[str] = mapped_column(String(80), nullable=False, default="Pune")
    taluka: Mapped[str | None] = mapped_column(String(80), nullable=True)
    village: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state_lgd: Mapped[str | None] = mapped_column(String(24), nullable=True)
    district_lgd: Mapped[str | None] = mapped_column(String(24), nullable=True)
    taluka_lgd: Mapped[str | None] = mapped_column(String(24), nullable=True)
    village_lgd: Mapped[str | None] = mapped_column(String(24), nullable=True)
    boundary_geojson: Mapped[str | None] = mapped_column(Text, nullable=True)
    area_m2: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    perimeter_m: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    centroid_lat: Mapped[float] = mapped_column(Float, nullable=False, default=18.5204)
    centroid_lon: Mapped[float] = mapped_column(Float, nullable=False, default=73.8567)
    bbox_min_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    land_type: Mapped[str] = mapped_column(String(32), nullable=False, default="irrigated")  # irrigated|rainfed|mixed
    water_source: Mapped[str] = mapped_column(String(48), nullable=False, default="borewell")
    irrigation_method: Mapped[str] = mapped_column(String(48), nullable=False, default="drip")
    soil_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    practice: Mapped[str] = mapped_column(String(32), nullable=False, default="conventional")  # organic|conventional|mixed
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Plot(Base):
    __tablename__ = "plots"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    farm_id: Mapped[str] = mapped_column(String(64), ForeignKey("farms.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    geometry_geojson: Mapped[str] = mapped_column(Text, nullable=False)
    area_m2: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    perimeter_m: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    centroid_lat: Mapped[float] = mapped_column(Float, nullable=False)
    centroid_lon: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_min_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_min_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    bbox_max_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    crop_id: Mapped[str | None] = mapped_column(String(48), nullable=True)
    variety: Mapped[str | None] = mapped_column(String(80), nullable=True)
    sowing_date: Mapped[str | None] = mapped_column(String(24), nullable=True)
    expected_harvest_date: Mapped[str | None] = mapped_column(String(24), nullable=True)
    previous_crop_id: Mapped[str | None] = mapped_column(String(48), nullable=True)
    irrigation_method: Mapped[str | None] = mapped_column(String(48), nullable=True)
    stage: Mapped[str] = mapped_column(String(32), nullable=False, default="vegetative")
    stage_overridden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cell_size_m: Mapped[float] = mapped_column(Float, default=10.0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PlotCell(Base):
    __tablename__ = "plot_cells"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plot_id: Mapped[str] = mapped_column(String(64), ForeignKey("plots.id"), nullable=False, index=True)
    row: Mapped[int] = mapped_column(Integer, nullable=False)
    col: Mapped[int] = mapped_column(Integer, nullable=False)
    geometry_geojson: Mapped[str] = mapped_column(Text, nullable=False)
    centroid_lat: Mapped[float] = mapped_column(Float, nullable=False)
    centroid_lon: Mapped[float] = mapped_column(Float, nullable=False)
    area_m2: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)


class CellStatus(Base):
    __tablename__ = "cell_status"

    cell_id: Mapped[str] = mapped_column(String(64), ForeignKey("plot_cells.id"), primary_key=True)
    plot_id: Mapped[str] = mapped_column(String(64), ForeignKey("plots.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="grey")  # green|yellow|red|grey
    leaf_state: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    soil_state: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    plant_state: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    soil_moisture_raw: Mapped[float | None] = mapped_column(Float, nullable=True)
    soil_moisture_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    air_temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    humidity_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    canopy_exg: Mapped[float | None] = mapped_column(Float, nullable=True)
    reasons_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="computed")
    last_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Robot(Base):
    __tablename__ = "robots"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    serial: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    owner_user_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("users.id"), nullable=True, index=True)
    farm_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("farms.id"), nullable=True, index=True)
    token_hash: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True, index=True)
    pairing_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    firmware: Mapped[str] = mapped_column(String(48), nullable=False, default="1.0.0")
    calibration_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    battery_v: Mapped[float | None] = mapped_column(Float, nullable=True)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="idle")
    last_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="offline")  # online|offline|patrolling
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class RobotCommand(Base):
    """Farmer requests queued for a robot agent to fetch and acknowledge."""

    __tablename__ = "robot_commands"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    robot_id: Mapped[str] = mapped_column(String(64), ForeignKey("robots.id"), nullable=False, index=True)
    requested_by: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    command_type: Mapped[str] = mapped_column(String(40), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued", index=True)
    result_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PatrolSession(Base):
    __tablename__ = "patrol_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    robot_id: Mapped[str] = mapped_column(String(64), ForeignKey("robots.id"), nullable=False, index=True)
    farm_id: Mapped[str] = mapped_column(String(64), ForeignKey("farms.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="planned")  # planned|running|paused|completed|aborted
    planned_points_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    distance_m: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cells_covered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="robot")  # robot|simulator
    idempotency_key: Mapped[str | None] = mapped_column(String(96), unique=True, nullable=True)


class RobotTelemetry(Base):
    __tablename__ = "robot_telemetry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    robot_id: Mapped[str] = mapped_column(String(64), ForeignKey("robots.id"), nullable=False, index=True)
    session_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("patrol_sessions.id"), nullable=True, index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    heading: Mapped[float | None] = mapped_column(Float, nullable=True)
    speed: Mapped[float | None] = mapped_column(Float, nullable=True)
    battery_v: Mapped[float | None] = mapped_column(Float, nullable=True)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="auto")
    gps_quality: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="robot")
    idempotency_key: Mapped[str | None] = mapped_column(String(96), unique=True, nullable=True)


class SensorReading(Base):
    __tablename__ = "sensor_readings"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("patrol_sessions.id"), nullable=True, index=True)
    robot_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("robots.id"), nullable=True, index=True)
    farm_id: Mapped[str] = mapped_column(String(64), ForeignKey("farms.id"), nullable=False, index=True)
    plot_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("plots.id"), nullable=True, index=True)
    cell_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("plot_cells.id"), nullable=True, index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    soil_moisture_raw: Mapped[float | None] = mapped_column(Float, nullable=True)
    soil_moisture_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    air_temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    humidity_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(24), nullable=False, default="measured_by_robot")
    idempotency_key: Mapped[str | None] = mapped_column(String(96), unique=True, nullable=True)


class Field(Base):
    """Legacy field table preserved for backwards compatibility & existing simulated rows."""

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
    plot_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("plots.id"), nullable=True, index=True)
    cell_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("plot_cells.id"), nullable=True, index=True)
    session_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("patrol_sessions.id"), nullable=True, index=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, default="farmer_demo", index=True)
    image_path: Mapped[str | None] = mapped_column(String(260), nullable=True)
    exif_stripped: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    exif_consent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    crop_id: Mapped[str | None] = mapped_column(String(48), nullable=True)
    stage: Mapped[str] = mapped_column(String(32), nullable=False, default="vegetative")
    language: Mapped[str] = mapped_column(String(12), nullable=False, default="en")
    tier: Mapped[str] = mapped_column(String(24), nullable=False, default="trained")
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="phone")  # robot|phone|simulator|manual_upload
    capture_quality_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    canopy_exg: Mapped[float | None] = mapped_column(Float, nullable=True)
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
    idempotency_key: Mapped[str | None] = mapped_column(String(96), unique=True, nullable=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SoilTest(Base):
    __tablename__ = "soil_tests"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plot_id: Mapped[str] = mapped_column(String(64), ForeignKey("plots.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="soil_health_card")  # soil_health_card|lab|manual
    sample_date: Mapped[str] = mapped_column(String(24), nullable=False)
    same_plot_confirmed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    n_kg_ha: Mapped[float | None] = mapped_column(Float, nullable=True)
    p_kg_ha: Mapped[float | None] = mapped_column(Float, nullable=True)
    k_kg_ha: Mapped[float | None] = mapped_column(Float, nullable=True)
    oc_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    ph: Mapped[float | None] = mapped_column(Float, nullable=True)
    ec_dsm: Mapped[float | None] = mapped_column(Float, nullable=True)
    s: Mapped[float | None] = mapped_column(Float, nullable=True)
    zn: Mapped[float | None] = mapped_column(Float, nullable=True)
    fe: Mapped[float | None] = mapped_column(Float, nullable=True)
    cu: Mapped[float | None] = mapped_column(Float, nullable=True)
    mn: Mapped[float | None] = mapped_column(Float, nullable=True)
    b: Mapped[float | None] = mapped_column(Float, nullable=True)
    classes_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    document_path: Mapped[str | None] = mapped_column(String(260), nullable=True)
    entered_by: Mapped[str] = mapped_column(String(64), nullable=False)
    verified_by_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class OrganicProduct(Base):
    __tablename__ = "organic_products"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)  # animal_waste|crop_waste
    n_pct: Mapped[float] = mapped_column(Float, nullable=False)
    p_pct: Mapped[float] = mapped_column(Float, nullable=False)
    k_pct: Mapped[float] = mapped_column(Float, nullable=False)
    c_n_ratio: Mapped[float] = mapped_column(Float, nullable=False, default=18.0)
    max_practical_kg_ha: Mapped[float] = mapped_column(Float, nullable=False, default=5000.0)
    bag_kg: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    price_per_bag: Mapped[float] = mapped_column(Float, nullable=False)
    price_updated_at: Mapped[str] = mapped_column(String(24), nullable=False)
    coa_document_path: Mapped[str | None] = mapped_column(String(260), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="team_provided_unverified")  # verified|team_provided_unverified
    source_url: Mapped[str | None] = mapped_column(String(320), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class FertilizerPlan(Base):
    __tablename__ = "fertilizer_plans"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plot_id: Mapped[str] = mapped_column(String(64), ForeignKey("plots.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    inputs_json: Mapped[str] = mapped_column(Text, nullable=False)
    results_json: Mapped[str] = mapped_column(Text, nullable=False)
    warnings_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    language: Mapped[str] = mapped_column(String(12), nullable=False, default="en")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CropSuggestion(Base):
    __tablename__ = "crop_suggestions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plot_id: Mapped[str] = mapped_column(String(64), ForeignKey("plots.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    inputs_json: Mapped[str] = mapped_column(Text, nullable=False)
    results_json: Mapped[str] = mapped_column(Text, nullable=False)


class ServiceRequest(Base):
    __tablename__ = "service_requests"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    farm_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("farms.id"), nullable=True)
    plot_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("plots.id"), nullable=True)
    request_type: Mapped[str] = mapped_column(String(48), nullable=False, default="robot_visit")  # robot_visit|chc_rental|soil_check
    preferred_date: Mapped[str | None] = mapped_column(String(24), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    assigned_robot_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("robots.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="requested")  # requested|scheduled|in_progress|completed|cancelled
    admin_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ReportRecord(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    farm_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("farms.id"), nullable=True)
    plot_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("plots.id"), nullable=True)
    report_type: Mapped[str] = mapped_column(String(32), nullable=False, default="farm_pdf")
    language: Mapped[str] = mapped_column(String(12), nullable=False, default="en")
    file_path: Mapped[str] = mapped_column(String(260), nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class TranslationReview(Base):
    __tablename__ = "translations_review"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(12), nullable=False, index=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    back_translation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="unreviewed")  # reviewed|unreviewed|flagged
    reviewer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    field_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("fields.id"), nullable=True)
    farm_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("farms.id"), nullable=True, index=True)
    plot_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("plots.id"), nullable=True)
    cell_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    scan_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("scans.id"), nullable=True)
    threat_id: Mapped[str] = mapped_column(String(80), nullable=False)
    crop_id: Mapped[str] = mapped_column(String(48), nullable=False)
    level: Mapped[str] = mapped_column(String(24), nullable=False)  # low|watch|high|severe
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    reasons_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    is_outbreak_alert: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Escalation(Base):
    __tablename__ = "escalations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scan_id: Mapped[str] = mapped_column(String(64), ForeignKey("scans.id"), nullable=False)
    field_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("fields.id"), nullable=True)
    plot_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("plots.id"), nullable=True)
    farmer_id: Mapped[str] = mapped_column(String(64), nullable=False, default="farmer_demo", index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    urgency: Mapped[str] = mapped_column(String(24), nullable=False, default="medium")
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
