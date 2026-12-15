import enum
import os
import time
from contextlib import nullcontext
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, BinaryIO, Collection, Literal, Optional, TextIO, Union
from urllib.parse import quote

from pydantic import TypeAdapter

from ..exceptions import MercutoClientException, MercutoHTTPException
from ..util import batched
from . import PayloadType, raise_for_response
from ._util import BaseModel, serialise_timedelta

if TYPE_CHECKING:
    from ..client import MercutoClient


class ChannelClassification(enum.Enum):
    PRIMARY = 'PRIMARY'
    PRIMARY_EVENT_AGGREGATE = 'PRIMARY_EVENT_AGGREGATE'
    EVENT_METRIC = 'EVENT_METRIC'
    SECONDARY = 'SECONDARY'


class StorageClass(enum.Enum):
    DYNAMIC = 'DYNAMIC'
    METRIC = 'METRIC'
    LOCAL = 'LOCAL'
    WAREHOUSE = 'WAREHOUSE'


class Units(BaseModel):
    code: str
    name: str
    unit: Optional[str] = None


class Channel(BaseModel):
    code: str
    project: str
    units: Optional[Units] = None
    sampling_period: Optional[timedelta] = None
    classification: ChannelClassification
    storage_class: StorageClass
    label: str
    burstable: bool
    metric: Optional[str] = None
    source: Optional[str] = None
    aggregate: Optional[str] = None
    value_range_min: Optional[float] = None
    value_range_max: Optional[float] = None
    delta_max: Optional[float] = None
    multiplier: float
    offset: float
    last_valid_timestamp: Optional[datetime] = None
    is_wallclock_interval: bool = False


class Expression(BaseModel):
    expression: str
    target: Channel


class DatatableColumn(BaseModel):
    channel: str
    column_label: str


class NewDatatableColumn(BaseModel):
    channel_label: str
    column_label: str


class Datatable(BaseModel):
    code: str
    project: str
    name: str
    enabled: bool
    sampling_period: Optional[timedelta] = None
    columns: list[DatatableColumn]


class SecondaryDataSample(BaseModel):
    channel: str
    timestamp: datetime
    value: float


class MetricDataSample(BaseModel):
    channel: str
    timestamp: datetime
    value: float
    event: str


class LatestDataSample(BaseModel):
    channel: str
    timestamp: datetime
    value: float


class ProjectDataStatistics(BaseModel):
    project: str
    last_metric_sample: Optional[datetime] = None
    last_secondary_sample: Optional[datetime] = None
    last_primary_sample: Optional[datetime] = None


class BurstPacket(BaseModel):
    code: str
    channel: str
    sample_timestamp: datetime
    start_time: datetime
    end_time: datetime
    sample_count: int
    created_at: datetime


class BurstPacketDetail(BurstPacket):
    sample_timestamps: list[datetime]
    sample_values: list[float]


class BurstPacketPage(BaseModel):
    items: list[BurstPacket]
    total: int


class CompactionErrorType(enum.Enum):
    MISSING_UPLOAD = 'missing_upload'
    UNREADABLE_UPLOAD = 'unreadable_upload'
    UNMAPPED_LEGACY_COLUMNS = 'unmapped_legacy_columns'
    SAMPLES_OUTSIDE_RANGE = 'samples_outside_range'
    SECONDARY_SAMPLES_MISMATCH = 'secondary_samples_mismatch'


class CompactionBlockedUpload(BaseModel):
    code: str
    first_timestamp: datetime
    last_timestamp: datetime
    compacted_until: Optional[datetime] = None
    created_at: datetime
    mime_type: str
    size_bytes: int
    download_url: Optional[str] = None


class CompactionPendingUploads(BaseModel):
    count: int
    bytes: int
    eligible: int
    legacy: int
    partly_compacted: int
    oldest_received_at: Optional[datetime] = None
    first_sample_at: Optional[datetime] = None
    last_sample_at: Optional[datetime] = None


class CompactionCompactedUploads(BaseModel):
    count: int
    original_bytes: int


class CompactionUploads(BaseModel):
    pending: CompactionPendingUploads
    compacted: CompactionCompactedUploads


class CompactionChunks(BaseModel):
    count: int
    bytes: int
    samples: int
    min_bytes: Optional[int] = None
    max_bytes: Optional[int] = None
    mean_bytes: Optional[int] = None
    min_duration: Optional[timedelta] = None
    max_duration: Optional[timedelta] = None
    first_sample_at: Optional[datetime] = None
    compacted_until: Optional[datetime] = None
    last_written_at: Optional[datetime] = None


