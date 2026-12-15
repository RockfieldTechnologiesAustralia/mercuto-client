import os
from datetime import timedelta
from typing import TYPE_CHECKING, Annotated, Literal, Optional

from pydantic import Field, TypeAdapter

if TYPE_CHECKING:
    from ..client import MercutoClient

from datetime import datetime

from ..exceptions import MercutoHTTPException
from . import PayloadType
from ._util import BaseModel

CameraType = Literal['BOSCH', 'DIRECT_RTSP', 'STATIC', 'ROCKFIELD-CAMERA-SERVER', 'ROCKFIELD-CAMERA-SERVER-VERSION-2',
                     'VIDAR', 'MBS']
# Camera types that can be created or updated through the API.
CameraInType = Literal['BOSCH', 'DIRECT_RTSP', 'STATIC', 'ROCKFIELD-CAMERA-SERVER-VERSION-2']


class Image(BaseModel):
    code: str
    project: str
    mime_type: str
    size_bytes: int
    name: str
    access_url: str
    access_expires: datetime
    created_at: datetime
    camera: Optional[str] = None
    timestamp: Optional[datetime] = None
    event: Optional[str] = None
    alarm_log: Optional[str] = None
    thumbnail_url: Optional[str] = None


class Video(BaseModel):
    code: str
    project: str
    start_time: datetime
    end_time: datetime

    mime_type: str
    size_bytes: int
    name: str

    access_url: str
    access_expires: datetime
    created_at: datetime

    event: Optional[str] = None
    camera: Optional[str] = None
    alarm_log: Optional[str] = None
    thumbnail_url: Optional[str] = None


class _VideoUploadInitializeResponse(BaseModel):
    request_id: str
    presigned_put_url: str
    presigned_url_expires: datetime


class Healthcheck(BaseModel):
    status: str


class CameraTrigger(BaseModel):
    """Collects video for an event when `trigger_channel` crosses a threshold during the event."""
    trigger_channel: str
    trigger_type: Literal['threshold'] = 'threshold'
    pre_interval: timedelta = timedelta(seconds=10)
    post_interval: timedelta = timedelta(seconds=10)
    enabled: bool = True
    trigger_greater_than: Optional[float] = None
    trigger_less_than: Optional[float] = None
    relative_to_peak_time: bool = True


class AlarmCameraTrigger(BaseModel):
    """Collects video when a new alarm log is raised for `alarm_code`."""
    alarm_code: str
    trigger_type: Literal['alarm'] = 'alarm'
    pre_interval: timedelta = timedelta(seconds=10)
    post_interval: timedelta = timedelta(seconds=10)
    enabled: bool = True


AnyCameraTrigger = Annotated[CameraTrigger | AlarmCameraTrigger, Field(discriminator='trigger_type')]


class SSHTunnel(BaseModel):
    address: str
    port: int
    username: str


class Camera(BaseModel):
    """A camera. Credentials (passwords, keys) are never returned by the server."""
    code: str
    project: str
    label: Optional[str]
    triggers: list[AnyCameraTrigger]
    camera_type: CameraType
    encode_timestamp: bool
    encode_blur: bool
    blur_steps: Optional[int] = None
    blur_sigma: Optional[float] = None
    timezone: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    ssh_tunnel: Optional[SSHTunnel] = None
    # Type-specific fields
    camera_ip: Optional[str] = None
    camera_port: Optional[int] = None
    camera_username: Optional[str] = None
    camera_serial: Optional[str] = None
    rtsp_url: Optional[str] = None
    static_file_path: Optional[str] = None
    mbs_serial_number: Optional[str] = None
    mbs_server_uri: Optional[str] = None
    mbs_server_username: Optional[str] = None


# --- TypeAdapters for lists ---
_ImagelistAdapter = TypeAdapter(list[Image])
_VideolistAdapter = TypeAdapter(list[Video])
_CameralistAdapter = TypeAdapter(list[Camera])
_TriggerListAdapter = TypeAdapter(list[AnyCameraTrigger])


