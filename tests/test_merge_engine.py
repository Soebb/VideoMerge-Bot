import asyncio
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers.merge_engine import merge_videos


FFMPEG_AVAILABLE = shutil.which("ffmpeg") and shutil.which("ffprobe")


@unittest.skipUnless(FFMPEG_AVAILABLE, "FFmpeg and FFprobe are required")
class MergeEngineIntegrationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.clip_a = self.root / "clip-a.mp4"
        self.clip_b = self.root / "clip-b.mp4"

    def tearDown(self):
        self.temp.cleanup()

    def create_audio_video_clip(self, path):
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=1",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", str(path),
            ],
            check=True,
        )

    def create_different_video_only_clip(self, path):
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=480x360:rate=24:duration=1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
            ],
            check=True,
        )

    async def test_matching_clips_use_stream_copy(self):
        self.create_audio_video_clip(self.clip_a)
        output = self.root / "joined.mp4"

        merged, method, result = await merge_videos(
            [self.clip_a, self.clip_a], output
        )

        self.assertEqual(method, "stream-copy")
        self.assertTrue(Path(merged).is_file())
        self.assertGreater(float(result["format"]["duration"]), 1.8)

    async def test_mixed_clips_are_normalized_and_decodable(self):
        self.create_audio_video_clip(self.clip_a)
        self.create_different_video_only_clip(self.clip_b)
        output = self.root / "normalized.mp4"

        merged, method, result = await merge_videos(
            [self.clip_a, self.clip_b], output
        )

        self.assertEqual(method, "normalized-reencode")
        self.assertTrue(Path(merged).is_file())
        self.assertGreater(float(result["format"]["duration"]), 1.8)

        probe = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries",
                "stream=codec_type,width,height", "-of", "json", str(output),
            ],
            check=True, capture_output=True, text=True,
        )
        streams = json.loads(probe.stdout)["streams"]
        self.assertTrue(any(s["codec_type"] == "video" for s in streams))
        self.assertTrue(any(s["codec_type"] == "audio" for s in streams))
        video = next(s for s in streams if s["codec_type"] == "video")
        self.assertEqual((video["width"], video["height"]), (320, 240))


if __name__ == "__main__":
    unittest.main()
