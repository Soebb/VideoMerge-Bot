# (c) Shrimadhav U K & @AbirHasan2005
"""FFmpeg helpers used by the Telegram bot."""

import asyncio
import os
import time
from pathlib import Path
from subprocess import check_output

from configs import Config
from pyrogram.types import Message

from helpers.merge_engine import MergeError, merge_videos


async def MergeVideo(vid_list: str, user_id: int, message: Message, format_: str):
    """Merge queued video paths in order using the adaptive merge engine.

    vid_list remains a pipe-separated string for compatibility with the
    existing bot callback. Paths created by the bot do not contain pipe chars.
    """
    paths = [item for item in vid_list.split("|") if item]
    extension = (format_ or "mp4").lower().lstrip(".")
    if extension not in {"mp4", "mkv", "webm"}:
        extension = "mp4"

    output_dir = Path(Config.DOWN_PATH) / str(user_id)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"[@AbirHasan2005]_Merged.{extension}"

    try:
        await message.edit("Analyzing video streams with FFprobe ...")
        merged_path, method, result = await merge_videos(paths, output_path)
        duration = result.get("format", {}).get("duration", "unknown")
        await message.edit(
            "Video merge completed and validated.\n"
            f"Method: {method}\n"
            f"Duration: {duration} seconds"
        )
        return merged_path
    except (MergeError, OSError, asyncio.SubprocessError) as exc:
        print(f"Video merge failed for user {user_id}: {exc}")
        await message.edit("Failed to merge videos. The input files may be damaged or incompatible.")
        return None


async def cult_small_video(video_file, output_directory, start_time, end_time, format_):
    output_directory = str(output_directory)
    os.makedirs(output_directory, exist_ok=True)
    output_file = os.path.join(
        output_directory,
        f"{time.time_ns()}.{format_.lower().lstrip('.')}",
    )
    command = [
        "ffmpeg", "-hide_banner", "-nostdin", "-y",
        "-ss", str(start_time), "-i", str(video_file),
        "-to", str(end_time), "-async", "1", "-strict", "-2",
        output_file,
    ]
    process = await asyncio.create_subprocess_exec(
        *command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await process.communicate()
    if process.returncode == 0 and os.path.isfile(output_file):
        return output_file
    print(f"Sample video generation failed: {stderr.decode(errors='replace')[-1500:]}")
    return None


async def generate_screen_shots(video_file, output_directory, no_of_photos, duration):
    images = []
    if no_of_photos <= 0 or duration <= 0:
        return images

    os.makedirs(output_directory, exist_ok=True)
    step = duration / (no_of_photos + 1)
    for index in range(no_of_photos):
        timestamp = min(duration - 0.1, step * (index + 1))
        if timestamp < 0:
            continue
        image_path = os.path.join(
            output_directory, f"{time.time_ns()}_{index}.jpg"
        )
        command = [
            "ffmpeg", "-hide_banner", "-nostdin", "-y",
            "-ss", f"{timestamp:.3f}", "-i", str(video_file),
            "-frames:v", "1", "-q:v", "2", image_path,
        ]
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await process.communicate()
        if process.returncode == 0 and os.path.isfile(image_path):
            images.append(image_path)
        else:
            print(f"Thumbnail frame extraction failed: {stderr.decode(errors='replace')[-800:]}")
    return images


def get_audio_codec(filepath):
    output = check_output(
        [
            "ffprobe", "-v", "error", "-select_streams", "a:0",
            "-show_entries", "stream=codec_name,codec_tag_string",
            "-of", "default=nokey=1:noprint_wrappers=1", filepath,
        ]
    )
    return output.decode("utf-8").split()
