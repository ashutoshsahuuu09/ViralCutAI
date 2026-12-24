import asyncio
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.config import Settings
from app.api.routes import editing, videos
from app.database.transactions import database_session
from app.services.process import run_command
from app.services.storage import LocalFileStorage, local_file_url, verify_local_file_signature
from app.services.video import probe_video, validate_extension
from app.workers import pipeline
from app.workers.pipeline import infer_caption_theme, make_animated_captions, make_srt, render_command


@pytest.mark.parametrize(
    ("ratio", "size"),
    [("9:16", "1080:1920"), ("16:9", "1920:1080"), ("1:1", "1080:1080")],
)
def test_render_command_sets_requested_aspect_ratio(ratio: str, size: str) -> None:
    command = render_command(Path("source.mp4"), Path("out.mp4"), ratio, "Talking Head", None, "ffmpeg")

    assert f"scale={size}:force_original_aspect_ratio=increase" in command[command.index("-vf") + 1]
    assert "libx264" in command
    assert "loudnorm=I=-16:TP=-1.5:LRA=11" in command


def test_render_command_omits_audio_filter_for_silent_video() -> None:
    command = render_command(Path("source.mp4"), Path("out.mp4"), "1:1", "Cinematic", None, "ffmpeg", has_audio=False)

    assert "-an" in command
    assert "-af" not in command


def test_ass_captions_use_video_topic_and_animated_highlight(tmp_path: Path) -> None:
    target = tmp_path / "captions.ass"
    make_animated_captions(
        [{"start": 0.0, "end": 1.4, "text": "Python makes this workflow faster while keeping every creator focused"}],
        target, "9:16", "High-Energy", "A software developer explains Python and artificial intelligence.",
    )
    captions = target.read_text(encoding="utf-8")

    assert "Arial Black" in captions
    assert "&H00FFE561" in captions
    assert r"\kf" in captions
    assert r"\t(0,110" in captions
    assert "WrapStyle: 0" in captions
    assert r"\N" in captions
    assert "PYTHON" in captions and "FASTER" in captions
    assert infer_caption_theme("A recipe for a quick dinner") == "food"


def test_ass_subtitle_styles_are_not_overridden_by_generic_ffmpeg_style(tmp_path: Path) -> None:
    subtitle_path = tmp_path / "captions.ass"
    command = render_command(Path("source.mp4"), Path("out.mp4"), "9:16", "High-Energy", subtitle_path, "ffmpeg")
    video_filters = command[command.index("-vf") + 1]
    escaped_path = str(subtitle_path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")

    assert f"subtitles='{escaped_path}'" in video_filters
    assert "force_style" not in video_filters


def test_arabic_speech_is_translated_to_english(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    call_options: dict[str, object] = {}

    class FakeWhisperModel:
        def __init__(self, model_name: str, **kwargs):
            call_options["model"] = model_name

        def transcribe(self, audio_path: str, **kwargs):
            call_options.update(kwargs)
            return iter([SimpleNamespace(start=0.0, end=1.0, text="Hello from English")]), SimpleNamespace(language="ar")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeWhisperModel))

    result = pipeline.transcribe(tmp_path / "source.mp4", "tiny")

    assert call_options["task"] == "translate"
    assert result["text"] == "Hello from English"


@pytest.mark.parametrize("detected_language", ["hi", "ur"])
def test_hindi_audio_is_transcribed_in_hindi(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, detected_language: str,
) -> None:
    tasks: list[str] = []
    languages: list[str | None] = []
    prompts: list[str | None] = []
    model_names: list[str] = []

    class FakeWhisperModel:
        def __init__(self, model_name: str, **kwargs):
            model_names.append(model_name)

        def transcribe(self, audio_path: str, **kwargs):
            tasks.append(kwargs["task"])
            languages.append(kwargs.get("language"))
            prompts.append(kwargs.get("initial_prompt"))
            text = "Hello" if kwargs["task"] == "translate" else "नमस्ते"
            return iter([SimpleNamespace(start=0.0, end=1.0, text=text)]), SimpleNamespace(language=detected_language)

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeWhisperModel))

    result = pipeline.transcribe(tmp_path / "source.mp4", "tiny")

    assert tasks == ["translate", "transcribe"]
    assert languages[1] == "hi"
    assert prompts[1] and "देवनागरी" in prompts[1]
    assert model_names == ["tiny", "small"]
    assert result["text"] == "नमस्ते"


