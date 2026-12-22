#!/usr/bin/env python3
"""Inspect a local video. No URL fetch, remote model or automatic installation."""
import argparse
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys


def run(command, seconds=120):
    try:
        return subprocess.run(command, capture_output=True,
                              encoding="utf-8", errors="replace", timeout=seconds, check=False)
    except subprocess.TimeoutExpired:
        raise ValueError("Media tool timed out") from None


def probe(video):
    r = run(["ffprobe","-v","error","-protocol_whitelist","file,pipe","-show_entries",
             "format=duration:stream=codec_type,duration,width,height,avg_frame_rate","-of","json",str(video)], 45)
    info = json.loads(r.stdout or "{}")
    streams = info.get("streams", [])
    track = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not track:
        raise ValueError("No decodable video stream")
    duration = float(track.get("duration") or info["format"]["duration"])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("No reliable duration")
    return duration, track, any(s.get("codec_type") == "audio" for s in streams)


def timestamps(duration, override, cuts):
    if override:
        raw = [float(t) for t in override.split(",") if t.strip()]
        if not raw or len(raw)>120 or any(not math.isfinite(t) or t < 0 for t in raw):
            raise ValueError("Provide 1-120 non-negative finite timestamps")
    else:
        raw = [0, duration/2, max(0, duration - min(.3,duration*.25))]
        raw += [t for t in (.25,.5,1,1.5,2,2.5,3) if t < duration] + cuts[:20]
    return sorted(set(round(t, 6) for t in raw))


def extract(video, out, at="", scenes=False, audio=False):
    if not video.is_file():
        raise ValueError("Supply a readable local video file, not a web address")
    for name in ("ffprobe", "ffmpeg"):
        if not shutil.which(name):
            raise ValueError(name + " unavailable. Use native media tools or report missing evidence.")
    dur, track, has_audio = probe(video.resolve())
    out.mkdir(parents=True, exist_ok=False)
    base = ["ffmpeg","-nostdin","-hide_banner","-nostats","-n","-protocol_whitelist","file,pipe"]
    inp = ["-i", str(video.resolve())]
    cuts, issues = [], []
    if scenes:
        r = run(base + inp + ["-t","180","-an","-vf","scale=320:-2,select='gt(scene,0.32)',showinfo",
                              "-f","null","-"])
        if r.returncode:
            issues.append("scene analysis failed")
        else:
            cuts = sorted(set(float(t) for t in re.findall(r"pts_time:\s*([\d.]+)",r.stderr)
                              if 0 < float(t) < dur))
    times = timestamps(dur, at, cuts)
    made = []
    for i, sec in enumerate(times):
        name = f"{i:03d}_{sec:.6f}s.jpg"
        dest = out/name
        if sec >= dur:
            issues.append(f"{sec}s outside video")
            continue
        r = run(base + ["-ss",str(sec)] + inp + ["-map","0:v:0","-frames:v","1","-q:v","3",str(dest)])
        if r.returncode or not dest.exists() or dest.stat().st_size == 0:
            issues.append(f"{sec}s no frame")
            continue
        made.append(dict(requested_second=sec, file=name))
    wav = None
    if audio:
        if not has_audio:
            issues.append("no audio stream")
        else:
            r = run(base + inp + ["-t","180","-vn","-ac","1","-ar","16000",str(out/"speech.wav")])
            if r.returncode == 0 and (out/"speech.wav").exists():
                wav = "speech.wav"
            else:
                issues.append("audio export failed")
    data = dict(duration=dur, video=track, audio_present=has_audio, local_audio=wav,
                candidate_cuts=cuts, requested=len(times), frames=made, issues=issues,
                visual_reviewed=False, audio_reviewed=False)
    (out/"manifest.json").write_text(json.dumps(data, ensure_ascii=False, indent=2),encoding="utf-8")
    for item in made:
        print(out/item["file"])
    for problem in issues:
        print("warning:", problem, file=sys.stderr)
    return 1 if not made else 2 if issues else 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--video", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, default=Path("frames"))
    p.add_argument("--at", default="", help="optional comma-separated seconds")
    p.add_argument("--scenes", action="store_true", help="candidate cuts in first 180 seconds")
    p.add_argument("--audio", action="store_true", help="local mono WAV for first 180 seconds")
    a = p.parse_args()
    try:
        return extract(a.video, a.out_dir, a.at, a.scenes, a.audio)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("Cannot extract:", e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
