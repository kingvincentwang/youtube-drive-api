# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A single-file FastAPI microservice (`main.py`) that accepts a YouTube URL and a Google OAuth access token, downloads the video via `yt-dlp`, and uploads it directly to Google Drive using the Drive v3 API. Intended for deployment on [Render](https://render.com) via Docker.

## Running the Service

```bash
# Install system dependency (required for MP3 extraction)
# apt-get install -y ffmpeg

pip install -r requirements.txt

# Run locally
python main.py            # listens on PORT env var, default 8000
uvicorn main:app --reload # dev mode with auto-reload
```

**Docker:**
```bash
docker build -t youtube-drive-api .
docker run -p 8000:8000 youtube-drive-api
```

The `PORT` environment variable is read at startup to support Render's dynamic port assignment.

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Service info |
| GET | `/health` | Health check |
| POST | `/api/video-info` | Fetch YouTube metadata (no download) |
| POST | `/api/download-to-drive` | Download video and upload to Drive |

Interactive docs available at `/docs` (FastAPI Swagger UI).

### Request Shapes

**`POST /api/video-info`**
```json
{ "video_url": "https://youtube.com/watch?v=..." }
```

**`POST /api/download-to-drive`**
```json
{
  "video_url": "https://youtube.com/watch?v=...",
  "format_type": "mp4",        // "mp4" or "mp3"
  "access_token": "<oauth>",   // Google Drive OAuth2 token
  "folder_id": "<optional>"    // Drive folder ID
}
```

## Architecture

All logic lives in `main.py` in three layers:

1. **Pydantic models** — request/response schemas at the top of the file.
2. **Core functions** — `get_video_info`, `download_video`, `upload_to_drive`, `cleanup_file`. These are plain synchronous functions called from async endpoints.
3. **FastAPI endpoints** — thin wrappers that call core functions and register `cleanup_file` as a `BackgroundTask` so temp files are removed after the response is sent.

### Key implementation details

- `download_video` writes to a `tempfile.mkdtemp()` directory. The temp dir (not just the file) is deleted by `cleanup_file`.
- MP3 downloads use `FFmpegExtractAudio` post-processor; FFmpeg must be installed (included in the Dockerfile).
- `upload_to_drive` uses `MediaFileUpload` with `resumable=True` and 10 MB chunks. A short-lived `Credentials(token=access_token)` object is built directly from the caller-supplied OAuth token — there is no server-side credential storage.
- YouTube anti-bot settings (`player_client: ['ios', 'android', 'web']`, custom user-agent, `nocheckcertificate`) are duplicated between `get_video_info` and `download_video`. Keep them in sync when updating.
- CORS is currently set to `allow_origins=["*"]`. Restrict this before exposing the service publicly.