def test_explicit_hindi_language_bypasses_automatic_detection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    options: dict[str, object] = {}
    model_names: list[str] = []

    class FakeWhisperModel:
        def __init__(self, model_name: str, **kwargs):
            model_names.append(model_name)

        def transcribe(self, audio_path: str, **kwargs):
            options.update(kwargs)
            return iter([SimpleNamespace(start=0.0, end=1.0, text="नमस्ते")]), SimpleNamespace(language="hi")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeWhisperModel))

    result = pipeline.transcribe(tmp_path / "source.mp4", "tiny", "hi")

    assert options["task"] == "transcribe"
    assert options["language"] == "hi"
    assert "देवनागरी" in str(options["initial_prompt"])
    assert model_names == ["small"]
    assert result["text"] == "नमस्ते"


def test_hindi_captions_select_a_devanagari_font(tmp_path: Path) -> None:
    target = tmp_path / "captions.ass"
    make_animated_captions(
        [{"start": 0.0, "end": 1.0, "text": "नमस्ते दोस्तों"}],
        target, "9:16", "High-Energy", "Hindi speech",
    )
    expected_font = "Nirmala UI" if sys.platform == "win32" else "Noto Sans Devanagari"

    assert expected_font in target.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("style", "filter_value"),
    [
        ("Talking Head", "eq=contrast=1.05:brightness=0.02"),
        ("Podcast", "eq=contrast=1.05:saturation=1.06"),
        ("Educational", "eq=contrast=1.08:brightness=0.02"),
        ("Storytelling", "eq=contrast=1.08:saturation=1.08"),
        ("Cinematic", "eq=contrast=1.12:saturation=0.86"),
        ("High-Energy", "eq=contrast=1.15:saturation=1.18"),
        ("Minimal Professional", "eq=contrast=1.02:saturation=1.0"),
    ],
)
def test_render_command_applies_each_selected_style(style: str, filter_value: str) -> None:
    command = render_command(Path("source.mp4"), Path("out.mp4"), "16:9", style, None, "ffmpeg")

    assert filter_value in command[command.index("-vf") + 1]


def test_subtitles_are_written_as_srt(tmp_path: Path) -> None:
    target = tmp_path / "captions.srt"
    make_srt([{"start": 1.25, "end": 2.5, "text": "  A   useful caption. "}], target)

    assert target.read_text(encoding="utf-8") == "1\n00:00:01,250 --> 00:00:02,500\nA useful caption.\n\n"


def test_upload_rejects_non_video_extensions() -> None:
    with pytest.raises(HTTPException) as error:
        validate_extension("archive.zip")

    assert error.value.status_code == 415


def test_probe_video_runs_ffprobe_in_thread_and_reads_metadata(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source.mp4"
    source.touch()
    settings = Settings(
        mongodb_url="mongodb://localhost:27017",
        jwt_secret="test-only-secret-key-that-is-at-least-32",
        ffprobe_binary="ffprobe",
    )
    expected = {
        "format": {"duration": "12.5", "format_name": "mov,mp4"},
        "streams": [
            {"codec_type": "video", "width": 1920, "height": 1080, "avg_frame_rate": "30/1"},
            {"codec_type": "audio"},
        ],
    }
    calls: list[list[str]] = []

    def fake_run(command: list[str], **kwargs) -> subprocess.CompletedProcess[bytes]:
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, json.dumps(expected).encode(), b"")

    monkeypatch.setattr(subprocess, "run", fake_run)

    metadata = asyncio.run(probe_video(source, settings))

    assert metadata == {
        "duration": 12.5,
        "format": "mov,mp4",
        "resolution": "1920x1080",
        "frame_rate": 30.0,
        "has_audio": True,
    }
    assert calls and str(source) in calls[0]


def test_run_command_returns_process_result() -> None:
    result = asyncio.run(run_command(["python", "-c", "print('ok')"]))

    assert result.returncode == 0
    assert result.stdout.strip() == b"ok"