class DatatableCompactionStatus(BaseModel):
    code: str
    name: str
    project: str
    compaction_enabled: bool
    compaction_error: Optional[str] = None
    compaction_error_at: Optional[datetime] = None
    compaction_error_type: Optional[CompactionErrorType] = None
    compaction_overrides: list[CompactionErrorType]
    blocked_upload: Optional[CompactionBlockedUpload] = None
    uploads: CompactionUploads
    chunks: CompactionChunks


class MqttConnectorType(enum.Enum):
    WORLDSENSING = 'worldsensing'
    BRIDGETHINGS = 'bridgethings'
    GENERIC = 'generic'
    CSIJSON = 'csijson'
    CSIGEOJSON = 'csigeojson'


class MqttConnector(BaseModel):
    code: str
    project: str
    name: str
    connector_type: MqttConnectorType
    broker_url: str
    broker_port: int
    use_tls: bool
    username: str
    topic: str
    enabled: bool
    last_connected_at: Optional[datetime] = None
    last_message_at: Optional[datetime] = None


class MqttConnectorErrorCategory(enum.Enum):
    CONNECTION = 'connection'
    INGESTION = 'ingestion'
    SYSTEM = 'system'


class MqttIngestionError(BaseModel):
    connector_code: Optional[str] = None
    category: MqttConnectorErrorCategory
    message: str
    occurrences: int
    first_seen_at: datetime
    last_seen_at: datetime


class MqttPacketOutcome(enum.Enum):
    INGESTED = 'ingested'
    IGNORED = 'ignored'
    FAILED = 'failed'


class MqttPayloadFormat(enum.Enum):
    JSON = 'json'
    BINARY = 'binary'


class MqttPacket(BaseModel):
    connector_code: Optional[str] = None
    connector_type: str
    topic: Optional[str] = None
    received_at: datetime
    payload_b64: str
    payload_format: MqttPayloadFormat
    payload_size: int
    truncated: bool
    outcome: MqttPacketOutcome
    readings: int
    bursts: int
    inserted: int
    buffered: int
    skipped: int
    error: Optional[str] = None


class MqttBindingMode(enum.Enum):
    AUTOMATIC = 'automatic'
    MANUAL = 'manual'
    SKIPPED = 'skipped'


class MqttBindingStatus(enum.Enum):
    AUTOMATIC_BOUND = 'automatic_bound'
    AUTOMATIC_CONFLICT = 'automatic_conflict'
    MANUAL_BOUND = 'manual_bound'
    MANUAL_UNBOUND = 'manual_unbound'
    SKIPPED = 'skipped'
    UNBOUND = 'unbound'


class MqttBindingSort(enum.Enum):
    BIND_KEY = 'bind_key'
    BINDING_MODE = 'binding_mode'
    BIND_STATUS = 'bind_status'
    LAST_SAMPLE = 'last_sample'


class MqttBufferedSample(BaseModel):
    timestamp: datetime
    value: float


class MqttLastSample(BaseModel):
    timestamp: datetime
    value: float


class MqttBinding(BaseModel):
    bind_key: str
    info: dict[str, str | int | float | bool | None]
    configured_mode: MqttBindingMode
    bind_status: MqttBindingStatus
    bound_channel: Optional[str] = None
    first_seen_at: datetime
    last_seen_at: datetime
    last_sample: MqttLastSample
    uncommitted_count: int
    uncommitted_samples: list[MqttBufferedSample]


class MqttBindingPage(BaseModel):
    items: list[MqttBinding]
    total: int


_ChannellistAdapter = TypeAdapter(list[Channel])
_ExpressionlistAdapter = TypeAdapter(list[Expression])
_DatatablelistAdapter = TypeAdapter(list[Datatable])
_UnitslistAdapter = TypeAdapter(list[Units])
_MetricSamplelistAdapter = TypeAdapter(list[MetricDataSample])
_SecondarySamplelistAdapter = TypeAdapter(list[SecondaryDataSample])
_LatestSampleListAdapter = TypeAdapter(list[LatestDataSample])
_MqttConnectorListAdapter = TypeAdapter(list[MqttConnector])
_MqttIngestionErrorListAdapter = TypeAdapter(list[MqttIngestionError])
_MqttPacketListAdapter = TypeAdapter(list[MqttPacket])
_ProjectDataStatisticsListAdapter = TypeAdapter(list[ProjectDataStatistics])
_DatatableCompactionStatusListAdapter = TypeAdapter(list[DatatableCompactionStatus])


class FrameFormat(enum.Enum):
    COLUMNS = "COLUMNS"
    SAMPLES = "SAMPLES"


