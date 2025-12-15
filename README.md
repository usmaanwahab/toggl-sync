# Toggl Sync

This script creates a secondary calendar in your Google Calendar called "toggl", to which all Toggl time entries are inserted.

On each run, the script syncs Toggl entries beginning on the date of your most recent update (or your first ever entry on the first invocation) and ending at your most recent complete entry.

## Google Credentials 
This project uses the Google Calendar API.
1. Follow the official Google quickstart guide for Python: https://developers.google.com/workspace/calendar/api/quickstart/python
2. When prompted, download the OAuth client credentials file.
3. Rename the downloaded file to:
```
credentials.json
```
4. Place `credentials.json` in the root directory of this project.

## Toggl Token 
Your Toggl API token can be found at https://api.track.toggl.com/api/v9/me

Save the token to `config.json` at the root directory of this project.
```
{
  "token": <YOUR_API_TOKEN>
}
```

## Virtual Environment
```
python3 -m venv .venv
source .venv/bin/active
pip install -r requirements.txt
```


## Running the script
```
python3 main.py
```
