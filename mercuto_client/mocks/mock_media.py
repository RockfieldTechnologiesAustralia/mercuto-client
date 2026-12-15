import logging
import mimetypes
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from ..client import MercutoClient
from ..exceptions import MercutoHTTPException
from ..modules.media import AnyCameraTrigger, Camera, CameraInType, Image, MercutoMediaService, SSHTunnel, Video
from ._utility import EnforceOverridesMeta, create_data_url

logger = logging.getLogger(__name__)


class MockMercutoMediaService(MercutoMediaService, metaclass=EnforceOverridesMeta):
    def __init__(self, client: 'MercutoClient'):
        super().__init__(client=client)
        self._cameras: dict[str, Camera] = {}
        self._events: dict[str, Image] = {}
        self._videos: dict[str, Video] = {}

    def list_cameras(self, project: str) -> list[Camera]:
        return [cam for cam in self._cameras.values() if cam.project == project]

    def get_camera(self, camera_code: str) -> Camera:
        if camera_code not in self._cameras:
            raise MercutoHTTPException(f"Camera not found: {camera_code}", 404)
        return self._cameras[camera_code]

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
        code = str(uuid.uuid4())
        ssh_tunnel = None
        if tunnel_address is not None:
            if tunnel_port is None or tunnel_username is None:
                raise MercutoHTTPException("SSH tunnel requires a port and username", 422)
            ssh_tunnel = SSHTunnel(address=tunnel_address, port=tunnel_port, username=tunnel_username)
        camera = Camera(code=code, project=project, label=label, triggers=triggers, encode_timestamp=encode_timestamp,
                        encode_blur=encode_blur, blur_steps=blur_steps, blur_sigma=blur_sigma,
                        ssh_tunnel=ssh_tunnel, camera_ip=camera_ip,
                        camera_port=camera_port, camera_username=camera_username,
                        camera_serial=camera_serial, camera_type=camera_type, rtsp_url=rtsp_url,
                        timezone=timezone, latitude=latitude, longitude=longitude)
        self._cameras[code] = camera
        return camera

    def upload_image(self, filename: str, project: str,
                     camera: Optional[str] = None,
                     timestamp: Optional[datetime] = None,
                     event: Optional[str] = None,
                     filedata: Optional[bytes] = None,
                     alarm_log: Optional[str] = None) -> Image:
        code = str(uuid.uuid4())
        mime_type, _ = mimetypes.guess_type(filename, strict=False)
        if mime_type is None:
            raise ValueError("Could not determine MIME type for file")
        if mime_type not in ['image/jpeg', 'image/png', 'image/gif', 'image/bmp', 'image/tiff']:
            raise MercutoHTTPException(f"Unsupported image MIME type: {mime_type}", 400)
        if filedata is not None:
            data = filedata
        else:
            with open(filename, 'rb') as f:
                data = f.read()
        data_url = create_data_url(mime_type, data)
        now = datetime.now(timezone.utc)
        image = Image(code=code, project=project, camera=camera, timestamp=timestamp, event=event, alarm_log=alarm_log,
                      access_url=data_url, mime_type=mime_type, access_expires=now + timedelta(days=365),
                      size_bytes=len(data), name=os.path.basename(filename), created_at=now)
        self._events[code] = image
        return image

    def list_images(self, project: str,
                    camera: Optional[str] = None,
                    event: Optional[str] = None,
                    start_time: Optional[datetime] = None,
                    end_time: Optional[datetime] = None,
                    limit: int = 10,
                    offset: int = 0,
                    ascending: bool = True,
                    alarm_log: Optional[str] = None) -> list[Image]:
        results = [img for img in self._events.values() if img.project == project]
        if camera:
            results = [img for img in results if img.camera == camera]
        if event:
            results = [img for img in results if img.event == event]
        if alarm_log:
            results = [img for img in results if img.alarm_log == alarm_log]
        if start_time:
            results = [img for img in results if img.timestamp and img.timestamp >= start_time]
        if end_time:
            results = [img for img in results if img.timestamp and img.timestamp <= end_time]
        results.sort(key=lambda img: img.timestamp or datetime.min, reverse=not ascending)
        return results[offset:offset + limit]

    def get_image(self, image_code: str) -> Image:
        try:
            return self._events[image_code]
        except KeyError:
            raise MercutoHTTPException(f"Image not found: {image_code}", 404)

    def delete_image(self, image_code: str) -> None:
        try:
            del self._events[image_code]
        except KeyError:
            raise MercutoHTTPException(f"Image not found: {image_code}", 404)

    def upload_video(self, filename: str, project: str, start_time: datetime, end_time: datetime,
                     camera: str | None = None, event: str | None = None) -> str:
        code = str(uuid.uuid4())
        mime_type, _ = mimetypes.guess_type(filename, strict=False)
        if mime_type is None:
            raise ValueError("Could not determine MIME type for file")
        with open(filename, 'rb') as f:
            data = f.read()
            data_url = create_data_url(mime_type, data)
        now = datetime.now(timezone.utc)
        video = Video(code=code, project=project, camera=camera, start_time=start_time, end_time=end_time, event=event,
                      access_url=data_url, mime_type=mime_type,
                      access_expires=now + timedelta(days=365),
                      size_bytes=len(data), name=os.path.basename(filename), created_at=now)
        self._videos[code] = video
        return code

    def list_videos(self, project: str,
                    camera: Optional[str] = None,
                    event: Optional[str | list[str]] = None,
                    start_time: Optional[datetime] = None,
                    end_time: Optional[datetime] = None,
                    limit: int = 10,
                    offset: int = 0,
                    ascending: bool = True,
                    alarm_log: Optional[str] = None) -> list[Video]:
        results = [vid for vid in self._videos.values() if vid.project == project]
        if camera:
            results = [vid for vid in results if vid.camera == camera]
        if event:
            if isinstance(event, str):
                event = [event]
            results = [vid for vid in results if vid.event in event]
        if alarm_log:
            results = [vid for vid in results if vid.alarm_log == alarm_log]
        if start_time:
            results = [vid for vid in results if vid.start_time and vid.start_time >= start_time]
        if end_time:
            results = [vid for vid in results if vid.end_time and vid.end_time <= end_time]
        results.sort(key=lambda vid: vid.start_time or datetime.min, reverse=not ascending)
        return results[offset:offset + limit]

    def get_video(self, video_code: str) -> Video:
        try:
            return self._videos[video_code]
        except KeyError:
            raise MercutoHTTPException(f"Video not found: {video_code}", 404)