def test_local_video_endpoint_returns_signed_preview_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    user_id = "507f1f77bcf86cd799439011"
    video_id = "507f191e810c19729de860ea"
    video = SimpleNamespace(
        id=video_id, user_id=user_id, original_filename="source.mp4",
        duration=12.5, resolution="1920x1080",
    )
    settings = Settings(
        mongodb_url="mongodb://localhost:27017",
        jwt_secret="test-only-secret-key-that-is-at-least-32",
        storage_backend="local",
        environment="development",
        local_storage_directory=str(tmp_path),
    )
    monkeypatch.setattr(videos.VideoRepository, "get_owned", AsyncMock(return_value=video))
    monkeypatch.setattr(videos.EditingJob, "find_one", AsyncMock(return_value=None))
    monkeypatch.setattr(videos, "get_settings", lambda: settings)

    response = asyncio.run(videos.get_video(video_id, SimpleNamespace(id=user_id), SimpleNamespace(base_url="http://localhost:8000")))

    assert response["id"] == video_id
    assert response["url"].startswith("http://localhost:8000/api/videos/")
    assert "signature=" in response["url"]


def test_local_render_preview_is_served_inline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    user_id = "507f1f77bcf86cd799439011"
    job_id = "507f191e810c19729de860ea"
    key = "users/u1/projects/p1/exports/result.mp4"
    settings = Settings(
        mongodb_url="mongodb://localhost:27017",
        jwt_secret="test-only-secret-key-that-is-at-least-32",
        storage_backend="local",
        environment="development",
        local_storage_directory=str(tmp_path),
    )
    output = LocalFileStorage(str(tmp_path)).path_for(key)
    output.parent.mkdir(parents=True)
    output.write_bytes(b"mp4 content")
    job = SimpleNamespace(id=job_id, user_id=user_id, result_key=key)
    monkeypatch.setattr(editing.EditingJob, "find_one", AsyncMock(return_value=job))
    monkeypatch.setattr(editing, "get_settings", lambda: settings)
    url = local_file_url(
        "http://localhost:8000", f"/api/editing/jobs/{job_id}/preview-file", job_id, user_id, settings,
    )
    query = dict(item.split("=", 1) for item in url.split("?", 1)[1].split("&"))

    response = asyncio.run(editing.get_local_export_preview(job_id, int(query["expires"]), query["signature"]))

    assert response.media_type == "video/mp4"
    assert "content-disposition" not in response.headers


def test_local_analysis_job_does_not_close_application_mongo_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = SimpleNamespace(close=AsyncMock())
    settings = Settings(
        mongodb_url="mongodb://localhost:27017",
        jwt_secret="test-only-secret-key-that-is-at-least-32",
        temporary_directory=str(tmp_path),
    )
    monkeypatch.setattr(pipeline, "get_settings", lambda: settings)
    monkeypatch.setattr(pipeline.EditingJob, "get", AsyncMock(return_value=None))

    result = asyncio.run(pipeline.analyze_job("missing-job", client))

    assert result is False
    client.close.assert_not_awaited()


def test_local_storage_copies_files_and_rejects_path_traversal(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source video")
    storage = LocalFileStorage(str(tmp_path / "objects"))
    storage.upload_file(str(source), "", "users/u1/source.mp4")

    assert storage.path_for("users/u1/source.mp4").read_bytes() == b"source video"
    with pytest.raises(ValueError):
        storage.path_for("../private.mp4")


def test_local_storage_links_are_signed_and_development_only() -> None:
    settings = Settings(
        mongodb_url="mongodb://localhost:27017",
        jwt_secret="test-only-secret-key-that-is-at-least-32",
        storage_backend="local",
        environment="development",
    )
    url = local_file_url("http://localhost:8000", "/api/videos/v1/file", "v1", "u1", settings)
    query = dict(item.split("=", 1) for item in url.split("?", 1)[1].split("&"))

    assert verify_local_file_signature("/api/videos/v1/file", "v1", "u1", int(query["expires"]), query["signature"], settings)
    assert not verify_local_file_signature("/api/videos/v1/file", "v2", "u1", int(query["expires"]), query["signature"], settings)

    with pytest.raises(ValidationError):
        Settings(
            mongodb_url="mongodb://localhost:27017",
            jwt_secret="test-only-secret-key-that-is-at-least-32",
            storage_backend="local",
            environment="production",
        )


def test_standalone_database_session_skips_transactions() -> None:
    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def start_transaction(self):
            raise AssertionError("Standalone MongoDB cannot start transactions")

    class Client:
        def start_session(self):
            return Session()

    async def verify_session():
        async with database_session(Client(), transactional=False) as session:
            assert isinstance(session, Session)

    asyncio.run(verify_session())
