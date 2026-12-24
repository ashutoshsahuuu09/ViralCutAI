import asyncio
import json
import logging
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from pymongo import AsyncMongoClient
from scenedetect import ContentDetector, SceneManager, open_video

from app.core.config import get_settings
from app.database.connection import connect_database
from app.database.transactions import database_session
from app.models.documents import EditingJob, ExportedVideo, JobState, Project, ProjectState, UploadedVideo, VideoAnalysis
from app.services.process import run_command
from app.services.storage import storage_client

logger = logging.getLogger(__name__)
HINDI_WHISPER_MODEL = "small"


async def set_progress(job: EditingJob, progress: int, stage: str) -> None:
    job.progress = progress
    job.current_stage = stage
    job.status = JobState.processing
    if job.started_at is None:
        job.started_at = datetime.now(timezone.utc)
    await job.save()


def extract_scenes(path: Path) -> list[dict[str, Any]]:
    video = open_video(str(path))
    manager = SceneManager()
    manager.add_detector(ContentDetector(threshold=27.0, min_scene_len=15))
    manager.detect_scenes(video, show_progress=False)
    return [
        {"start": start.get_seconds(), "end": end.get_seconds()}
        for start, end in manager.get_scene_list()
    ]


def transcribe(path: Path, model_name: str, preferred_language: str | None = None) -> dict[str, Any]:
    from faster_whisper import WhisperModel

    selected_model = HINDI_WHISPER_MODEL if preferred_language == "hi" else model_name
    model = WhisperModel(selected_model, device="cpu", compute_type="int8")
    hindi_script_prompt = "यह हिंदी भाषा है। सभी शब्द देवनागरी में लिखें; अरबी या उर्दू लिपि का उपयोग न करें।"
    if preferred_language == "hi":
        segment_iterator, _ = model.transcribe(
            str(path), beam_size=5, vad_filter=True, task="transcribe", language="hi",
            initial_prompt=hindi_script_prompt,
        )
    else:
        segment_iterator, info = model.transcribe(str(path), beam_size=5, vad_filter=True, task="translate")
        if getattr(info, "language", None) in {"hi", "ur"}:
            if selected_model != HINDI_WHISPER_MODEL:
                model = WhisperModel(HINDI_WHISPER_MODEL, device="cpu", compute_type="int8")
            segment_iterator, _ = model.transcribe(
                str(path), beam_size=5, vad_filter=True, task="transcribe", language="hi",
                initial_prompt=hindi_script_prompt,
            )
    segments = [
        {"start": float(segment.start), "end": float(segment.end), "text": segment.text.strip()}
        for segment in segment_iterator
    ]
    return {"text": " ".join(segment["text"] for segment in segments), "segments": segments}


async def ask_ollama(transcript: str, scenes: list[dict[str, Any]], model: str, base_url: str) -> dict[str, Any]:
    prompt = (
        "Analyze this video transcript and detected scene timestamps. Return only valid JSON with keys: "
        "video_summary (string), best_moments (array of {start:number,end:number,reason:string}), "
        "weak_sections (array of {start:number,end:number,reason:string}), suggested_hooks (array of strings), "
        "engagement_score (integer 0-100), recommendations (array of strings). "
        "Only select best_moments within the transcript duration. Score is a heuristic, not a reach prediction. "
        "Do not invent visual details; only use the transcript and scene timestamps provided.\n\n"
        f"SCENES:\n{json.dumps(scenes[:80])}\nTRANSCRIPT:\n{transcript[:24000]}"
    )
    async with httpx.AsyncClient(timeout=240) as client:
        response = await client.post(
            f"{base_url.rstrip('/')}/api/chat",
            json={"model": model, "stream": False, "format": "json", "messages": [
                {"role": "system", "content": "You are a careful video editing analyst. Never promise virality."},
                {"role": "user", "content": prompt},
            ]},
        )
        response.raise_for_status()
    try:
        output = json.loads(response.json()["message"]["content"])
        if not isinstance(output, dict):
            raise ValueError("The model response is not a JSON object")
        for key in ("video_summary", "best_moments", "weak_sections", "suggested_hooks", "engagement_score", "recommendations"):
            if key not in output:
                raise ValueError(f"The model response is missing {key}")
        score = int(output["engagement_score"])
        if not 0 <= score <= 100:
            raise ValueError("Engagement score must be between 0 and 100")
        output["engagement_score"] = score
        return output
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"Ollama returned an invalid analysis response: {exc}") from exc


