"""Reliable sequential video concatenation powered by FFmpeg and FFprobe.

The engine prefers packet-level concatenation when stream layouts and timing
parameters match. Otherwise it decodes, normalizes, and concatenates the clips.
"""
import asyncio
import json
import os
import tempfile
from fractions import Fraction
from pathlib import Path


class MergeError(RuntimeError):
    """Raised when probing, concatenation, or output validation fails."""


PROBE_FIELDS = (
    "codec_type,codec_name,profile,width,height,pix_fmt,level,sample_rate,"
    "channels,channel_layout,time_base,r_frame_rate,avg_frame_rate,"
    "sample_aspect_ratio,field_order,bits_per_raw_sample,extradata_hash,"
    "color_range,color_space,color_transfer,color_primaries,chroma_location"
)


async def _run(command, *, timeout=None):
    process = await asyncio.create_subprocess_exec(
        *command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout)
    except asyncio.TimeoutError as exc:
        process.kill()
        await process.communicate()
        raise MergeError(f"Command timed out: {command[0]}") from exc
    return process.returncode, stdout, stderr


async def probe(path):
    command = [
        "ffprobe", "-v", "error", "-show_data_hash", "sha256",
        "-show_entries", f"format=duration:stream={PROBE_FIELDS}",
        "-of", "json", str(path),
    ]
    code, stdout, stderr = await _run(command, timeout=90)
    if code != 0:
        raise MergeError(
            f"FFprobe could not read {path}: {stderr.decode(errors='replace')[-1500:]}"
        )
    try:
        data = json.loads(stdout.decode("utf-8"))
        streams = data.get("streams", [])
        duration = float(data.get("format", {}).get("duration") or 0)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise MergeError(f"Invalid FFprobe response for {path}") from exc

    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    if not video_streams:
        raise MergeError(f"No video stream found in {path}")
    if duration <= 0:
        raise MergeError(f"Could not determine a valid duration for {path}")
    return {"streams": streams, "video": video_streams[0], "duration": duration}


def _stream_signature(info):
    """Properties that must match for safe concat-demuxer stream copy."""
    keys = (
        "codec_type", "codec_name", "profile", "width", "height", "pix_fmt",
        "level", "sample_rate", "channels", "channel_layout", "time_base",
        "r_frame_rate", "avg_frame_rate", "sample_aspect_ratio", "field_order",
        "bits_per_raw_sample", "extradata_hash", "color_range", "color_space",
        "color_transfer", "color_primaries", "chroma_location",
    )
    return tuple((key, info.get(key)) for key in keys)


def _can_stream_copy(probes):
    first = probes[0]["streams"]
    if not first:
        return False
    first_signature = [_stream_signature(s) for s in first]
    for item in probes[1:]:
        streams = item["streams"]
        if len(streams) != len(first):
            return False
        if [_stream_signature(s) for s in streams] != first_signature:
            return False
    return True


def _ffconcat_quote(path):
    value = str(Path(path).resolve())
    return "'" + value.replace("\\", "\\\\").replace("'", "'\\''") + "'"


async def _stream_copy(paths, output_path, work_dir):
    listing = Path(work_dir) / "inputs.ffconcat"
    listing.write_text(
        "ffconcat version 1.0\n" +
        "".join(f"file {_ffconcat_quote(path)}\n" for path in paths),
        encoding="utf-8",
    )
    command = [
        "ffmpeg", "-hide_banner", "-nostdin", "-y",
        "-f", "concat", "-safe", "0", "-i", str(listing),
        "-map", "0:v:0", "-map", "0:a:0?",
        "-c", "copy",
    ]
    if Path(output_path).suffix.lower() == ".mp4":
        command.extend(["-movflags", "+faststart"])
    command.append(str(output_path))
    return await _run(command)


def _target_frame_rate(video_stream):
    for key in ("avg_frame_rate", "r_frame_rate"):
        value = video_stream.get(key)
        try:
            rate = float(Fraction(value))
        except (ValueError, ZeroDivisionError, TypeError):
            continue
        if 1 <= rate <= 120:
            return rate
    return 30.0


