import json
from typing import Iterator
from unittest.mock import MagicMock, patch

import pytest
import requests

from .. import MercutoClient
from ..modules.actions import FileCollectionConfigIn


@pytest.fixture
def http_client() -> Iterator[tuple[MercutoClient, MagicMock]]:
    response = requests.Response()
    response.status_code = 200
    response._content = json.dumps({
        'code': 'schedule-a',
        'project': 'project-a',
        'cron': '0 * * * *',
        'timezone': 'UTC',
        'enabled': True,
        'last_triggered_at': None,
        'label': None,
        'config': {'type': 'file-collection', 'uri': 'ftp://host/path', 'source_pattern': '*.csv', 'datatable': 'dt'},
        'created_at': '2026-10-25T00:00:00Z',
        'updated_at': '2026-10-25T00:00:00Z',
    }).encode()
    with requests.Session() as session:
        client = MercutoClient('https://testserver', active_session=session)
        with patch.object(session, 'request', autospec=True, return_value=response) as request:
            yield client, request


def test_update_schedule_omits_unset_credentials(http_client: tuple[MercutoClient, MagicMock]) -> None:
    client, request = http_client
    config = FileCollectionConfigIn(uri='ftp://host/path', source_pattern='*.csv', datatable='dt', password=None)
    client.actions().update_schedule('schedule-a', cron='0 * * * *', config=config)
    sent = json.loads(request.call_args.kwargs['data'])['config']
    assert sent['type'] == 'file-collection'
    assert 'username' not in sent
    assert 'aws_access_key_id' not in sent
    assert sent['password'] is None
