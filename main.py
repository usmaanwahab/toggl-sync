from datetime import datetime, timezone
import os
import json
import requests
from functools import cache
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

import logging

logger = logging.getLogger("toggl-sync")

SCOPES = [
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/calendar.app.created",
]
CREDENTIAL_FILE = "credentials.json"
TOKEN_FILE = "token.json"
CONFIG_FILE = "config.json"
DATA_FILE = "data.json"


@cache
def create_toggl_session():
    with open(CONFIG_FILE, "r") as config_file:
        config = json.load(config_file)
        token = config.get("token")
    if not token:
        raise ValueError("Missing api token for toggl in config file.")
    session = requests.Session()
    session.headers.update({"content-type": "application/json"})
    session.auth = (token, "api_token")
    return session


def google_api_header():
    creds = None
    # The file token.json stores the user's access and refresh tokens, and is
    # created automatically when the authorization flow completes for the first
    # time.
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    # If there are no (valid) credentials available, let the user log in.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIAL_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
            # Save the credentials for the next run
            with open(TOKEN_FILE, "w") as f:
                json.dump(json.loads(creds.to_json(())), f, indent=4)
    return {"Authorization": f"Bearer {creds.token}"}


def generate_data_file():
    google_header = google_api_header()
    toggl_session = create_toggl_session()
    ##### get date of first toggl entry #####
    bad_date = "0001-01-01"
    time_entries_response = toggl_session.get(
        "https://api.track.toggl.com/api/v9/me/time_entries",
        params={"start_date": bad_date, "end_date": bad_date},
    )
    start = time_entries_response.json()[
        -10:
    ]  # toggl error message contains date for first event ever
    me_response = toggl_session.get("https://api.track.toggl.com/api/v9/me")
    workspace_id = me_response.json().get("default_workspace_id")

    ##### fetch or create secondary calendar #####
    calendars_response = requests.get(
        "https://www.googleapis.com/calendar/v3/users/me/calendarList",
        headers=google_header,
    )

    toggl_calendar = None
    for calendar in calendars_response.json().get("items", []):
        if calendar.get("summary") == "toggl":
            toggl_calendar = calendar

    if toggl_calendar is None:
        logger.info("Managed calendar not found. Creating...")
        create_calendar_response = requests.post(
            "https://www.googleapis.com/calendar/v3/calendars",
            headers=google_header,
            json={"summary": "toggl"},
        )
        if create_calendar_response.status_code != 200:
            print("Failed to create secondary calendar.")
            exit(1)
        logger.info("Created manged calendar.")
        toggl_calendar = create_calendar_response.json()

    ##### write used data to prevent excess calls #####
    data = {}
    data["toggl_workspace_id"] = workspace_id
    data["last_updated_on"] = start
    data["google_calendar_id"] = toggl_calendar.get("id")
    with open("data.json", "w") as data_file:
        json.dump(data, data_file, indent=4)

    logger.info("Generated inital data.")


def fetch_projects(wid):
    toggl_session = create_toggl_session()
    projects_response = toggl_session.get(
        f"https://api.track.toggl.com/api/v9/workspaces/{wid}/projects"
    )
    if projects_response.status_code != 200:
        raise Exception(
            f"Unable to fetch projects from workspace due to: {projects_response.content}"
        )
    projects = {}
    for project in projects_response.json():
        projects[project.get("id")] = project.get("name")

    return projects


def main():
    google_header = google_api_header()
    toggl_session = create_toggl_session()
    if not os.path.exists("data.json"):
        generate_data_file()

    with open(DATA_FILE, "r") as data_file:
        data = json.load(data_file)

    ##### fetch all new time entries #####
    now = (datetime.now(timezone.utc)).isoformat()
    last_updated_on = data.get("last_updated_on")
    time_entries_response = toggl_session.get(
        "https://api.track.toggl.com/api/v9/me/time_entries",
        params={"start_date": last_updated_on, "end_date": now},
    )
    if len(time_entries_response.json()) == 0:
        print("No new time entries.")
        return
    ##### update managed calendar #####
    logger.info(f"Update range is {last_updated_on} to {now}")
    wid = data.get("toggl_workspace_id")
    projects = fetch_projects(wid)
    calendar_id = data.get("google_calendar_id")
    for entry in time_entries_response.json():
        pid = entry.get("project_id")
        project_name = projects.get(pid)
        start_datetime = entry.get("start")
        end_datetime = entry.get("stop")

        payload = {
            "start": {"dateTime": start_datetime},
            "end": {"dateTime": end_datetime},
            "summary": project_name,
        }
        url = f"https://www.googleapis.com/calendar/v3/calendars/{calendar_id}/events"
        create_event_response = requests.post(
            url=url,
            headers=google_header,
            json=payload,
        )
        if create_event_response.status_code != 200:
            logger.error(
                "An error occured when entering an event into Google calendar."
            )
            logger.error(
                f"The response was a status code: {create_event_response.status_code}\n"
                f"Response message: {create_event_response.content}\n"
                f"The affected entry was {entry}\n"
            )
            return
        date = datetime.fromisoformat(entry.get("start"))
        logger.info(f"Added an entry for {project_name} on {date.strftime('%d/%m/%Y')}")

    ##### write last update date #####
    data["last_updated_on"] = time_entries_response.json()[0].get("stop")
    with open(DATA_FILE, "w") as data_file:
        json.dump(data, data_file, indent=4)
    print("Succesfully updated Google calendar.")


if __name__ == "__main__":
    logging.basicConfig(filename="toggl-sync.log", level=logging.INFO)
    main()
