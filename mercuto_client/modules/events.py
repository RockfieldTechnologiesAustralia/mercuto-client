from datetime import datetime, timedelta
from enum import Enum
from typing import TYPE_CHECKING, Annotated, Any, Literal, Optional

from pydantic import AwareDatetime, Field, TypeAdapter

if TYPE_CHECKING:
    from ..client import MercutoClient

from . import PayloadType
from ._util import BaseModel


class Healthcheck(BaseModel):
    status: str


# ── Events ───────────────────────────────────────────────
EventDetectorType = Literal['cron', 'generic']


class CronDetectorConfig(BaseModel):
    cron_expression: str = '*/15 * * * *'
    detector_type: Literal['cron'] = 'cron'


class GenericDetectorConfig(BaseModel):
    max_gap: timedelta = timedelta(seconds=1)
    max_duration: timedelta = timedelta(hours=1)
    max_files: int = -1
    maximise: bool = True
    detector_type: Literal['generic'] = 'generic'


DetectorConfig = Annotated[CronDetectorConfig | GenericDetectorConfig, Field(discriminator='detector_type')]

AdjacentEventDirection = Literal['forward', 'backward']


class Tag(BaseModel):
    tag_name: str
    tag_value: str


class Axle(BaseModel):
    axle_index: int
    position_m: float
    crossing_time: Optional[datetime] = None
    mass_kg: Optional[float] = None
    confidence: Optional[float] = None


class Vehicle(BaseModel):
    vehicle_index: int
    classification: Optional[str] = None
    velocity_ms: Optional[float] = None
    reference_position_m: Optional[float] = None
    gross_vehicle_mass_kg: Optional[float] = None
    axles: list[Axle]


class Artifact(BaseModel):
    id: int
    category: str
    filename: str
    download_url: str
    mime_type: str
    size_bytes: int
    vehicle_index: Optional[int] = None


class EditAxleIn(BaseModel):
    crossing_time: AwareDatetime


class EditVehicleIn(BaseModel):
    vehicle_index: int
    velocity_ms: float
    reference_position_m: float = 0.0
    axles: list[EditAxleIn]


EventProcessingStatus = Literal['processing', 'complete', 'skipped', 'failed']


class Event(BaseModel):
    project: str
    code: str
    start_time: datetime
    end_time: datetime
    user_edited: bool
    tags: list[Tag]
    vehicles: list[Vehicle]
    artifacts: list[Artifact]
    processing_status: EventProcessingStatus
    processing_status_message: Optional[str] = None


# ── Detectors ────────────────────────────────────────────


class DetectorSettings(BaseModel):
    code: str
    project: str
    enabled: bool
    config: DetectorConfig
    datatables: list[str]


# ── Processing ───────────────────────────────────────────


class BridgeSpanType(Enum):
    BENDING_STRAINS = 'bending-strains'
    BEARING_STRAINS_START_SIDE = 'bearing-strains-start-side'
    BEARING_STRAINS_END_SIDE = 'bearing-strains-end-side'
    BEARING_STRAINS_BOTH_SIDES = 'bearing-strains-both-sides'


class GroupCombineMode(Enum):
    SUM = 'sum'
    MAX_RESPONSE = 'max-response'


class AxleDetectionMethod(Enum):
    PEAK_TO_PEAK = 'peak-to-peak'
    STEP_CHANGE = 'step-change'


class AxleGroupingMethod(Enum):
    ABSOLUTE = 'absolute'
    RELATIVE = 'relative'
    AUTO = 'auto'


class GirderGroupConfig(BaseModel):
    channels: dict[str, float]
    combine: GroupCombineMode = GroupCombineMode.SUM


class VelocityEstimationConfig(BaseModel):
    enabled: bool = True
    source_channel_a: str
    source_channel_b: str
    sensor_spacing_m: float
    window_start_threshold: Optional[float] = None
    window_start_offset_seconds: Optional[float] = None
    window_end_offset_seconds: Optional[float] = None
    generate_plots: bool = True
    metric_channel: Optional[str] = None


