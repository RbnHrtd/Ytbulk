# YT Bulk Upload

A Qt 6 app that uploads a queue of videos to YouTube. Built for Arch Linux and Hyprland.

## Features
- Add videos with a file picker or drag and drop; they upload one at a time.
- Title defaults to the file name (editable, max 100 characters).
- Visibility defaults to private. Playlist is optional.
- Resumable chunked uploads with automatic retries.
- The queue is saved between launches.
- Each video has a thumbnail; hover over it for a larger preview. Without `ffmpegthumbnailer` you see a generic icon.

## 1. Install
```sh
sudo pacman -S --needed python-pipx pyside6 qt6-wayland ffmpegthumbnailer ffmpeg \
    qt6-multimedia qt6-multimedia-ffmpeg \
    python-google-api-python-client python-google-auth-oauthlib
pipx install --system-site-packages .
pipx ensurepath   # then open a new terminal
```
Optional launcher entry (for wofi, rofi, fuzzel):
```sh
install -Dm644 data/ytbulk.desktop ~/.local/share/applications/ytbulk.desktop
```
If your launcher can't find `ytbulk`, set `Exec=` to the full path, `/home/YOU/.local/bin/ytbulk`.

## 2. Create Google credentials (once)
1. Open https://console.cloud.google.com/ and create a project.
2. In **APIs & Services > Library**, enable **YouTube Data API v3**.
3. Configure the OAuth consent screen (**Google Auth Platform**). Choose **External** and add your own Google account as a test user.
4. Under **Clients**, create an OAuth client of type **Desktop app** and download the JSON.
5. Save it where the app looks:
```sh
mkdir -p ~/.config/ytbulk
mv ~/Downloads/client_secret_*.json ~/.config/ytbulk/client_secret.json
```

## 3. Use
1. Run `ytbulk` and click **Sign in**. Approve access in the browser (an "unverified app" warning is expected for your own project). Pick the channel you want to upload to.
2. Set the default **Visibility** and **Playlist** for videos you are about to add.
3. Add videos. Double-click a title to edit it; change visibility or playlist per row.
4. To change several at once, select rows and click **Apply to selected**.
5. Tick **Made for kids** if that applies. It covers every upload started while ticked, so check it before starting.
6. Click **Start uploads**.

Hover over a **Failed** status to see the error. **Start uploads** retries failed items. If only the playlist step failed, the video is not uploaded again.

**Stop** cancels after the current 8 MB chunk. A stopped video restarts from the beginning next time.

## Play and trim
Double-click a video's thumbnail or file name. **Space** plays and pauses. Drag the two handles to set where the video starts and ends, then click **Save trim**. You can also click the **Start** or **End** time, type a new one (`75`, `1:15.5` or `1:02:03`) and press **Enter**.

**Preview result** makes the cut with your current settings and plays it, so you see exactly what will be uploaded, including any extra seconds from the fast cut. A precise preview takes as long as the re-encode; click **Cancel preview** to stop it.

Trimming happens just before upload, on a temporary copy in `~/.cache/ytbulk`; your file is not changed. You need free disk space for that copy.
- The default cut is fast and lossless, but the start snaps back to the previous keyframe, so a few extra seconds may remain.
- **Precise cut** is frame accurate, but re-encodes to H.264/AAC, which is slow and loses a little quality.

## Copying links
- **Copy playlist link** (next to the playlist dropdown, and inside **Manage playlists**) copies the link of the chosen playlist.
- **Copy video link** copies the links of the selected videos that have uploaded, one per line.

Private videos and playlists only open for you while you're signed in. Set them to unlisted or public to share them. If you don't run a clipboard manager, install `wl-clipboard` (`sudo pacman -S wl-clipboard`) so copied links survive closing the app.

## Playlists
Click **Manage playlists** after signing in.
- **Create:** click **New playlist**, fill in the details and click **Save**.
- **Edit:** select a playlist, change its title, description or visibility, then **Save**. Unsaved edits are lost if you select another playlist.
- **Videos:** remove them or move them up and down. Moving only works if the playlist's sort order is set to **Manual** on YouTube.
- **Delete:** removes the playlist from YouTube, not its videos. Queued videos assigned to it are set to no playlist.

To add videos, assign the playlist in the upload queue. Playlist changes use your project's API quota (10,000 units a day by default, about 50 per change).

## Limits and troubleshooting
- By default a Google Cloud project gets 100 uploads per day. Your channel may have a lower limit of its own. The queue stops when a limit is hit.
- While the OAuth app is in **Testing** status, Google expires the sign-in after 7 days. Click **Sign in** again.
- Since November 2, 2026, API uploads from unverified projects are no longer locked to private ([revision history](https://developers.google.com/youtube/v3/revision_history)). Older guides say otherwise.
- To switch accounts, delete `~/.config/ytbulk/token.json` and restart.

## Hyprland
The app runs natively on Wayland with window class `ytbulk`, which you can use in window rules. The file picker follows your Qt platform theme or desktop portal.

## Theme
With **System theme** (the default), the app uses your Qt theme if `QT_QPA_PLATFORMTHEME` or `QT_STYLE_OVERRIDE` is set, and its own dark theme if neither is. **Always dark** ignores the system theme.

To set up a system theme, install `qt6ct`, pick a style and colors in it, and set the variable in your Hyprland config, then log in again:
```
env = QT_QPA_PLATFORMTHEME,qt6ct              # hyprland.conf
hl.env("QT_QPA_PLATFORMTHEME", "qt6ct")       -- hyprland.lua
```
The system theme only loads if the app uses Arch's PySide6. `pipx runpip ytbulk list --local` should not list PySide6. If it does, run `pipx runpip ytbulk uninstall -y PySide6 PySide6_Essentials PySide6_Addons shiboken6`.

## Project layout
```
src/ytbulk/
  __main__.py        entry point
  config.py          file locations
  models.py          queue items and saving
  auth.py            Google sign-in
  youtube.py         API calls
  workers.py         background threads
  thumbnails.py      video preview images
  trim.py            ffmpeg trimming
  links.py           links and clipboard
  timecode.py        time formatting and parsing
  ui/player_dialog.py  player and trim bar
  ui/main_window.py  the window
  ui/theme.py        system and dark themes
  ui/playlist_dialog.py  playlist manager
data/                desktop entry
tests/               unit tests
```

## Development
```sh
python -m venv --system-site-packages .venv && . .venv/bin/activate
pip install -e . pytest
pytest
python -m ytbulk
```

Keep `client_secret.json` and `token.json` private.
