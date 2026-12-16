from typing import TYPE_CHECKING, Literal, Optional

from pydantic import TypeAdapter

if TYPE_CHECKING:
    from ..client import MercutoClient

from . import PayloadType
from ._util import BaseModel

ContactMethod = Literal['EMAIL', 'SMS']


class ContactGroup(BaseModel):
    code: str
    project: str
    label: str
    users: dict[str, list[ContactMethod]]


class Healthcheck(BaseModel):
    status: str


# --- TypeAdapters for lists ---
_ContactGroupListAdapter = TypeAdapter(list[ContactGroup])
_StrAdapter = TypeAdapter(str)


class MercutoNotificationService:
    def __init__(self, client: 'MercutoClient', path: str = '/notifications') -> None:
        self._client = client
        self._path = path

    def healthcheck(self) -> Healthcheck:
        r = self._client.request(f"{self._path}/healthcheck", "GET")
        return Healthcheck.model_validate_json(r.text)

    def list_contact_groups(self, project: str) -> list[ContactGroup]:
        r = self._client.request(f"{self._path}/contact-groups", "GET", params={"project": project})
        return _ContactGroupListAdapter.validate_json(r.text)

    def get_contact_group(self, code: str) -> ContactGroup:
        r = self._client.request(f"{self._path}/contact-groups/{code}", "GET")
        return ContactGroup.model_validate_json(r.text)

    def create_contact_group(self, project: str, label: str, users: dict[str, list[ContactMethod]]) -> ContactGroup:
        r = self._client.request(f"{self._path}/contact-groups", "PUT", json={
            "project": project,
            "label": label,
            "users": users
        })
        return ContactGroup.model_validate_json(r.text)

    def update_contact_group(self, code: str, users: dict[str, list[ContactMethod]],
                             label: Optional[str] = None) -> ContactGroup:
        """
        Update a contact group's contacts and optionally its label.

        `users` replaces the contacts of all users visible to the caller; contacts of users the caller cannot see are kept.
        """
        payload: PayloadType = {"users": users}  # type: ignore[dict-item]
        if label is not None:
            payload["label"] = label
        r = self._client.request(f"{self._path}/contact-groups/{code}", "PATCH", json=payload)
        return ContactGroup.model_validate_json(r.text)

    def delete_contact_group(self, code: str) -> None:
        self._client.request(f"{self._path}/contact-groups/{code}", "DELETE")

    def unsubscribe_from_contact_group(self, code: str, user: str, verify_token: str,
                                       methods: Optional[list[ContactMethod]] = None) -> str:
        """
        Remove a user from a contact group using the verification token from a notification's unsubscribe link.
        No credentials are required.

        :param methods: Contact methods to unsubscribe from. Defaults to all methods.
        """
        params: PayloadType = {"user": user, "verify_token": verify_token}
        if methods is not None:
            params["method"] = [str(m) for m in methods]
        r = self._client.request(f"{self._path}/contact-groups/{code}/unsubscribe", "POST", params=params)
        return _StrAdapter.validate_json(r.text)