class AxleDetectionConfig(BaseModel):
    span_length_m: float
    skew_deg: float = 0.0
    group_1: Optional[GirderGroupConfig] = None
    group_2: Optional[GirderGroupConfig] = None
    detection_method: AxleDetectionMethod = AxleDetectionMethod.PEAK_TO_PEAK
    grouping_method: AxleGroupingMethod = AxleGroupingMethod.AUTO


class MassEstimationConfig(BaseModel):
    span_length_m: float | list[float]
    strain_group: GirderGroupConfig
    span_type: BridgeSpanType = BridgeSpanType.BENDING_STRAINS
    skew_deg: float = 0.0
    kg_per_strain: float = 1.0
    quasi_static_cutoff_hz: Optional[float] = None
    remove_baseline: bool = True
    group_load_sharing_ratio: Optional[float] = None
    generate_debug_plots: bool = False
    metric_channel: Optional[str] = None
    min_axle_mass_kg: float = 1000.0
    transverse_correction: Optional[list[float]] = None
    sensor_span_index: Optional[int] = None
    ei_ratios: Optional[list[float]] = None


class VehicleBWimConfig(BaseModel):
    enabled: bool = True
    axle_detection: AxleDetectionConfig
    mass_estimation: MassEstimationConfig


class LoadDistributionConfig(BaseModel):
    enabled: bool = True
    group: GirderGroupConfig
    metric_channel: Optional[str] = None


class AggregationConfig(BaseModel):
    enabled: bool = True
    aggregate: str
    options: Optional[dict[str, Any]] = None


class DynamicAmplificationConfig(BaseModel):
    enabled: bool = True
    minimum_frequency: float = 0.5
    maximum_frequency: float = 8.0
    filter_order: int = 5
    sweep_start_frequency: float = 0.1
    sweep_end_frequency: float = 10.0
    sweep_step_frequency: float = 0.1
    minimum_amplitude: float = 10.0


class CalibrationAxle(BaseModel):
    position_m: float
    mass_kg: float


class CalibrationVehicle(BaseModel):
    event_code: str
    axles: list[CalibrationAxle]
    known_velocity_kmh: float


class AxleSpacingComparison(BaseModel):
    known_m: float
    detected_m: float
    error_m: float


class AxleCalibrationResult(BaseModel):
    measurement: float
    kg_per_strain: Optional[float] = None


class CalibrationEventResult(BaseModel):
    event_code: str
    estimated_velocity_kmh: float
    velocity_error_kmh: float
    axle_spacings: list[AxleSpacingComparison]
    axle_results: list[AxleCalibrationResult]
    # None when the event could not be weighed; failure_reason then explains why.
    raw_strain_measurement: Optional[float] = None
    derived_kg_per_strain: Optional[float] = None
    transverse_centroid_m: Optional[float] = None
    failure_reason: Optional[str] = None


class CalibrationMetadata(BaseModel):
    status: Literal['processing', 'completed', 'failed']
    requested_at: datetime
    status_message: Optional[str] = None
    calibrated_at: Optional[datetime] = None
    calibration_vehicles: list[CalibrationVehicle] = []
    computed_calibration_events: list[CalibrationEventResult] = []
    optimal_kg_per_strain: Optional[float] = None
    derived_ei_ratios: Optional[list[float]] = None
    derived_transverse_correction: Optional[list[float]] = None
    report_url: Optional[str] = None
    # True when the processing config changed in a way that affects calibration since it was computed.
    is_outdated: bool = False


class ProcessingConfigBodyIn(BaseModel):
    aggregation: Optional[list[AggregationConfig]] = None
    velocity_estimation: Optional[VelocityEstimationConfig] = None
    dynamic_amplification: Optional[DynamicAmplificationConfig] = None
    vehicle_bwim: Optional[VehicleBWimConfig] = None
    load_distribution: Optional[LoadDistributionConfig] = None