async def analyze_job(job_id: str, mongo_client: AsyncMongoClient | None = None) -> bool:
    settings = get_settings()
    owns_client = mongo_client is None
    client = mongo_client if mongo_client is not None else await connect_database(settings)
    Path(settings.temporary_directory).mkdir(parents=True, exist_ok=True)
    job: EditingJob | None = None
    try:
        job = await EditingJob.get(job_id)
        if job is None:
            raise RuntimeError("Editing job not found")
        video = await UploadedVideo.get(job.video_id)
        project = await Project.get(job.project_id)
        if video is None or project is None:
            raise RuntimeError("Project video metadata is missing")
        s3 = storage_client(settings)
        with tempfile.TemporaryDirectory(dir=settings.temporary_directory) as directory:
            local_path = Path(directory) / Path(video.original_filename).name
            await set_progress(job, 5, "Downloading original video")
            await asyncio.to_thread(s3.download_file, settings.s3_bucket, video.s3_key, str(local_path))
            await set_progress(job, 20, "Detecting scene changes")
            scenes = await asyncio.to_thread(extract_scenes, local_path)
            await set_progress(job, 42, "Transcribing speech with Whisper")
            result = await asyncio.to_thread(
                transcribe, local_path, settings.whisper_model, job.options.get("transcription_language"),
            )
            transcript = str(result.get("text", "")).strip()
            segments = [
                {"start": float(item["start"]), "end": float(item["end"]), "text": str(item["text"]).strip()}
                for item in result.get("segments", [])
            ]
            if not transcript:
                raise RuntimeError("Whisper did not detect any speech in this video")
            await set_progress(job, 72, "Generating analysis with Ollama")
            ai = await ask_ollama(transcript, scenes, settings.ollama_model, settings.ollama_base_url)
            duration = video.duration or 0
            best = [
                item for item in ai["best_moments"]
                if isinstance(item, dict) and float(item.get("start", -1)) >= 0
                and float(item.get("end", 0)) > float(item.get("start", -1))
                and float(item.get("end", duration + 1)) <= duration
            ]
            analysis = VideoAnalysis(
                project_id=project.id, user_id=job.user_id, video_id=video.id,
                transcription=transcript, transcript_segments=segments, scene_analysis=scenes,
                video_summary=str(ai["video_summary"]), best_moments=best,
                weak_sections=ai["weak_sections"], suggested_hooks=ai["suggested_hooks"],
                engagement_score=ai["engagement_score"], recommendations=ai["recommendations"],
            )
            async with database_session(client, settings.mongodb_transactions_enabled) as session:
                previous = await VideoAnalysis.find_one({"video_id": video.id}, session=session)
                if previous:
                    await previous.delete(session=session)
                await analysis.insert(session=session)
                job.status = JobState.completed
                job.progress = 100
                job.current_stage = "Analysis complete"
                job.completed_at = datetime.now(timezone.utc)
                await job.save(session=session)
                project.status = ProjectState.ready
                project.updated_at = datetime.now(timezone.utc)
                await project.save(session=session)
            return True
    except Exception as exc:
        logger.exception("Analysis job %s failed", job_id)
        if job:
            job.status = JobState.failed
            job.current_stage = "Analysis failed"
            job.error_message = str(exc)[:800]
            job.completed_at = datetime.now(timezone.utc)
            await job.save()
            project = await Project.get(job.project_id)
            if project:
                project.status = ProjectState.failed
                project.updated_at = datetime.now(timezone.utc)
                await project.save()
        return False
    finally:
        if owns_client:
            await client.close()


