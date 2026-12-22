"""Network Uploader: upload one of my own videos to my own YouTube channel.

Standalone version of the upload flow that Network Uploader runs through
Composio. Same OAuth client, same scopes, same API calls.

Setup (once):
    pip install google-api-python-client google-auth-oauthlib
    Download the OAuth client JSON from Google Cloud > Clients and save it
    next to this file as client_secret.json. Add http://localhost:8080/
    as an authorized redirect URI on that client.

Usage:
    python upload_video.py --file video.mp4 --title "Title" \
        --description "Text" --tags "a,b" --privacy private \
        [--thumbnail thumb.jpg] [--playlist PLAYLIST_ID] \
        [--publish-at 2026-12-31T20:00:00Z] [--made-for-kids]

The uploader confirms before every upload that the video is their own work
and follows the YouTube Terms of Service and Community Guidelines.
"""

import argparse
import os
import sys

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
]
HERE = os.path.dirname(os.path.abspath(__file__))
CLIENT_FILE = os.path.join(HERE, "client_secret.json")
TOKEN_FILE = os.path.join(HERE, "token.json")
TERMS = "https://www.youtube.com/t/terms"
GUIDELINES = "https://www.youtube.com/howyoutubeworks/policies/community-guidelines/"


def get_service():
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CLIENT_FILE, SCOPES)
            creds = flow.run_local_server(port=8080, prompt="consent")
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())
    return build("youtube", "v3", credentials=creds)


def confirm_rights():
    print(f"Before uploading, confirm this video is your own work and follows the\n"
          f"YouTube Terms of Service ({TERMS}) and Community Guidelines ({GUIDELINES}).")
    if input("Type 'yes' to confirm: ").strip().lower() != "yes":
        sys.exit("Upload cancelled.")


def upload(yt, a):
    status = {"privacyStatus": a.privacy, "selfDeclaredMadeForKids": a.made_for_kids}
    if a.publish_at:
        status["privacyStatus"] = "private"  # required by the API for scheduled publishing
        status["publishAt"] = a.publish_at
    body = {
        "snippet": {
            "title": a.title[:100],
            "description": a.description,
            "tags": [t.strip() for t in a.tags.split(",") if t.strip()],
        },
        "status": status,
    }
    media = MediaFileUpload(a.file, chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        progress, resp = req.next_chunk()
        if progress:
            print(f"Uploaded {int(progress.progress() * 100)}%")
    vid = resp["id"]
    print(f"Done: https://www.youtube.com/watch?v={vid}")

    if a.thumbnail:
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(a.thumbnail)).execute()
        print("Thumbnail set.")
    if a.playlist:
        yt.playlistItems().insert(part="snippet", body={"snippet": {
            "playlistId": a.playlist,
            "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
        print("Added to playlist.")

    check = yt.videos().list(part="status,processingDetails", id=vid).execute()
    print("Status:", check["items"][0]["status"]["privacyStatus"],
          "| processing:", check["items"][0].get("processingDetails", {}).get("processingStatus", "n/a"))


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--file", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--description", default="")
    p.add_argument("--tags", default="")
    p.add_argument("--privacy", choices=["public", "unlisted", "private"], required=True)
    p.add_argument("--thumbnail")
    p.add_argument("--playlist")
    p.add_argument("--publish-at", help="RFC 3339 time, e.g. 2026-12-31T20:00:00Z")
    p.add_argument("--made-for-kids", action="store_true")
    a = p.parse_args()

    confirm_rights()
    yt = get_service()
    ch = yt.channels().list(part="snippet", mine=True).execute()
    print("Uploading to channel:", ch["items"][0]["snippet"]["title"])
    upload(yt, a)


if __name__ == "__main__":
    main()
