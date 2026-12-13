"""YouTube Data API calls. Build one client per thread (httplib2 is not thread safe)."""
import time

import httplib2
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

CHUNK = 8 * 1024 * 1024


class Cancelled(Exception):
    pass


def client(creds):
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def list_playlists(yt) -> list[tuple[str, str]]:
    found, request = [], yt.playlists().list(part="snippet", mine=True, maxResults=50)
    while request:
        response = request.execute()
        found += [(p["id"], p["snippet"]["title"]) for p in response["items"]]
        request = yt.playlists().list_next(request, response)
    return found


def upload(yt, item, path: str, made_for_kids: bool, progress, cancelled) -> str:
    """Resumable upload with backoff. Returns the new video id."""
    body = {
        "snippet": {"title": item.title},
        "status": {"privacyStatus": item.visibility, "selfDeclaredMadeForKids": made_for_kids},
    }
    media = MediaFileUpload(path, mimetype="application/octet-stream", chunksize=CHUNK, resumable=True)
    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    response, failures = None, 0
    while response is None:
        if cancelled():
            raise Cancelled
        try:
            status, response = request.next_chunk()
            failures = 0
            if status:
                progress(int(status.progress() * 100))
        except (HttpError, OSError, httplib2.HttpLib2Error) as error:
            if isinstance(error, HttpError) and error.resp.status < 500:
                raise
            failures += 1
            if failures > 5:
                raise
            time.sleep(2**failures)
    return response["id"]


def add_to_playlist(yt, playlist_id: str, video_id: str) -> None:
    resource = {"kind": "youtube#video", "videoId": video_id}
    yt.playlistItems().insert(
        part="snippet", body={"snippet": {"playlistId": playlist_id, "resourceId": resource}}
    ).execute()


def _all_pages(resource, **params) -> list[dict]:
    found, request = [], resource.list(maxResults=50, **params)
    while request:
        response = request.execute()
        found += response["items"]
        request = resource.list_next(request, response)
    return found


def playlist_details(yt) -> list[dict]:
    return _all_pages(yt.playlists(), part="snippet,status", mine=True)


def save_playlist(yt, existing: dict | None, title: str, description: str, privacy: str) -> dict:
    """Create a playlist, or update `existing`."""
    # update() erases omitted properties, so start from the current snippet
    snippet = dict(existing["snippet"]) if existing else {}
    snippet.update(title=title, description=description)
    body = {"snippet": snippet, "status": {"privacyStatus": privacy}}
    if existing:
        body["id"] = existing["id"]
        return yt.playlists().update(part="snippet,status", body=body).execute()
    return yt.playlists().insert(part="snippet,status", body=body).execute()


def delete_playlist(yt, playlist_id: str) -> None:
    yt.playlists().delete(id=playlist_id).execute()


def playlist_videos(yt, playlist_id: str) -> list[dict]:
    return _all_pages(yt.playlistItems(), part="snippet", playlistId=playlist_id)


def move_video(yt, entry: dict, position: int) -> None:
    snippet = entry["snippet"]
    body = {"id": entry["id"], "snippet": {"playlistId": snippet["playlistId"],
                                           "resourceId": snippet["resourceId"], "position": position}}
    yt.playlistItems().update(part="snippet", body=body).execute()


def remove_video(yt, entry_id: str) -> None:
    yt.playlistItems().delete(id=entry_id).execute()
