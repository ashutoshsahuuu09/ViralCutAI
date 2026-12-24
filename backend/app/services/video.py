import json
from pathlib import Path

from fastapi import HTTPException

from app.core.config import Settings
from app.services.process import run_command

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv"}


async def probe_video(path: Path, settings: Settings) -> dict:
    try:
        process = await run_command([
            settings.ffprobe_binary, "-v", "error",
            "-show_entries", "format=duration,format_name:stream=codec_type,width,height,avg_frame_rate",
            "-of", "json", str(path),
        ])
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail="FFprobe is unavailable. Install it or configure its executable path.") from exc
    if process.returncode:
        raise HTTPException(status_code=400, detail=f"Video validation failed: {process.stderr.decode(errors='replace')[:400]}")
    try:
        data = json.loads(process.stdout)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Video metadata could not be read") from exc
    streams = data.get("streams", [])
    video_stream = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    if video_stream is None:
        raise HTTPException(status_code=400, detail="The uploaded file does not contain a video stream")
    frame_rate = video_stream.get("avg_frame_rate", "0/1").split("/")
    rate = float(frame_rate[0]) / float(frame_rate[1]) if len(frame_rate) == 2 and float(frame_rate[1]) else None
    return {
        "duration": float(data.get("format", {}).get("duration", 0)),
        "format": data.get("format", {}).get("format_name", "unknown"),
        "resolution": f"{video_stream.get('width', 0)}x{video_stream.get('height', 0)}",
        "frame_rate": rate,
        "has_audio": any(stream.get("codec_type") == "audio" for stream in streams),
    }


def validate_extension(filename: str) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Supported formats are MP4, MOV, WEBM, and MKV.")
    return extension