def render_command(source: Path, destination: Path, aspect_ratio: str, editing_style: str, subtitle_path: Path | None, ffmpeg: str, has_audio: bool = True) -> list[str]:
    dimensions = {"9:16": "1080:1920", "16:9": "1920:1080", "1:1": "1080:1080"}
    style_filters = {
        "cinematic": ["eq=contrast=1.12:saturation=0.86", "vignette=PI/5"],
        "high-energy": ["eq=contrast=1.15:saturation=1.18", "unsharp=5:5:0.7:5:5:0"],
        "educational": ["eq=contrast=1.08:brightness=0.02", "unsharp=5:5:0.5:5:5:0"],
        "podcast": ["eq=contrast=1.05:saturation=1.06"],
        "talking-head": ["eq=contrast=1.05:brightness=0.02", "unsharp=5:5:0.25:5:5:0"],
        "storytelling": ["eq=contrast=1.08:saturation=1.08", "vignette=PI/4"],
        "minimal-professional": ["eq=contrast=1.02:saturation=1.0"],
    }
    width, height = dimensions[aspect_ratio].split(":")
    filters = [f"scale={width}:{height}:force_original_aspect_ratio=increase", f"crop={width}:{height}", "setsar=1"]
    normalized_style = editing_style.lower().replace(" ", "-")
    filters.extend(style_filters.get(normalized_style, style_filters["talking-head"]))
    if subtitle_path:
        escaped = str(subtitle_path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        subtitle_filter = f"subtitles='{escaped}'"
        if subtitle_path.suffix.lower() != ".ass":
            subtitle_filter += ":force_style='FontName=Arial,FontSize=18,Outline=2,Shadow=1,Alignment=2,MarginV=72'"
        filters.append(subtitle_filter)
    command = [ffmpeg, "-y", "-i", str(source), "-map", "0:v:0", "-map", "0:a?"]
    command.extend(["-vf", ",".join(filters), "-c:v", "libx264", "-preset", "medium", "-crf", "21"])
    if has_audio:
        audio_filter = "highpass=f=80,lowpass=f=12000,loudnorm=I=-16:TP=-1.5:LRA=11" if normalized_style == "podcast" else "loudnorm=I=-16:TP=-1.5:LRA=11"
        command.extend(["-af", audio_filter, "-c:a", "aac", "-b:a", "192k"])
    else:
        command.append("-an")
    command.extend(["-movflags", "+faststart", str(destination)])
    return command


def infer_caption_theme(content: str) -> str:
    text = content.casefold()
    themes = {
        "gaming": ("gaming", "gameplay", "esports", "streamer"),
        "fitness": ("fitness", "workout", "gym", "exercise", "training"),
        "food": ("recipe", "cooking", "food", "kitchen", "baking"),
        "tech": ("software", "coding", "programming", "artificial intelligence", "machine learning", "technology", "developer"),
        "business": ("business", "startup", "marketing", "entrepreneur", "sales"),
        "education": ("tutorial", "lesson", "course", "education", "learning", "explains"),
    }
    return next((theme for theme, keywords in themes.items() if any(keyword in text for keyword in keywords)), "creator")


def _ass_color(rgb: str) -> str:
    return f"&H00{rgb[5:7]}{rgb[3:5]}{rgb[1:3]}"


def make_animated_captions(
    segments: list[dict[str, Any]],
    path: Path,
    aspect_ratio: str,
    editing_style: str,
    content: str,
) -> None:
    dimensions = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
    accents = {
        "gaming": "#9BFF63",
        "fitness": "#FF8D55",
        "food": "#FFE16B",
        "tech": "#61E5FF",
        "business": "#7CE0C3",
        "education": "#B89CFF",
        "creator": "#D19BFF",
    }
    styles = {
        "talking-head": ("Arial", 1, 0, 5),
        "podcast": ("Arial", 1, 0, 5),
        "educational": ("Arial", 1, 0, 5),
        "storytelling": ("Georgia", 1, 0, 4),
        "cinematic": ("Georgia", 0, 1, 4),
        "high-energy": ("Arial Black", 1, 0, 6),
        "minimal-professional": ("Arial", 0, 0, 3),
    }
    width, height = dimensions[aspect_ratio]
    normalized_style = editing_style.lower().replace(" ", "-")
    font_name, bold, italic, outline = styles.get(normalized_style, styles["talking-head"])
    caption_text = f"{content} {' '.join(str(segment.get('text', '')) for segment in segments)}"
    if re.search(r"[\u0900-\u097f]", caption_text):
        font_name = "Nirmala UI" if os.name == "nt" else "Noto Sans Devanagari"
    font_size = {"9:16": 66, "16:9": 46, "1:1": 56}[aspect_ratio]
    if normalized_style == "high-energy":
        font_size += 8
    elif normalized_style == "minimal-professional":
        font_size -= 4
    accent = _ass_color(accents[infer_caption_theme(content)])
    safe_bottom = int(height * 0.16)
    max_line_chars = {"9:16": 24, "16:9": 40, "1:1": 30}[aspect_ratio]
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: ViralCut,{font_name},{font_size},&H00FFFFFF,{accent},&H00120D19,&H880B0810,{bold},{italic},0,0,100,100,1,0,1,{outline},2,2,55,55,{safe_bottom},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    def timestamp(seconds: float) -> str:
        centiseconds = max(0, round(seconds * 100))
        hours, remainder = divmod(centiseconds, 360000)
        minutes, remainder = divmod(remainder, 6000)
        whole_seconds, fractional = divmod(remainder, 100)
        return f"{hours}:{minutes:02}:{whole_seconds:02}.{fractional:02}"

    for segment in segments:
        start = float(segment.get("start", 0))
        end = float(segment.get("end", 0))
        words = re.sub(r"\s+", " ", str(segment.get("text", ""))).strip().split()
        if end <= start or not words:
            continue
        total_centiseconds = max(len(words), round((end - start) * 100))
        weights = [max(1, len(re.sub(r"\W", "", word))) for word in words]
        weight_total = sum(weights)
        highlighted_words = []
        line_chars = 0
        for word, weight in zip(words, weights):
            duration = max(1, round(total_centiseconds * weight / weight_total))
            safe_word = word.replace("{", "(").replace("}", ")")
            if normalized_style == "high-energy":
                safe_word = safe_word.upper()
            if line_chars and line_chars + len(safe_word) + 1 > max_line_chars:
                highlighted_words.append(r"\N")
                line_chars = 0
            highlighted_words.append(f"{{\\kf{duration}}}{safe_word}")
            line_chars += len(safe_word) + 1
        if normalized_style == "high-energy":
            animation = r"{\an2\pos(%d,%d)\fad(60,80)\fscx78\fscy78\t(0,110,\fscx112\fscy112)\t(110,180,\fscx100\fscy100)}" % (width // 2, height - safe_bottom)
        else:
            animation = r"{\an2\pos(%d,%d)\fad(120,100)\fscx94\fscy94\t(0,170,\fscx100\fscy100)}" % (width // 2, height - safe_bottom)
        lines.append(
            f"Dialogue: 0,{timestamp(start)},{timestamp(end)},ViralCut,,0,0,0,,{animation}{' '.join(highlighted_words)}"
        )

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def make_srt(segments: list[dict[str, Any]], path: Path) -> None:
    def timestamp(value: float) -> str:
        milliseconds = round(value * 1000)
        hours, remainder = divmod(milliseconds, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        seconds, millis = divmod(remainder, 1000)
        return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"

    with path.open("w", encoding="utf-8") as file:
        for index, segment in enumerate(segments, start=1):
            text = re.sub(r"\s+", " ", str(segment.get("text", ""))).strip()
            if not text:
                continue
            file.write(f"{index}\n{timestamp(float(segment['start']))} --> {timestamp(float(segment['end']))}\n{text}\n\n")


async def render_job(job_id: str, mongo_client: AsyncMongoClient | None = None) -> bool:
    settings = get_settings()
    owns_client = mongo_client is None
    client = mongo_client if mongo_client is not None else await connect_database(settings)
    Path(settings.temporary_directory).mkdir(parents=True, exist_ok=True)
    job: EditingJob | None = None
    try:
        job = await EditingJob.get(job_id)
        if job is None:
            raise RuntimeError("Editing job not found")
        video = await UploadedVideo.get(job.video_id)
        if video is None:
            raise RuntimeError("Uploaded video metadata is missing")
        analysis = await VideoAnalysis.find_one({"video_id": video.id, "user_id": job.user_id})
        s3 = storage_client(settings)
        with tempfile.TemporaryDirectory(dir=settings.temporary_directory) as directory:
            root = Path(directory)
            source = root / Path(video.original_filename).name
            target = root / "viralcut-export.mp4"
            await set_progress(job, 10, "Downloading source video")
            await asyncio.to_thread(s3.download_file, settings.s3_bucket, video.s3_key, str(source))
            subtitles = None
            if analysis and analysis.transcript_segments:
                subtitles = root / "captions.ass"
                content_context = " ".join([
                    analysis.video_summary,
                    analysis.transcription,
                    *analysis.recommendations,
                ])
                make_animated_captions(
                    analysis.transcript_segments, subtitles,
                    str(job.options["aspect_ratio"]), str(job.options["editing_style"]), content_context,
                )
            await set_progress(job, 30, "Rendering with FFmpeg")
            options = job.options
            command = render_command(
                source, target, str(options["aspect_ratio"]), str(options["editing_style"]),
                subtitles, settings.ffmpeg_binary, video.has_audio,
            )
            process = await run_command(command)
            if process.returncode:
                raise RuntimeError(f"FFmpeg render failed: {process.stderr.decode(errors='replace')[-1000:]}")
            await set_progress(job, 85, "Saving rendered export")
            key = f"users/{job.user_id}/projects/{job.project_id}/exports/{job.id}.mp4"
            await asyncio.to_thread(s3.upload_file, str(target), settings.s3_bucket, key, ExtraArgs={"ContentType": "video/mp4"})
            stat = target.stat()
            export = ExportedVideo(
                project_id=job.project_id, user_id=job.user_id, job_id=job.id, video_id=video.id,
                s3_key=key, format="mp4", resolution={"9:16": "1080x1920", "16:9": "1920x1080", "1:1": "1080x1080"}[str(options["aspect_ratio"])],
                aspect_ratio=str(options["aspect_ratio"]), duration=video.duration, file_size=stat.st_size,
            )
            async with database_session(client, settings.mongodb_transactions_enabled) as session:
                await export.insert(session=session)
                job.result_key = key
                job.status = JobState.completed
                job.progress = 100
                job.current_stage = "Render complete"
                job.completed_at = datetime.now(timezone.utc)
                await job.save(session=session)
                project = await Project.get(job.project_id, session=session)
                if project:
                    project.status = ProjectState.ready
                    project.updated_at = datetime.now(timezone.utc)
                    await project.save(session=session)
            return True
    except Exception as exc:
        logger.exception("Render job %s failed", job_id)
        if job:
            job.status = JobState.failed
            job.current_stage = "Render failed"
            job.error_message = str(exc)[:800]
            job.completed_at = datetime.now(timezone.utc)
            await job.save()
            project = await Project.get(job.project_id)
            if project:
                project.status = ProjectState.failed
                project.updated_at = datetime.now(timezone.utc)
                await project.save()
        return False
    finally:
        if owns_client:
            await client.close()