class ProcessingConfigBody(BaseModel):
    aggregation: Optional[list[AggregationConfig]] = None
    velocity_estimation: Optional[VelocityEstimationConfig] = None
    dynamic_amplification: Optional[DynamicAmplificationConfig] = None
    vehicle_bwim: Optional[VehicleBWimConfig] = None
    load_distribution: Optional[LoadDistributionConfig] = None


class ProcessingConfig(BaseModel):
    id: int
    project: str
    enabled: bool
    config: ProcessingConfigBody
    # Calibration is a derived result stored alongside (not inside) the config.
    calibration: Optional[CalibrationMetadata] = None
    updated_at: Optional[datetime] = None


class CalibrationStatus(BaseModel):
    status: Literal['processing', 'completed', 'failed']
    message: Optional[str] = None


# ── Reprocessing ─────────────────────────────────────────

JobStatus = Literal['IN_PROGRESS', 'COMPLETED', 'FAILED', 'CANCELLED']


class ServiceProgress(BaseModel):
    last_completed_event: Optional[str] = None
    completed_count: int = 0
    updated_at: Optional[AwareDatetime] = None


class FailedEvent(BaseModel):
    event_code: str
    message: Optional[str] = None
    failed_at: AwareDatetime


class ReprocessingJob(BaseModel):
    job_id: str
    project: str
    requested_by: str
    requested_at: AwareDatetime
    time_range_start: AwareDatetime
    time_range_end: AwareDatetime
    status: JobStatus
    total_events: int
    progress: ServiceProgress = ServiceProgress()
    failed_events: list[FailedEvent] = []


# --- TypeAdapters for lists ---
_DetectorSettingsListAdapter = TypeAdapter(list[DetectorSettings])
_ReprocessingJobListAdapter = TypeAdapter(list[ReprocessingJob])
_EventListAdapter = TypeAdapter(list[Event])


# ── Statistics ───────────────────────────────────────────


class LatestEvent(BaseModel):
    code: str
    start_time: AwareDatetime
    end_time: AwareDatetime


class EventStatistics(BaseModel):
    n_events_last_week: int
    n_events_last_month: int
    n_events_last_year: int
    n_events_all_time: int
    n_events_in_range: Optional[int] = None
    latest_event: Optional[LatestEvent] = None


class TagValueCount(BaseModel):
    tag_name: str
    tag_value: str
    count: int


class TagValueCounts(BaseModel):
    project: str
    total_events: int
    counts: list[TagValueCount]


