import logging
import uuid

from ..client import MercutoClient
from ..exceptions import MercutoHTTPException
from ..modules.notifications import ContactGroup, ContactMethod, MercutoNotificationService
from ._utility import EnforceOverridesMeta

logger = logging.getLogger(__name__)


class MockMercutoNotificationService(MercutoNotificationService, metaclass=EnforceOverridesMeta):
    def __init__(self, client: 'MercutoClient'):
        super().__init__(client=client)
        self.contact_groups: dict[str, ContactGroup] = {}

    def list_contact_groups(self, project: str) -> list[ContactGroup]:
        return [group for group in self.contact_groups.values() if group.project == project]

    def get_contact_group(self, code: str) -> ContactGroup:
        if code not in self.contact_groups:
            raise MercutoHTTPException(
                f"Contact group with code {code} not found", 404)
        return self.contact_groups[code]

    def create_contact_group(self, project: str, label: str, users: dict[str, list[ContactMethod]]) -> ContactGroup:
        code = str(uuid.uuid4())
        contact_group = ContactGroup(
            code=code, project=project, label=label, users=users)
        self.contact_groups[code] = contact_group
        return contact_group