class FileFormat(enum.Enum):
    FEATHER = "FEATHER"
    PARQUET = "PARQUET"
    CSV = "CSV"


class ChannelFormat(enum.Enum):
    CODE = "CODE"
    LABEL = "LABEL"


class AggregationMethod(enum.Enum):
    MIN = 'min'
    MAX = 'max'
    MEAN = 'mean'
    SUM = 'sum'
    COUNT = 'count'
    GREATEST = 'greatest'
    PEAK_TO_PEAK = 'peak-to-peak'


SHORTHAND_INTERVALS = {'year', 'month',
                       'week', 'day', 'hour', 'minute', 'second'}

AggregationInterval = Union[timedelta, Literal['year',
                                               'month', 'week', 'day', 'hour', 'minute', 'second']]


class AggregationOptions(BaseModel):
    method: AggregationMethod
    interval: AggregationInterval
    rolling: bool = False


class DataRequestFilterCondition(BaseModel):
    match_on: Literal['label', 'code', 'unit-code', 'unit-label']
    pattern: str


class DataRequestFilterValue(BaseModel):
    gt: Optional[float] = None
    gte: Optional[float] = None
    lt: Optional[float] = None
    lte: Optional[float] = None
    eq: Optional[float] = None
    neq: Optional[float] = None


class DataRequestFilter(BaseModel):
    value: DataRequestFilterValue
    condition: Optional[DataRequestFilterCondition] = None


class DataRequestFilterOptions(BaseModel):
    exclude: list[DataRequestFilter]


class GetStatusRequestResponse(BaseModel):
    class GetDataRequestStatusCompletedResult(BaseModel):
        class ResultMetadata(BaseModel):
            first_timestamp: Optional[datetime] = None
        result_url: str
        expires_at: datetime
        mime_type: str
        file_size: int
        metadata: ResultMetadata

    request_id: str
    status_code: int
    message: str
    requested_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Optional["GetStatusRequestResponse.GetDataRequestStatusCompletedResult"] = None


class Healthcheck(BaseModel):
    status: str