async def _normalize_and_concat(paths, probes, output_path):
    count = len(paths)
    first_video = probes[0]["video"]
    width = max(2, int(first_video.get("width") or 1280))
    height = max(2, int(first_video.get("height") or 720))
    width += width % 2
    height += height % 2
    target_fps = _target_frame_rate(first_video)

    command = ["ffmpeg", "-hide_banner", "-nostdin", "-y"]
    for path in paths:
        command.extend(["-i", str(path)])

    # A silent audio input is added for every clip that has no audio stream.
    silence_inputs = {}
    next_input = len(paths)
    for index, item in enumerate(probes):
        has_audio = any(s.get("codec_type") == "audio" for s in item["streams"])
        if not has_audio:
            silence_inputs[index] = next_input
            command.extend([
                "-f", "lavfi", "-t", f"{item['duration']:.6f}",
                "-i", "anullsrc=r=48000:cl=stereo",
            ])
            next_input += 1

    filters = []
    concat_inputs = []
    for index, item in enumerate(probes):
        duration = item["duration"]
        filters.append(
            f"[{index}:v:0]"
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
            f"setsar=1,fps={target_fps:.6f},format=yuv420p,setpts=PTS-STARTPTS[v{index}]"
        )
        concat_inputs.append(f"[v{index}]")

        audio_stream = next(
            (s for s in item["streams"] if s.get("codec_type") == "audio"),
            None,
        )
        if audio_stream:
            filters.append(
                f"[{index}:a:0]"
                f"aresample=48000,"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"apad,atrim=duration={duration:.6f},"
                f"asetpts=PTS-STARTPTS[a{index}]"
            )
        else:
            silence_index = silence_inputs[index]
            filters.append(
                f"[{silence_index}:a:0]"
                f"atrim=duration={duration:.6f},"
                f"asetpts=PTS-STARTPTS[a{index}]"
            )
        concat_inputs.append(f"[a{index}]")

    filters.append(
        "".join(concat_inputs) + f"concat=n={count}:v=1:a=1[vout][aout]"
    )
    command.extend(["-filter_complex", ";".join(filters)])
    command.extend(["-map", "[vout]", "-map", "[aout]"])

    extension = Path(output_path).suffix.lower()
    if extension == ".webm":
        command.extend([
            "-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0",
            "-c:a", "libopus", "-b:a", "128k",
        ])
    else:
        command.extend([
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        ])
        if extension == ".mp4":
            command.extend(["-movflags", "+faststart"])
    command.append(str(output_path))
    return await _run(command)


async def _validate_output(path):
    if not os.path.isfile(path) or os.path.getsize(path) <= 0:
        raise MergeError("FFmpeg did not create a non-empty output file")

    result = await probe(path)
    command = [
        "ffmpeg", "-hide_banner", "-nostdin", "-v", "error",
        "-i", str(path), "-map", "0:v:0", "-map", "0:a:0?",
        "-f", "null", "-",
    ]
    code, _, stderr = await _run(command, timeout=180)
    if code != 0:
        raise MergeError(
            "Output failed full decode validation: "
            + stderr.decode(errors="replace")[-2000:]
        )
    return result


async def merge_videos(input_paths, output_path):
    """Merge clips in the supplied order and return (path, method, probe)."""
    paths = [str(Path(p)) for p in input_paths]
    if len(paths) < 2:
        raise MergeError("At least two input videos are required")
    for path in paths:
        if not os.path.isfile(path):
            raise MergeError(f"Input file does not exist: {path}")

    output_path = str(Path(output_path))
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    probes = []
    for path in paths:
        probes.append(await probe(path))

    last_error = None
    with tempfile.TemporaryDirectory(prefix="videomerge-") as work_dir:
        if _can_stream_copy(probes):
            code, _, stderr = await _stream_copy(paths, output_path, work_dir)
            if code == 0:
                try:
                    result = await _validate_output(output_path)
                    return output_path, "stream-copy", result
                except MergeError as exc:
                    last_error = exc
            else:
                last_error = MergeError(
                    "Stream-copy concat failed: "
                    + stderr.decode(errors="replace")[-2000:]
                )
            if os.path.exists(output_path):
                os.remove(output_path)

        code, _, stderr = await _normalize_and_concat(
            paths, probes, output_path
        )
        if code != 0:
            if os.path.exists(output_path):
                os.remove(output_path)
            detail = stderr.decode(errors="replace")[-2500:]
            raise MergeError(
                f"Normalized concat failed: {detail}"
            ) from last_error

        try:
            result = await _validate_output(output_path)
        except MergeError:
            if os.path.exists(output_path):
                os.remove(output_path)
            raise
        return output_path, "normalized-reencode", result
