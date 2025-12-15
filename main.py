"""Home Assistant backup tool.

A small Python command line that queries a Home Assistant instance for backups.

No dependencies other than [`homeassistant_api`](https://homeassistantapi.readthedocs.io/en/latest/index.html).

Unlike the [official Home Assistant CLI](https://github.com/home-assistant-ecosystem/home-assistant-cli), this tool can run against a Home Assistant that does not have the [Home Assistant Supervisor](https://www.home-assistant.io/integrations/hassio/) enabled, meaning it can be used in setups where Home Assistant is running in a container.

This tool does not download a backup; it just queries the Home Assistant instance for its current set of backups, then prints out the URL to download the latest one. This lets you chain this tool with other tools that can take it from there.

Usage:

```
$ uv run main.py \
    --home_assistant_url='https://.../api' \
    --home_assistant_token='long-lived token here' \
    --backup_encryption_key='backup encryption key here' \
    --must_be_newer_than_num_days=7
```

When successful, prints the following JSON:

```json
{
  "backup_id": "[string]",
  "backup_datetime": "2026-01-01T00:00:00.00000+00:00",
  "backup_download_url": "[full download URL with credentials embedded in it]"
}
```

You can then download `backup_download_url` as you wish with no API credentials needed.
"""

import argparse
import datetime
import json
import homeassistant_api
import threading
import urllib.parse

class HomeAssistantClient(object):
    def __init__(self, ha_url, ha_token):
        self._name = "HomeAssistantClient"
        if not ha_url.endswith('/api'):
            raise ValueError('HomeAssistant URL must end with `/api`.')
        self._ha_url = ha_url
        self._ha_ws_url = None
        if self._ha_url.startswith('http://'):
            self._ha_ws_url = 'ws://' + ha_url[len('http://'):] + '/websocket'
        elif self._ha_url.startswith('https://'):
            self._ha_ws_url = 'wss://' + ha_url[len('https://'):] + '/websocket'
        else:
            raise ValueError('HomeAssistant URL must start with http:// or https://')
        self._ha_token = ha_token
        self._lock = threading.Lock()
        self._client = None
        self._ws_client = None
    def _init_clients_locked(self):
        if self._client is None or self._ws_client is None:
            self._client = homeassistant_api.Client(self._ha_url, self._ha_token, use_async=False, cache_session=False)
            self._ws_client = homeassistant_api.WebsocketClient(api_url=self._ha_ws_url, token=self._ha_token)
    @property
    def client(self):
        with self._lock:
            self._init_clients_locked()
            return self._client
    @property
    def client_ws_ctx(self):
        with self._lock:
            self._init_clients_locked()
            return self._ws_client

def main():
    parser = argparse.ArgumentParser(description='Home Assistant backup tool')
    parser.add_argument('--home_assistant_url', required=True, help='Home Assistant URL ending with /api')
    parser.add_argument('--home_assistant_token', required=True, help='Home Assistant API token')
    parser.add_argument('--backup_encryption_key', required=True, help='Home Assistant backup encryption key')
    parser.add_argument('--must_be_newer_than_num_days', type=int, required=True, help='Latest backup must be newer than this number of days for success')

    args = parser.parse_args()

    if not args.home_assistant_url.endswith('/api'):
        raise ValueError('HomeAssistant URL must end with `/api`.')
    parsed_url = urllib.parse.urlparse(args.home_assistant_url)
    ha = HomeAssistantClient(ha_url=args.home_assistant_url, ha_token=args.home_assistant_token)
    with ha.client_ws_ctx as client_ws:
        backup_info = client_ws.recv(client_ws.send('backup/info'))
        if len(backup_info.result['backups']) == 0:
            raise ValueError('No backups found on the Home Assistant instance.')
        latest_backup = next(iter(sorted(backup_info.result['backups'], key=lambda b: datetime.datetime.fromisoformat(b['date']), reverse=True)))
        latest_backup_datetime = datetime.datetime.fromisoformat(latest_backup['date']).astimezone(datetime.timezone.utc)
        now = datetime.datetime.now().astimezone(datetime.timezone.utc)
        if now - latest_backup_datetime > datetime.timedelta(days=args.must_be_newer_than_num_days):
            raise ValueError('Latest backup is %s which is older than %d days ago.' % (latest_backup_datetime, args.must_be_newer_than_num_days))
        decrypt_resp = client_ws.recv(client_ws.send(
            'backup/can_decrypt_on_download',
            backup_id = latest_backup['backup_id'],
            agent_id = 'backup.local',
            password = args.backup_encryption_key,
        ))
        if not decrypt_resp.success:
            raise ValueError('Cannot decrypt backup; maybe incorrect encryption key?')
        path_resp = client_ws.recv(client_ws.send(
            'auth/sign_path',
            path = f"{parsed_url.path}/backup/download/{urllib.parse.quote(latest_backup['backup_id'])}?agent_id=backup.local&password={urllib.parse.quote(args.backup_encryption_key)}",
        ))
        result = {
            'backup_id': latest_backup['backup_id'],
            'backup_datetime': latest_backup_datetime.isoformat(),
            'backup_download_url': parsed_url._replace(fragment=None, params=None, query=None, path=path_resp.result['path']).geturl(),
        }
        print(json.dumps(result))

if __name__ == '__main__':
    main()
