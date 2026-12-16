from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal, Optional

from pydantic import AwareDatetime, TypeAdapter

from .data import AggregationInterval, AggregationMethod

if TYPE_CHECKING:
    from ..client import MercutoClient

from . import PayloadType
from ._util import BaseModel

AlarmCategory = Literal['system', 'measurement']
AlarmLogStatus = Literal['active', 'clearing', 'resolved']


class Healthcheck(BaseModel):
    status: str


class Condition(BaseModel):
    class ConditionAggregationOption(BaseModel):
        method: AggregationMethod
        interval: AggregationInterval
    code: str
    project: str
    description: Optional[str]
    check_type: Literal['event', 'interval']

    match_on: Optional[list[str]] = None
    match_type: Optional[Literal['channel-label-pattern', 'channel-code', 'device-label-pattern',
                                 'device-type-code', 'camera-label-pattern', 'camera-code']] = None
    field: Optional[str] = None
    upper_start_threshold: Optional[float] = None
    lower_start_threshold: Optional[float] = None
    upper_end_threshold: Optional[float] = None
    lower_end_threshold: Optional[float] = None
    aggregation: Optional[ConditionAggregationOption] = None
    duration_threshold: Optional[timedelta] = None
    minimum_consecutive_samples: Optional[int] = None
    type: Literal['channel-range', 'channel-offline', 'camera-offline', 'ping-status']


class AlarmConditionGroup(BaseModel):
    same_target: Literal['none', 'exact', 'effective']
    conditions: list[Condition]


class Alarm(BaseModel):
    code: str
    project: str
    label: str
    severity: int
    category: AlarmCategory
    contact_group: Optional[str]
    check_type: Literal['event', 'interval']
    condition_groups: list[AlarmConditionGroup]
    minimum_unique_targets: int
    enabled: bool
    cooldown_period: Optional[timedelta] = None
    on_delay: Optional[timedelta] = None
    off_delay: Optional[timedelta] = None
    email_template: str


class ConditionLog(BaseModel):
    code: str
    condition: str
    created_at: AwareDatetime
    start_time: AwareDatetime
    end_time: AwareDatetime
    last_contact_at: Optional[AwareDatetime] = None

    target_code: str
    target_type: Literal['channel', 'camera', 'project']
    start_value: Optional[float] = None
    end_value: Optional[float] = None
    peak_value: Optional[float] = None
    peak_time: Optional[AwareDatetime] = None
    event: Optional[str] = None
    is_still_active: bool
    condition_settings_snapshot: Optional[dict[str, Any]] = None


class AlarmLogComment(BaseModel):
    code: str
    user_code: str
    comment: str
    created_at: AwareDatetime
    is_acknowledgement: bool


class AlarmLog(BaseModel):
    code: str
    fired_at: AwareDatetime
    active: bool
    status: AlarmLogStatus
    clears_at: Optional[AwareDatetime] = None
    notification_suppressed: bool
    acknowledged_at: Optional[AwareDatetime] = None
    event: Optional[str] = None
    severity: int
    category: AlarmCategory
    alarm: str
    start_time: AwareDatetime
    end_time: AwareDatetime
    condition_logs: list[ConditionLog]
    total_condition_logs: int
    condition_logs_version: str
    latest_comment: Optional[AlarmLogComment] = None


class MostRecentAlarmLog(BaseModel):
    code: str
    fired_at: AwareDatetime
    active: bool
    status: AlarmLogStatus
    clears_at: Optional[AwareDatetime] = None
    notification_suppressed: bool
    acknowledged_at: Optional[AwareDatetime] = None
    event: Optional[str] = None
    severity: int
    category: AlarmCategory
    alarm: Alarm
    condition_logs: list[ConditionLog]
    total_condition_logs: int
    start_time: AwareDatetime
    end_time: AwareDatetime


class AlarmCategoryCounts(BaseModel):
    category: AlarmCategory
    total_alarms: int
    total_active_alarms: int
    total_clearing_alarms: int
    total_unacknowledged_alarms: int


class ProjectAlarmSummary(BaseModel):
    project: str
    total_active_alarms: int
    total_clearing_alarms: int
    total_unacknowledged_alarms: int
    total_alarms: int
    categories: list[AlarmCategoryCounts]
    most_recent_alarm_logs: list[MostRecentAlarmLog] = []