class MercutoEventService:
    def __init__(self, client: 'MercutoClient', path: str = '/v2/events') -> None:
        self._client = client
        self._path = path

    def healthcheck(self) -> Healthcheck:
        r = self._client.request(f"{self._path}/healthcheck", "GET")
        return Healthcheck.model_validate_json(r.text)

    # ── Events ───────────────────────────────────────────

    def list_events(self, project: str,
                    limit: int = 50,
                    offset: int = 0,
                    start_time: Optional[datetime] = None,
                    end_time: Optional[datetime] = None,
                    ascending: bool = True) -> list[Event]:
        params: PayloadType = {
            'project': project,
            'limit': limit,
            'offset': offset,
            'ascending': ascending,
        }
        if start_time is not None:
            params['start_time'] = start_time.isoformat()
        if end_time is not None:
            params['end_time'] = end_time.isoformat()
        r = self._client.request(f"{self._path}/details", "GET", params=params)
        return _EventListAdapter.validate_json(r.text)

    def create_event(self, project: str,
                     start_time: datetime,
                     end_time: datetime,
                     tags: Optional[list[Tag]] = None) -> Event:
        body: PayloadType = {
            'project': project,
            'start_time': start_time.isoformat(),
            'end_time': end_time.isoformat(),
        }
        if tags is not None:
            body['tags'] = [t.model_dump(mode='json') for t in tags]  # type: ignore[assignment]
        r = self._client.request(f"{self._path}/details", "POST", json=body)
        return Event.model_validate_json(r.text)

    def get_nearest_event(self, project: str, to: datetime,
                          maximum_delta: Optional[float] = None) -> Event:
        params: PayloadType = {
            'project': project,
            'to': to.isoformat(),
        }
        if maximum_delta is not None:
            params['maximum_delta'] = maximum_delta
        r = self._client.request(
            f"{self._path}/search/nearest", "GET", params=params)
        return Event.model_validate_json(r.text)

    def get_event(self, event: str) -> Event:
        r = self._client.request(f"{self._path}/details/{event}", "GET")
        return Event.model_validate_json(r.text)

    def update_event(self, event: str,
                     start_time: datetime,
                     end_time: datetime,
                     tags: list[Tag],
                     vehicles: list[EditVehicleIn]) -> Event:
        body: PayloadType = {
            'start_time': start_time.isoformat(),
            'end_time': end_time.isoformat(),
            'tags': [t.model_dump(mode='json') for t in tags],  # type: ignore[dict-item]
            'vehicles': [v.model_dump(mode='json') for v in vehicles],  # type: ignore[dict-item]
        }
        r = self._client.request(
            f"{self._path}/details/{event}", "PUT", json=body)
        return Event.model_validate_json(r.text)

    def delete_event(self, event: str) -> None:
        self._client.request(f"{self._path}/details/{event}", "DELETE")

    def replace_event_tags(self, event: str, tags: list[Tag]) -> None:
        body: PayloadType = {
            'tags': [t.model_dump(mode='json') for t in tags],  # type: ignore[dict-item]
        }
        self._client.request(
            f"{self._path}/details/{event}/tags", "PUT", json=body)

    def reprocess_event(self, event: str,
                        override_user_data: bool = False) -> ReprocessingJob:
        params: PayloadType = {'override_user_data': override_user_data}
        r = self._client.request(
            f"{self._path}/details/{event}/reprocess", "POST", params=params)
        return ReprocessingJob.model_validate_json(r.text)

    def get_next_event(self, event: str, direction: AdjacentEventDirection, step: int = 1) -> Event:
        params: PayloadType = {'direction': direction, 'step': step}
        r = self._client.request(
            f"{self._path}/details/{event}/next", "GET", params=params)
        return Event.model_validate_json(r.text)

    # ── Detectors ────────────────────────────────────────

    def list_detector_settings(self, project: str) -> list[DetectorSettings]:
        params: PayloadType = {'project': project}
        r = self._client.request(
            f"{self._path}/detectors", "GET", params=params)
        return _DetectorSettingsListAdapter.validate_json(r.text)

    def get_detector_settings(self, detector_code: str) -> DetectorSettings:
        r = self._client.request(
            f"{self._path}/detectors/{detector_code}", "GET")
        return DetectorSettings.model_validate_json(r.text)

    def create_detector(self, project: str,
                        datatables: list[str],
                        enabled: bool = True,
                        config: CronDetectorConfig | GenericDetectorConfig | None = None,
                        ) -> DetectorSettings:
        if config is None:
            config = GenericDetectorConfig()
        body: PayloadType = {
            'project': project,
            'enabled': enabled,
            'config': config.model_dump(mode='json'),
            'datatables': datatables,
        }
        r = self._client.request(f"{self._path}/detectors", "POST", json=body)
        return DetectorSettings.model_validate_json(r.text)

    def update_detector(self, detector_code: str,
                        datatables: list[str],
                        enabled: bool = True,
                        config: CronDetectorConfig | GenericDetectorConfig | None = None,
                        ) -> DetectorSettings:
        if config is None:
            config = GenericDetectorConfig()
        body: PayloadType = {
            'enabled': enabled,
            'datatables': datatables,
            'config': config.model_dump(mode='json'),
        }
        r = self._client.request(
            f"{self._path}/detectors/{detector_code}", "PUT", json=body)
        return DetectorSettings.model_validate_json(r.text)

    def delete_detector(self, detector_code: str) -> None:
        self._client.request(
            f"{self._path}/detectors/{detector_code}", "DELETE")

    # ── Processing ───────────────────────────────────────

    def get_processing_config(self, project: str) -> ProcessingConfig:
        params: PayloadType = {'project': project}
        r = self._client.request(
            f"{self._path}/processing", "GET", params=params)
        return ProcessingConfig.model_validate_json(r.text)

    def set_processing_config(self, project: str,
                              config: ProcessingConfigBodyIn,
                              enabled: bool = False) -> ProcessingConfig:
        body: PayloadType = {
            'project': project,
            'enabled': enabled,
            'config': config.model_dump(mode='json'),
        }
        r = self._client.request(f"{self._path}/processing", "PUT", json=body)
        return ProcessingConfig.model_validate_json(r.text)

    def calibrate(self, config_id: int,
                  vehicles: list[CalibrationVehicle]) -> CalibrationStatus:

        body: PayloadType = {'vehicles': [v.model_dump(mode='json') for v in vehicles]}  # type: ignore[dict-item]
        r = self._client.request(
            f"{self._path}/processing/{config_id}/calibrate", "POST", json=body)
        return CalibrationStatus.model_validate_json(r.text)

    # ── Reprocessing ─────────────────────────────────────

    def create_reprocessing_job(self, project: str,
                                time_range_start: datetime,
                                time_range_end: datetime,
                                override_user_data: bool = False) -> ReprocessingJob:
        body: PayloadType = {
            'project': project,
            'time_range_start': time_range_start.isoformat(),
            'time_range_end': time_range_end.isoformat(),
            'override_user_data': override_user_data,
        }
        r = self._client.request(
            f"{self._path}/reprocessing/jobs", "POST", json=body)
        return ReprocessingJob.model_validate_json(r.text)

    def list_reprocessing_jobs(self, project: str) -> list[ReprocessingJob]:
        params: PayloadType = {'project': project}
        r = self._client.request(
            f"{self._path}/reprocessing/jobs", "GET", params=params)
        return _ReprocessingJobListAdapter.validate_json(r.text)

    def get_reprocessing_job(self, job_id: str) -> ReprocessingJob:
        r = self._client.request(
            f"{self._path}/reprocessing/jobs/{job_id}", "GET")
        return ReprocessingJob.model_validate_json(r.text)

    def cancel_reprocessing_job(self, job_id: str) -> ReprocessingJob:
        r = self._client.request(
            f"{self._path}/reprocessing/jobs/{job_id}/cancel", "POST")
        return ReprocessingJob.model_validate_json(r.text)

    # ── Statistics ────────────────────────────────────────

    def get_event_statistics(self, project: str,
                             start_time: Optional[datetime] = None,
                             end_time: Optional[datetime] = None) -> EventStatistics:
        params: PayloadType = {'project': project}
        if start_time is not None:
            params['start_time'] = start_time.isoformat()
        if end_time is not None:
            params['end_time'] = end_time.isoformat()
        r = self._client.request(
            f"{self._path}/statistics", "GET", params=params)
        return EventStatistics.model_validate_json(r.text)

    def get_tag_value_counts(self, project: str,
                             start_time: Optional[datetime] = None,
                             end_time: Optional[datetime] = None,
                             tag_name: Optional[str] = None,
                             limit: int = 200) -> TagValueCounts:
        params: PayloadType = {'project': project, 'limit': limit}
        if start_time is not None:
            params['start_time'] = start_time.isoformat()
        if end_time is not None:
            params['end_time'] = end_time.isoformat()
        if tag_name is not None:
            params['tag_name'] = tag_name
        r = self._client.request(
            f"{self._path}/statistics/tag_counts", "GET", params=params)
        return TagValueCounts.model_validate_json(r.text)
