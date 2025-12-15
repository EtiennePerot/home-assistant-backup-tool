# Home Assistant backup tool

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