class ChannelAlarmState(BaseModel):
    channel: str
    measurement_active_severity: Optional[int] = None
    measurement_unacknowledged_severity: Optional[int] = None
    system_active_severity: Optional[int] = None
    system_unacknowledged_severity: Optional[int] = None


class ProjectAlarmSnapshot(BaseModel):
    channels: list[ChannelAlarmState]
    recent_logs: list[AlarmLog]
    complete: bool


class EmailTemplate(BaseModel):
    code: str
    label: str
    description: str
    restricted: bool


# --- TypeAdapters for lists ---
_ConditionListAdapter = TypeAdapter(list[Condition])
_AlarmListAdapter = TypeAdapter(list[Alarm])
_ConditionLogListAdapter = TypeAdapter(list[ConditionLog])
_AlarmLogListAdapter = TypeAdapter(list[AlarmLog])
_AlarmLogCommentListAdapter = TypeAdapter(list[AlarmLogComment])
_ProjectAlarmSummaryListAdapter = TypeAdapter(list[ProjectAlarmSummary])
_EmailTemplateListAdapter = TypeAdapter(list[EmailTemplate])
_BulkAlarmsInAdapter = TypeAdapter(list[dict[str, Any]])


class MercutoAlertService:
    def __init__(self, client: 'MercutoClient', path: str = '/v2/alerts') -> None:
        self._client = client
        self._path = path

    def healthcheck(self) -> Healthcheck:
        r = self._client.request(f"{self._path}/healthcheck", "GET")
        return Healthcheck.model_validate_json(r.text)

    # --- Conditions ---
    def list_conditions(self, project: str) -> list[Condition]:
        r = self._client.request(
            f"{self._path}/conditions", "GET", params={"project": project})
        return _ConditionListAdapter.validate_json(r.text)

    def create_condition(self, /, **args: Any) -> Condition:
        r = self._client.request(f"{self._path}/conditions", "POST", json=args)
        return Condition.model_validate_json(r.text)

    def get_condition(self, condition_code: str) -> Condition:
        r = self._client.request(
            f"{self._path}/conditions/{condition_code}", "GET")
        return Condition.model_validate_json(r.text)

    def update_condition(self, condition_code: str, /, **args: Any) -> Condition:
        r = self._client.request(
            f"{self._path}/conditions/{condition_code}", "PUT", json=args)
        return Condition.model_validate_json(r.text)

    def delete_condition(self, condition_code: str) -> None:
        self._client.request(
            f"{self._path}/conditions/{condition_code}", "DELETE")
        return None

    # --- Condition Logs ---
    def list_condition_logs(self, project: str,
                            condition: Optional[str] = None,
                            start_time: Optional[datetime] = None,
                            end_time: Optional[datetime] = None,
                            alarm_log: Optional[str] = None,
                            limit: int = 100,
                            offset: int = 0) -> list[ConditionLog]:
        params: PayloadType = {"project": project, "limit": limit, "offset": offset}
        if condition is not None:
            params["condition"] = condition
        if start_time is not None:
            params["start_time"] = start_time.isoformat()
        if end_time is not None:
            params["end_time"] = end_time.isoformat()
        if alarm_log is not None:
            params["alarm_log"] = alarm_log
        r = self._client.request(
            f"{self._path}/condition-logs", "GET", params=params)
        return _ConditionLogListAdapter.validate_json(r.text)

    # --- Alarms ---
    def list_alarms(self, project: str, category: Optional[AlarmCategory] = None) -> list[Alarm]:
        params: PayloadType = {"project": project}
        if category is not None:
            params["category"] = category
        r = self._client.request(
            f"{self._path}/alarms", "GET", params=params)
        return _AlarmListAdapter.validate_json(r.text)

    def create_alarm(self, /, **args: Any) -> Alarm:
        r = self._client.request(f"{self._path}/alarms", "POST", json=args)
        return Alarm.model_validate_json(r.text)

    def get_alarm(self, alarm_code: str) -> Alarm:
        r = self._client.request(f"{self._path}/alarms/{alarm_code}", "GET")
        return Alarm.model_validate_json(r.text)

    def update_alarm(self, alarm_code: str, /, **args: Any) -> Alarm:
        r = self._client.request(
            f"{self._path}/alarms/{alarm_code}", "PUT", json=args)
        return Alarm.model_validate_json(r.text)

    def delete_alarm(self, alarm_code: str) -> None:
        self._client.request(f"{self._path}/alarms/{alarm_code}", "DELETE")
        return None

    def create_bulk_alarms(self, alarms: list[dict[str, Any]]) -> list[Alarm]:
        """
        Create several alarms, together with new conditions for them, in a single all-or-nothing request.
        Each alarm's condition groups contain full condition definitions rather than condition codes.
        """
        r = self._client.request(f"{self._path}/bulk-alarms", "POST",
                                 json=_BulkAlarmsInAdapter.dump_python(alarms, mode='json'))
        return _AlarmListAdapter.validate_json(r.text)

    # --- Alarm Logs ---
    def list_alarm_logs(self, project: str,
                        alarm: Optional[str] = None,
                        acknowledged: Literal['yes', 'no', 'any'] = 'any',
                        category: Optional[AlarmCategory] = None,
                        start_time: Optional[datetime] = None,
                        end_time: Optional[datetime] = None,
                        limit: int = 100,
                        offset: int = 0) -> list[AlarmLog]:
        params: PayloadType = {"project": project,
                               "acknowledged": acknowledged,
                               "limit": limit,
                               "offset": offset}
        if alarm is not None:
            params["alarm"] = alarm
        if category is not None:
            params["category"] = category
        if start_time is not None:
            params["start_time"] = start_time.isoformat()
        if end_time is not None:
            params["end_time"] = end_time.isoformat()
        r = self._client.request(
            f"{self._path}/alarm-logs", "GET", params=params)
        return _AlarmLogListAdapter.validate_json(r.text)

    def get_alarm_log(self, alarm_log_code: str) -> AlarmLog:
        r = self._client.request(
            f"{self._path}/alarm-logs/{alarm_log_code}", "GET")
        return AlarmLog.model_validate_json(r.text)

    def acknowledge_alarm_log(self, alarm_log_code: str, condition_logs_version: str,
                              comment: Optional[str] = None) -> AlarmLog:
        """
        Acknowledge an alarm log. `condition_logs_version` must be taken from the loaded alarm log;
        the server returns 409 if targets were added since it was loaded.
        """
        payload: PayloadType = {"condition_logs_version": condition_logs_version}
        if comment is not None:
            payload["comment"] = comment
        r = self._client.request(
            f"{self._path}/alarm-logs/{alarm_log_code}/acknowledge", "POST", json=payload)
        return AlarmLog.model_validate_json(r.text)

    def delete_alarm_log(self, alarm_log_code: str) -> None:
        self._client.request(
            f"{self._path}/alarm-logs/{alarm_log_code}", "DELETE")
        return None

    # --- Alarm Log Comments ---
    def list_alarm_log_comments(self, alarm_log_code: str, limit: int = 100, offset: int = 0) -> list[AlarmLogComment]:
        r = self._client.request(
            f"{self._path}/alarm-logs/{alarm_log_code}/comments", "GET",
            params={"limit": limit, "offset": offset})
        return _AlarmLogCommentListAdapter.validate_json(r.text)

    def create_alarm_log_comment(self, alarm_log_code: str, comment: str) -> AlarmLogComment:
        r = self._client.request(
            f"{self._path}/alarm-logs/{alarm_log_code}/comments", "POST", json={"comment": comment})
        return AlarmLogComment.model_validate_json(r.text)

    def delete_alarm_log_comment(self, alarm_log_code: str, comment_code: str) -> None:
        self._client.request(
            f"{self._path}/alarm-logs/{alarm_log_code}/comments/{comment_code}", "DELETE")
        return None

    # --- Alarm Statistics ---
    def list_project_alarm_summaries(self) -> list[ProjectAlarmSummary]:
        r = self._client.request(f"{self._path}/alarm-statistics/summary", "GET")
        return _ProjectAlarmSummaryListAdapter.validate_json(r.text)

    def get_project_alarm_snapshot(self, project: str) -> ProjectAlarmSnapshot:
        r = self._client.request(
            f"{self._path}/alarm-statistics/snapshot", "GET", params={"project": project})
        return ProjectAlarmSnapshot.model_validate_json(r.text)

    # --- Email Templates ---
    def list_email_templates(self) -> list[EmailTemplate]:
        r = self._client.request(f"{self._path}/email-templates", "GET")
        return _EmailTemplateListAdapter.validate_json(r.text)