class MercutoMediaService:
    def __init__(self, client: 'MercutoClient', path: str = '/media') -> None:
        self._client = client
        self._path = path

    def healthcheck(self) -> Healthcheck:
        r = self._client.request(f"{self._path}/healthcheck", "GET")
        return Healthcheck.model_validate_json(r.text)

    # --- Images ---

    def list_images(self, project: str,
                    camera: Optional[str] = None,
                    event: Optional[str] = None,
                    start_time: Optional[datetime] = None,
                    end_time: Optional[datetime] = None,
                    limit: int = 10,
                    offset: int = 0,
                    ascending: bool = True,
                    alarm_log: Optional[str] = None) -> list[Image]:
        params: PayloadType = {
            'project': project,
            'limit': limit,
            'offset': offset,
            'ascending': ascending
        }
        if camera is not None:
            params["camera"] = camera
        if event is not None:
            params["event"] = event
        if alarm_log is not None:
            params["alarm_log"] = alarm_log
        if start_time is not None:
            if start_time.tzinfo is None:
                raise ValueError("start_time must be timezone-aware")
            params["start_time"] = start_time.isoformat()
        if end_time is not None:
            if end_time.tzinfo is None:
                raise ValueError("end_time must be timezone-aware")
            params["end_time"] = end_time.isoformat()
        r = self._client.request(f"{self._path}/images", "GET", params=params)
        return _ImagelistAdapter.validate_json(r.text)

    def get_image(self, image_code: str) -> Image:
        r = self._client.request(f"{self._path}/images/{image_code}", "GET")
        return Image.model_validate_json(r.text)

    def delete_image(self, image_code: str) -> None:
        self._client.request(f"{self._path}/images/{image_code}", "DELETE")

    def upload_image(self, filename: str, project: str,
                     camera: Optional[str] = None,
                     timestamp: Optional[datetime] = None,
                     event: Optional[str] = None,
                     filedata: Optional[bytes] = None,
                     alarm_log: Optional[str] = None) -> Image:
        """
        Upload an image to the media service.
        Provide either filename (path to file) or filedata (bytes of file) + filename (reference only).
        """
        params: PayloadType = {
            'project': project
        }
        if camera is not None:
            params["camera"] = camera
        if timestamp is not None:
            if timestamp.tzinfo is None:
                raise ValueError("timestamp must be timezone-aware")
            params["timestamp"] = timestamp.isoformat()
        if event is not None:
            params["event"] = event
        if alarm_log is not None:
            params["alarm_log"] = alarm_log

        if filedata is not None:
            from io import BytesIO
            r = self._client.request(
                f"{self._path}/images", "PUT", params=params, files={'file': (filename, BytesIO(filedata))})
            return Image.model_validate_json(r.text)
        else:
            with open(filename, 'rb') as f:
                r = self._client.request(
                    f"{self._path}/images", "PUT", params=params, files={'file': f})
        return Image.model_validate_json(r.text)

    # --- Videos ---

    def list_videos(self, project: str,
                    camera: Optional[str] = None,
                    event: Optional[str | list[str]] = None,
                    start_time: Optional[datetime] = None,
                    end_time: Optional[datetime] = None,
                    limit: int = 10,
                    offset: int = 0,
                    ascending: bool = True,
                    alarm_log: Optional[str] = None) -> list[Video]:
        params: PayloadType = {
            'project': project,
            'limit': limit,
            'offset': offset,
            'ascending': ascending
        }
        if camera is not None:
            params["camera"] = camera
        if event is not None:
            params["event"] = event
        if alarm_log is not None:
            params["alarm_log"] = alarm_log
        if start_time is not None:
            if start_time.tzinfo is None:
                raise ValueError("start_time must be timezone-aware")
            params["start_time"] = start_time.isoformat()
        if end_time is not None:
            if end_time.tzinfo is None:
                raise ValueError("end_time must be timezone-aware")
            params["end_time"] = end_time.isoformat()
        r = self._client.request(f"{self._path}/videos", "GET", params=params)
        return _VideolistAdapter.validate_json(r.text)

    def get_video(self, video_code: str) -> Video:
        r = self._client.request(f"{self._path}/videos/{video_code}", "GET")
        return Video.model_validate_json(r.text)

    def upload_video(self, filename: str, project: str,
                     start_time: datetime,
                     end_time: datetime,
                     camera: Optional[str] = None,
                     event: Optional[str] = None) -> str:
        """
        Upload a video file to the media service.
        This is a multi-step process.
        First, the request is initialized to get an upload URL.
        Then, the file is uploaded to the provided URL.
        Finally, the upload is finalized.

        :returns: A request ID used to track the status of the uploaded video processing. Pass this to the /requests/{request_id} endpoint
        to check the status and get the video_id once processing is complete.
        """
        import mimetypes
        mime_type = mimetypes.guess_type(filename, strict=False)[0]
        if mime_type is None:
            raise ValueError(
                f"Could not determine MIME type for file: {filename}")
        extension = mimetypes.guess_extension(mime_type, strict=False)
        if extension is None or extension.lower() not in {'.mp4', '.avi', '.mov', '.mkv'}:
            raise ValueError(f"Unsupported video MIME type: {mime_type}")
        if start_time.tzinfo is None or end_time.tzinfo is None:
            raise ValueError("start_time and end_time must be timezone-aware")

        # 1. Make the initialize upload request
        init_payload: PayloadType = {
            'start_time': start_time.isoformat(),
            'end_time': end_time.isoformat(),
            'mime_type': mime_type,
            'filename': os.path.basename(filename)
        }
        if camera is not None:
            init_payload['camera'] = camera
        if event is not None:
            init_payload['event'] = event
        init_request = self._client.request(f"{self._path}/videos", "POST", json=init_payload,
                                            params={'project': project, 'action': 'initialize'})
        init_request_response = _VideoUploadInitializeResponse.model_validate_json(
            init_request.text)

        # 2. Upload the video file
        with open(filename, 'rb') as f:
            resp = self._client.session().put(init_request_response.presigned_put_url,
                                              data=f, verify=self._client.verify_ssl)
            if not resp.ok:
                raise MercutoHTTPException(
                    f"Video upload failed: {resp.text}", resp.status_code)

        # 3. Finalize the upload
        self._client.request(f"{self._path}/videos", "POST", params={
            'project': project,
            'action': 'commit',
            'request_id': init_request_response.request_id
        })

        return init_request_response.request_id

    # --- Cameras ---
    def list_cameras(self, project: str) -> list[Camera]:
        r = self._client.request(
            f"{self._path}/cameras", "GET", params={'project': project})
        return _CameralistAdapter.validate_json(r.text)

    def get_camera(self, camera_code: str) -> Camera:
        r = self._client.request(
            f"{self._path}/cameras/{camera_code}", "GET")
        return Camera.model_validate_json(r.text)

    @staticmethod
    def _camera_payload(label: str,
                        triggers: list[AnyCameraTrigger],
                        camera_type: CameraInType,
                        encode_timestamp: bool,
                        encode_blur: bool,
                        blur_steps: Optional[int],
                        blur_sigma: Optional[float],
                        tunnel_address: Optional[str],
                        tunnel_port: Optional[int],
                        tunnel_username: Optional[str],
                        tunnel_password: Optional[str],
                        tunnel_key: Optional[str],
                        camera_ip: Optional[str],
                        camera_port: Optional[int],
                        camera_username: Optional[str],
                        camera_password: Optional[str],
                        camera_serial: Optional[str],
                        rtsp_url: Optional[str],
                        timezone: Optional[str],
                        latitude: Optional[float],
                        longitude: Optional[float]) -> PayloadType:
        payload: PayloadType = {
            'label': label,
            'camera_type': camera_type,
            'encode_timestamp': encode_timestamp,
            'encode_blur': encode_blur,
            'triggers': [trigger.model_dump(mode='json') for trigger in triggers],  # type: ignore
        }
        if blur_steps is not None:
            payload['blur_steps'] = blur_steps
        if blur_sigma is not None:
            payload['blur_sigma'] = blur_sigma
        if timezone is not None:
            payload['timezone'] = timezone
        if latitude is not None:
            payload['latitude'] = latitude
        if longitude is not None:
            payload['longitude'] = longitude
        if tunnel_address is not None:
            tunnel_payload: PayloadType = {
                'address': tunnel_address,
                'port': tunnel_port,
                'username': tunnel_username,
                'password': tunnel_password,
                'key': tunnel_key
            }
            payload['ssh_tunnel'] = tunnel_payload
        if camera_ip is not None:
            payload['camera_ip'] = camera_ip
        if camera_port is not None:
            payload['camera_port'] = camera_port
        if camera_username is not None:
            payload['camera_username'] = camera_username
        if camera_password is not None:
            payload['camera_password'] = camera_password
        if camera_serial is not None:
            payload['camera_serial'] = camera_serial
        if rtsp_url is not None:
            payload['rtsp_url'] = rtsp_url
        return payload

    def create_camera(self, project: str,
                      label: str,
                      triggers: list[AnyCameraTrigger],
                      encode_timestamp: bool = True,
                      encode_blur: bool = False,
                      blur_steps: Optional[int] = None,
                      blur_sigma: Optional[float] = None,
                      tunnel_address: Optional[str] = None,
                      tunnel_port: Optional[int] = None,
                      tunnel_username: Optional[str] = None,
                      tunnel_password: Optional[str] = None,
                      tunnel_key: Optional[str] = None,
                      camera_ip: Optional[str] = None,
                      camera_port: Optional[int] = None,
                      camera_username: Optional[str] = None,
                      camera_password: Optional[str] = None,
                      camera_serial: Optional[str] = None,
                      camera_type: CameraInType = 'DIRECT_RTSP',
                      rtsp_url: Optional[str] = None,
                      timezone: Optional[str] = None,
                      latitude: Optional[float] = None,
                      longitude: Optional[float] = None) -> Camera:
        payload = self._camera_payload(
            label=label, triggers=triggers, camera_type=camera_type, encode_timestamp=encode_timestamp,
            encode_blur=encode_blur, blur_steps=blur_steps, blur_sigma=blur_sigma, tunnel_address=tunnel_address,
            tunnel_port=tunnel_port, tunnel_username=tunnel_username, tunnel_password=tunnel_password,
            tunnel_key=tunnel_key, camera_ip=camera_ip, camera_port=camera_port, camera_username=camera_username,
            camera_password=camera_password, camera_serial=camera_serial, rtsp_url=rtsp_url, timezone=timezone,
            latitude=latitude, longitude=longitude)
        r = self._client.request(
            f"{self._path}/cameras", "PUT", json=payload, params={'project': project})
        return Camera.model_validate_json(r.text)

    def update_camera(self, camera_code: str,
                      label: str,
                      triggers: list[AnyCameraTrigger],
                      camera_type: CameraInType,
                      encode_timestamp: bool = True,
                      encode_blur: bool = False,
                      blur_steps: Optional[int] = None,
                      blur_sigma: Optional[float] = None,
                      tunnel_address: Optional[str] = None,
                      tunnel_port: Optional[int] = None,
                      tunnel_username: Optional[str] = None,
                      tunnel_password: Optional[str] = None,
                      tunnel_key: Optional[str] = None,
                      remove_ssh_tunnel: bool = False,
                      camera_ip: Optional[str] = None,
                      camera_port: Optional[int] = None,
                      camera_username: Optional[str] = None,
                      camera_password: Optional[str] = None,
                      camera_serial: Optional[str] = None,
                      rtsp_url: Optional[str] = None,
                      timezone: Optional[str] = None,
                      latitude: Optional[float] = None,
                      longitude: Optional[float] = None,
                      remove_location: bool = False) -> Camera:
        """
        Replace a camera's settings and triggers.

        The SSH tunnel, location, RTSP URL and camera password are left unchanged when omitted.
        Use `remove_ssh_tunnel` or `remove_location` to clear the tunnel or location.
        """
        payload = self._camera_payload(
            label=label, triggers=triggers, camera_type=camera_type, encode_timestamp=encode_timestamp,
            encode_blur=encode_blur, blur_steps=blur_steps, blur_sigma=blur_sigma, tunnel_address=tunnel_address,
            tunnel_port=tunnel_port, tunnel_username=tunnel_username, tunnel_password=tunnel_password,
            tunnel_key=tunnel_key, camera_ip=camera_ip, camera_port=camera_port, camera_username=camera_username,
            camera_password=camera_password, camera_serial=camera_serial, rtsp_url=rtsp_url, timezone=timezone,
            latitude=latitude, longitude=longitude)
        if remove_ssh_tunnel:
            if tunnel_address is not None:
                raise ValueError("Cannot set tunnel_address and remove_ssh_tunnel together")
            payload['ssh_tunnel'] = None
        if remove_location:
            if latitude is not None or longitude is not None:
                raise ValueError("Cannot set latitude/longitude and remove_location together")
            payload['latitude'] = None
            payload['longitude'] = None
        r = self._client.request(
            f"{self._path}/cameras/{camera_code}", "PATCH", json=payload)
        return Camera.model_validate_json(r.text)

    def update_camera_triggers(self, camera_code: str, triggers: list[AnyCameraTrigger]) -> Camera:
        """Replace a camera's triggers without changing its other settings."""
        r = self._client.request(
            f"{self._path}/cameras/{camera_code}/triggers", "PATCH",
            json=_TriggerListAdapter.dump_python(triggers, mode='json'))
        return Camera.model_validate_json(r.text)

    def delete_camera(self, camera_code: str) -> None:
        self._client.request(f"{self._path}/cameras/{camera_code}", "DELETE")