class MercutoDataService:
    def __init__(self, client: 'MercutoClient', path: str = '/v2/data') -> None:
        self._client = client
        self._path = path

    def healthcheck(self) -> Healthcheck:
        r = self._client.request(f"{self._path}/healthcheck", "GET")
        return Healthcheck.model_validate_json(r.text)

    def refresh_continuous_aggregates(self) -> None:
        """
        Request a refresh of continuous aggregates on all tables
        """
        self._client.request(f"{self._path}/meta/refresh-aggregates", "POST")

    """
    Channels
    """

    def list_channels(self, project: str, classification: Optional[ChannelClassification] = None,
                      aggregate: Optional[str] = None, metric: Optional[str] = None,
                      show_hidden: bool = False) -> list[Channel]:
        params: dict[str, Any] = {
            'project': project,
            'limit': 100,
            'offset': 0,
            'show_hidden': show_hidden,
        }
        if classification:
            params['classification'] = classification.value
        if aggregate:
            params['aggregate'] = aggregate
        if metric:
            params['metric'] = metric

        all_channels: list[Channel] = []
        while True:
            r = self._client.request(
                f'{self._path}/channels', 'GET', params=params)

            channels = _ChannellistAdapter.validate_json(r.text)
            all_channels.extend(channels)
            if len(channels) < params['limit']:
                break
            params['offset'] += params['limit']
        return all_channels

    def get_channel(self, code: str) -> Optional[Channel]:
        r = self._client.request(
            f'{self._path}/channels/{code}', 'GET', raise_for_status=False)
        if r.status_code == 404:
            return None
        raise_for_response(r)
        return Channel.model_validate_json(r.text)

    def update_channel(self, code: str, label: Optional[str] = None, units: Optional[str] = None,
                       metric: Optional[str] = None, multiplier: Optional[float] = None,
                       offset: Optional[float] = None, sampling_period: Optional[timedelta] = None,
                       is_wallclock_interval: Optional[bool] = None,
                       burstable: Optional[bool] = None) -> Channel:
        payload: PayloadType = {}
        if label is not None:
            payload['label'] = label
        if units is not None:
            payload['units'] = units
        if metric is not None:
            payload['metric'] = metric
        if multiplier is not None:
            payload['multiplier'] = multiplier
        if offset is not None:
            payload['offset'] = offset
        if sampling_period is not None:
            payload['sampling_period'] = serialise_timedelta(sampling_period)
        if is_wallclock_interval is not None:
            payload['is_wallclock_interval'] = is_wallclock_interval
        if burstable is not None:
            payload['burstable'] = burstable

        r = self._client.request(
            f'{self._path}/channels/{code}', 'PATCH', json=payload)
        return Channel.model_validate_json(r.text)

    def delete_channel(self, code: str) -> bool:
        r = self._client.request(f'{self._path}/channels/{code}', 'DELETE')
        return r.status_code == 204

    def create_channel(self, project: str,
                       label: str,
                       classification: ChannelClassification = ChannelClassification.SECONDARY,
                       sampling_period: Optional[timedelta] = None,
                       multiplier: float = 1.0, offset: float = 0.0,
                       value_range_min: Optional[float] = None, value_range_max: Optional[float] = None,
                       delta_max: Optional[float] = None,
                       units: Optional[str] = None,
                       aggregate: Optional[str] = None,
                       source: Optional[str] = None,
                       metric: Optional[str] = None,
                       is_wallclock_interval: bool = True,
                       burstable: bool = False,
                       datatable: Optional[str] = None,
                       datatable_column_label: Optional[str] = None) -> Channel:
        payload: PayloadType = {
            'project': project,
            'label': label,
            'classification': classification.value,
            'multiplier': multiplier,
            'offset': offset,
            'is_wallclock_interval': is_wallclock_interval,
            'burstable': burstable,
        }
        if datatable is not None:
            payload['datatable'] = datatable
        if datatable_column_label is not None:
            payload['datatable_column_label'] = datatable_column_label
        if sampling_period is not None:
            payload['sampling_period'] = serialise_timedelta(sampling_period)
        if value_range_min is not None:
            payload['value_range_min'] = value_range_min
        if value_range_max is not None:
            payload['value_range_max'] = value_range_max
        if delta_max is not None:
            payload['delta_max'] = delta_max
        if units is not None:
            payload['units'] = units
        if aggregate is not None:
            payload['aggregate'] = aggregate
        if source is not None:
            payload['source'] = source
        if metric is not None:
            payload['metric'] = metric

        r = self._client.request(f'{self._path}/channels', 'PUT', json=payload)
        return Channel.model_validate_json(r.text)

    """
    Expressions
    """

    def create_expression(
        self,
        project: str,
        label: str,
        expression: str,
        units: Optional[str] = None,
        aggregate: Optional[str] = None,
        metric: Optional[str] = None,
        source: Optional[str] = None
    ) -> Expression:
        payload: PayloadType = {
            "project": project,
            "label": label,
            "expression": expression,
        }
        if units is not None:
            payload["units"] = units
        if aggregate is not None:
            payload["aggregate"] = aggregate
        if metric is not None:
            payload["metric"] = metric
        if source is not None:
            payload["source"] = source

        r = self._client.request(
            f'{self._path}/expressions', 'PUT', json=payload)
        return Expression.model_validate_json(r.text)

    def list_expressions(self, project: str) -> list[Expression]:
        r = self._client.request(
            f'{self._path}/expressions', 'GET', params={"project": project})
        return _ExpressionlistAdapter.validate_json(r.text)

    def update_expression(self, code: str, expression: str) -> Expression:
        r = self._client.request(
            f'{self._path}/expressions/{code}', 'PATCH', json={"expression": expression})
        return Expression.model_validate_json(r.text)

    def delete_expression(self, code: str) -> bool:
        r = self._client.request(f'{self._path}/expressions/{code}', 'DELETE')
        return r.status_code == 202

    """
    Datatables
    """

    def create_datatable(self, project: str, name: str, sampling_period: timedelta, column_labels: Collection[str]) -> Datatable:
        payload: PayloadType = {
            "project": project,
            "name": name,
            "sampling_period": serialise_timedelta(sampling_period),
            "column_labels": list(column_labels),
        }
        r = self._client.request(
            f'{self._path}/datatables', 'PUT', json=payload)
        return Datatable.model_validate_json(r.text)

    def list_datatables(self, project: str) -> list[Datatable]:
        datatables: list[Datatable] = []
        params: dict[str, Any] = {
            "project": project,
            "limit": 100,
            "offset": 0,
        }
        while True:
            r = self._client.request(
                f'{self._path}/datatables', 'GET', params=params)

            batch = _DatatablelistAdapter.validate_json(r.text)
            datatables.extend(batch)
            if len(batch) < params["limit"]:
                break
            params["offset"] += params["limit"]
        return datatables

    def get_datatable(self, code: str) -> Optional[Datatable]:
        r = self._client.request(
            f'{self._path}/datatables/{code}', 'GET', raise_for_status=False)
        if r.status_code == 404:
            return None
        raise_for_response(r)
        return Datatable.model_validate_json(r.text)

    def update_datatable(self, code: str, name: str, columns: Collection[DatatableColumn],
                         new_columns: Optional[Collection[NewDatatableColumn]] = None) -> Datatable:
        """
        Replace a datatable's name and column mapping. `columns` must list every existing column to keep;
        `new_columns` creates new channels for the given column labels.
        """
        payload: dict[str, Any] = {
            "name": name,
            "columns": [c.model_dump(mode='json') for c in columns],
        }
        if new_columns is not None:
            payload["new_columns"] = [c.model_dump(mode='json') for c in new_columns]
        r = self._client.request(
            f'{self._path}/datatables/{code}', 'PATCH', json=payload)
        return Datatable.model_validate_json(r.text)

    """
    Units
    """

    def list_units(self) -> list[Units]:
        r = self._client.request(f'{self._path}/units', 'GET')
        return _UnitslistAdapter.validate_json(r.text)

    """
    Requests
    """

    def create_request(
        self,
        start_time: datetime,
        end_time: datetime,
        project: Optional[str] = None,
        channels: Optional[Collection[str]] = None,
        classification: Optional[ChannelClassification] = None,
        frame_format: FrameFormat = FrameFormat.SAMPLES,
        file_format: FileFormat = FileFormat.PARQUET,
        channel_format: ChannelFormat = ChannelFormat.CODE,
        aggregation: Optional[AggregationOptions] = None,
        filter: Optional[DataRequestFilterOptions] = None,
        timeout: float = 0
    ) -> GetStatusRequestResponse:
        if timeout > 20:
            timeout = 20  # Cap timeout to 20 seconds

        if channels is None and classification is None:
            raise ValueError("Must supply either channels or classification.")

        payload: PayloadType = {
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "frame_format": frame_format.value,
            "file_format": file_format.value,
            "channel_format": channel_format.value,
        }

        if project:
            payload["project"] = project

        if channels:
            payload["channels"] = list(channels)

        if classification:
            payload["classification"] = classification.value

        if aggregation is not None:
            payload["aggregation"] = aggregation.model_dump(mode='json')

        if filter is not None:
            payload["filter"] = filter.model_dump(mode='json', exclude_none=True)

        r = self._client.request(
            f'{self._path}/requests', 'POST',
            json=payload,
            params={"timeout": timeout}
        )
        return GetStatusRequestResponse.model_validate_json(r.text)

    def get_request(self, request_id: str) -> GetStatusRequestResponse:
        r = self._client.request(f'{self._path}/requests/{request_id}', 'GET')
        return GetStatusRequestResponse.model_validate_json(r.text)

    """
    Request Helpers
    """

    def load_presigned_url(
        self,
        start_time: datetime,
        end_time: datetime,
        project: Optional[str] = None,
        channels: Optional[Collection[str]] = None,
        classification: Optional[ChannelClassification] = None,
        frame_format: FrameFormat = FrameFormat.SAMPLES,
        file_format: FileFormat = FileFormat.PARQUET,
        channel_format: ChannelFormat = ChannelFormat.CODE,
        aggregation: Optional[AggregationOptions] = None,
        filter: Optional[DataRequestFilterOptions] = None,
        poll_interval: float = 0.25,
        timeout: int = 60
    ) -> str:
        """
        Request a presigned download URL for data and poll until ready.

        Returns:
            The presigned result_url as a string.
        Raises:
            MercutoHTTPException, MercutoClientException on error or timeout.
        """

        result = self.load_data_request(
            start_time=start_time,
            end_time=end_time,
            project=project,
            channels=channels,
            classification=classification,
            frame_format=frame_format,
            file_format=file_format,
            channel_format=channel_format,
            aggregation=aggregation,
            filter=filter,
            poll_interval=poll_interval,
            timeout=timeout
        )
        return result.result_url

    def load_data_request(
        self,
        start_time: datetime,
        end_time: datetime,
        project: Optional[str] = None,
        channels: Optional[Collection[str]] = None,
        classification: Optional[ChannelClassification] = None,
        frame_format: FrameFormat = FrameFormat.SAMPLES,
        file_format: FileFormat = FileFormat.PARQUET,
        channel_format: ChannelFormat = ChannelFormat.CODE,
        aggregation: Optional[AggregationOptions] = None,
        filter: Optional[DataRequestFilterOptions] = None,
        poll_interval: float = 0.25,
        timeout: int = 60
    ) -> GetStatusRequestResponse.GetDataRequestStatusCompletedResult:
        """
        Request a presigned download URL for data and poll until ready.

        Returns:
            The GetStatusRequestResponse
        Raises:
            MercutoHTTPException, MercutoClientException on error or timeout.
        """

        # Start the request, using poll_interval as the initial timeout
        status = self.create_request(
            project=project,
            channels=channels,
            start_time=start_time,
            end_time=end_time,
            classification=classification,
            frame_format=frame_format,
            file_format=file_format,
            channel_format=channel_format,
            timeout=poll_interval,
            aggregation=aggregation,
            filter=filter
        )
        request_id = status.request_id

        # If already complete, return immediately
        if status.status_code == 200 and status.result and status.result.result_url:
            return status.result
        if status.status_code >= 400:
            raise MercutoHTTPException(status.message, status.status_code)

        # Otherwise, poll for completion
        start_poll = time.time()
        while True:
            status = self.get_request(request_id)
            if status.status_code == 200 and status.result and status.result.result_url:
                return status.result
            if status.status_code >= 400:
                raise MercutoHTTPException(status.message, status.status_code)
            if time.time() - start_poll > timeout:
                raise MercutoClientException(
                    "Timed out waiting for presigned url.")
            time.sleep(poll_interval)

    """
    Samples
    """

    def insert_secondary_samples(
        self,
        project: str,
        samples: Collection[SecondaryDataSample]
    ) -> None:
        """
        Insert secondary samples.
        """
        for batch in batched(samples, 5000):
            payload = _SecondarySamplelistAdapter.dump_python(
                list(batch), mode='json')
            self._client.request(
                f'{self._path}/samples/secondary', 'PUT', json=payload, params={"project": project}
            )

            # No return value, 202 accepted

    def insert_metric_samples(
        self,
        project: str,
        samples: Collection[MetricDataSample]
    ) -> None:
        """
        Insert metric samples.
        """
        for batch in batched(samples, 5000):
            payload = _MetricSamplelistAdapter.dump_python(
                list(batch), mode='json')
            self._client.request(
                f'{self._path}/samples/metric', 'PUT', json=payload, params={"project": project}
            )

        # No return value, 202 accepted

    def load_secondary_samples(
        self,
        channels: Collection[str],
        start_time: datetime,
        end_time: datetime,
        limit: int = 100
    ) -> list[SecondaryDataSample]:
        """
        Load up to 100 secondary samples.
        """
        params: PayloadType = {
            "channels": list(channels),
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "limit": limit
        }
        r = self._client.request(
            f'{self._path}/samples/secondary', 'GET', params=params
        )

        return _SecondarySamplelistAdapter.validate_json(r.text)

    def load_metric_samples(
        self,
        channels: Optional[Collection[str]] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        events: Optional[Collection[str]] = None,
        project: Optional[str] = None,
        limit: int = 100
    ) -> list[MetricDataSample]:
        """
        Load up to 100 metric samples.
        """
        params: PayloadType = {
            "limit": limit
        }
        if project is not None:
            params["project"] = project
        if channels is not None:
            params["channels"] = list(channels)
        if start_time is not None:
            params["start_time"] = start_time.isoformat()
        if end_time is not None:
            params["end_time"] = end_time.isoformat()
        if events is not None:
            params["event"] = list(events)
        r = self._client.request(
            f'{self._path}/samples/metric', 'GET', params=params
        )

        return _MetricSamplelistAdapter.validate_json(r.text)

    def load_metric_sample(self, channel: str, event: str) -> Optional[float]:
        """
        Load a single metric sample for a specific channel and event.
        """
        samples = self.load_metric_samples([channel], events=[event])
        return samples[0].value if samples else None

    def delete_metric_samples(self, project: str, event: str, channels: Optional[Collection[str]] = None) -> None:
        params: PayloadType = {"project": project, "event": event}
        self._client.request(
            f'{self._path}/samples/metric', 'DELETE', params=params,
            json=list(channels) if channels is not None else None
        )

    def delete_secondary_samples(self, channels: Collection[str], start_time: datetime, end_time: datetime) -> None:
        params: PayloadType = {
            "channels": list(channels),
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
        }
        self._client.request(
            f'{self._path}/samples/secondary', 'DELETE', params=params
        )

    def upload_file(self, project: str, datatable: str, file: str | bytes | TextIO | BinaryIO,
                    filename: Optional[str] = None,
                    timezone: Optional[str] = None) -> None:
        if isinstance(file, str):
            ctx = open(file, 'rb')
            filename = filename or os.path.basename(file)
        else:
            ctx = nullcontext(file)  # type: ignore
            filename = filename or 'file.dat'

        params: PayloadType = {
            "project": project,
            "datatable": datatable,
        }
        if timezone is not None:
            params["timezone"] = timezone

        with ctx as f:
            self._client.request(f'{self._path}/files/upload/small', 'PUT',
                                 params=params,
                                 files={'file': (filename, f, 'text/csv')})

    def get_latest_samples(self, project: str) -> list[LatestDataSample]:
        """
        Latest sample of each SECONDARY, EVENT_METRIC and PRIMARY_EVENT_AGGREGATE channel in a project.
        """
        r = self._client.request(
            f'{self._path}/statistics/latest-samples', 'GET', params={"project": project}
        )

        return _LatestSampleListAdapter.validate_json(r.text)

    def list_project_data_statistics(self) -> list[ProjectDataStatistics]:
        r = self._client.request(
            f'{self._path}/statistics/project-data-statistics', 'GET'
        )
        return _ProjectDataStatisticsListAdapter.validate_json(r.text)

    """
    Bursts
    """

    def list_burst_packets(self, project: str, channels: Optional[Collection[str]] = None,
                           start_time: Optional[datetime] = None, end_time: Optional[datetime] = None,
                           limit: int = 50, offset: int = 0,
                           sort_by: Literal['sample_timestamp', 'created_at'] = 'sample_timestamp',
                           ascending: bool = False) -> BurstPacketPage:
        params: PayloadType = {
            "project": project,
            "limit": limit,
            "offset": offset,
            "sort_by": sort_by,
            "ascending": ascending,
        }
        if channels is not None:
            params["channels"] = list(channels)
        if start_time is not None:
            params["start_time"] = start_time.isoformat()
        if end_time is not None:
            params["end_time"] = end_time.isoformat()
        r = self._client.request(f'{self._path}/burst', 'GET', params=params)
        return BurstPacketPage.model_validate_json(r.text)

    @staticmethod
    def _burst_packet_params(code: Optional[str], channel: Optional[str],
                             sample_timestamp: Optional[datetime]) -> PayloadType:
        """A packet is identified by either its `code`, or its `channel` and `sample_timestamp`."""
        params: PayloadType = {}
        if code is not None:
            params["code"] = code
        if channel is not None:
            params["channel"] = channel
        if sample_timestamp is not None:
            params["sample_timestamp"] = sample_timestamp.isoformat()
        return params

    def get_burst_packet(self, code: Optional[str] = None, channel: Optional[str] = None,
                         sample_timestamp: Optional[datetime] = None) -> BurstPacketDetail:
        r = self._client.request(f'{self._path}/burst/packet', 'GET',
                                 params=self._burst_packet_params(code, channel, sample_timestamp))
        return BurstPacketDetail.model_validate_json(r.text)

    def delete_burst_packet(self, code: Optional[str] = None, channel: Optional[str] = None,
                            sample_timestamp: Optional[datetime] = None) -> None:
        self._client.request(f'{self._path}/burst/packet', 'DELETE',
                             params=self._burst_packet_params(code, channel, sample_timestamp))

    """
    Compaction
    """

    def compact_all_datatables(self) -> None:
        self._client.request(f'{self._path}/meta/compact-all', 'POST')

    def compact_datatable(self, datatable: str) -> None:
        self._client.request(f'{self._path}/meta/compact/{datatable}', 'POST')

    def list_compaction_status(self, limit: int = 100, offset: int = 0) -> list[DatatableCompactionStatus]:
        r = self._client.request(f'{self._path}/meta/compaction-status', 'GET',
                                 params={"limit": limit, "offset": offset})
        return _DatatableCompactionStatusListAdapter.validate_json(r.text)

    def update_compaction_status(self, datatable: str, compaction_enabled: Optional[bool] = None,
                                 compaction_overrides: Optional[Collection[CompactionErrorType]] = None
                                 ) -> DatatableCompactionStatus:
        payload: PayloadType = {}
        if compaction_enabled is not None:
            payload["compaction_enabled"] = compaction_enabled
        if compaction_overrides is not None:
            payload["compaction_overrides"] = [o.value for o in compaction_overrides]
        r = self._client.request(f'{self._path}/meta/compaction-status/{datatable}', 'PATCH', json=payload)
        return DatatableCompactionStatus.model_validate_json(r.text)

    """
    MQTT Connectors
    """

    def list_mqtt_connectors(self, project: str) -> list[MqttConnector]:
        r = self._client.request(
            f'{self._path}/connectors/mqtt', 'GET', params={"project": project}
        )
        return _MqttConnectorListAdapter.validate_json(r.text)

    def list_mqtt_errors(self, project: str) -> list[MqttIngestionError]:
        r = self._client.request(
            f'{self._path}/connectors/mqtt-errors', 'GET', params={"project": project}
        )
        return _MqttIngestionErrorListAdapter.validate_json(r.text)

    def list_mqtt_packets(self, project: str, connector_code: Optional[str] = None) -> list[MqttPacket]:
        """Recently received MQTT packets for a project, for debugging connector ingestion."""
        params: PayloadType = {"project": project}
        if connector_code is not None:
            params["connector_code"] = connector_code
        r = self._client.request(
            f'{self._path}/connectors/mqtt-packets', 'GET', params=params
        )
        return _MqttPacketListAdapter.validate_json(r.text)

    def get_mqtt_connector(self, code: str) -> Optional[MqttConnector]:
        r = self._client.request(
            f'{self._path}/connectors/mqtt/{code}', 'GET', raise_for_status=False
        )
        if r.status_code == 404:
            return None
        raise_for_response(r)
        return MqttConnector.model_validate_json(r.text)

    def create_mqtt_connector(self, project: str, name: str, broker_url: str, username: str,
                              password: str, topic: str,
                              connector_type: MqttConnectorType = MqttConnectorType.WORLDSENSING,
                              broker_port: int = 8883, use_tls: bool = True,
                              enabled: bool = True) -> MqttConnector:
        payload: PayloadType = {
            "project": project,
            "name": name,
            "connector_type": connector_type.value,
            "broker_url": broker_url,
            "broker_port": broker_port,
            "use_tls": use_tls,
            "username": username,
            "password": password,
            "topic": topic,
            "enabled": enabled,
        }
        r = self._client.request(
            f'{self._path}/connectors/mqtt', 'PUT', json=payload
        )
        return MqttConnector.model_validate_json(r.text)

    def update_mqtt_connector(self, code: str, name: Optional[str] = None,
                              broker_url: Optional[str] = None, broker_port: Optional[int] = None,
                              use_tls: Optional[bool] = None, username: Optional[str] = None,
                              password: Optional[str] = None, topic: Optional[str] = None,
                              enabled: Optional[bool] = None) -> MqttConnector:
        payload: PayloadType = {}
        if name is not None:
            payload["name"] = name
        if broker_url is not None:
            payload["broker_url"] = broker_url
        if broker_port is not None:
            payload["broker_port"] = broker_port
        if use_tls is not None:
            payload["use_tls"] = use_tls
        if username is not None:
            payload["username"] = username
        if password is not None:
            payload["password"] = password
        if topic is not None:
            payload["topic"] = topic
        if enabled is not None:
            payload["enabled"] = enabled
        r = self._client.request(
            f'{self._path}/connectors/mqtt/{code}', 'PATCH', json=payload
        )
        return MqttConnector.model_validate_json(r.text)

    def delete_mqtt_connector(self, code: str) -> bool:
        r = self._client.request(
            f'{self._path}/connectors/mqtt/{code}', 'DELETE'
        )
        return r.status_code == 204

    """
    MQTT Bindings
    """

    def list_mqtt_bindings(self, project: str, search: Optional[str] = None,
                           sort_by: MqttBindingSort = MqttBindingSort.LAST_SAMPLE, ascending: bool = False,
                           exclude_binding_mode: Optional[Collection[MqttBindingMode]] = None,
                           exclude_bind_status: Optional[Collection[MqttBindingStatus]] = None,
                           limit: int = 100, offset: int = 0) -> MqttBindingPage:
        params: PayloadType = {
            'project': project,
            'sort_by': sort_by.value,
            'ascending': ascending,
            'limit': limit,
            'offset': offset,
        }
        if search is not None:
            params['search'] = search
        if exclude_binding_mode:
            params['exclude_binding_mode'] = [m.value for m in exclude_binding_mode]
        if exclude_bind_status:
            params['exclude_bind_status'] = [s.value for s in exclude_bind_status]
        r = self._client.request(
            f'{self._path}/connectors/mqtt-bindings', 'GET', params=params
        )
        return MqttBindingPage.model_validate_json(r.text)

    def delete_mqtt_binding(self, project: str, bind_key: str) -> None:
        self._client.request(
            f'{self._path}/connectors/mqtt-bindings', 'DELETE',
            params={'project': project, 'bind_key': bind_key}
        )

    def update_mqtt_binding(self, project: str, bind_key: str, mode: MqttBindingMode,
                            destination_channel: Optional[str] = None) -> MqttBinding:
        payload: PayloadType = {
            'project': project,
            'mode': mode.value,
        }
        if destination_channel is not None:
            payload['destination_channel'] = destination_channel
        encoded_bind_key = quote(bind_key, safe='')
        r = self._client.request(
            f'{self._path}/connectors/mqtt-bindings/{encoded_bind_key}', 'PATCH', json=payload
        )
        return MqttBinding.model_validate_json(r.text)
