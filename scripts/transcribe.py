#!/usr/bin/env python3
"""Attach local timestamped segments to one evidence card. No model download."""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import wave


def segments(data):
    raw = data.get("segments") if isinstance(data,dict) else data
    if not isinstance(raw,list) or not raw:
        raise ValueError("No timestamped speech segments")
    result = []
    for x in raw:
        if not isinstance(x,dict):
            raise ValueError("Expected segment objects")
        start,end,text = x.get("start"),x.get("end"),x.get("text")
        if (not all(type(t) in (int,float) and math.isfinite(t) for t in (start,end))
                or not 0<=start<end or (result and start<result[-1]["start"])
                or not isinstance(text,str) or not text.strip()):
            raise ValueError("Invalid or out-of-order segment")
        result.append(dict(start=start,end=end,text=text.strip()))
    return result


def timed(audio, data):
    """Clip decoder padding to the actual PCM track. Silence is not a transcript."""
    try:
        with wave.open(str(audio),"rb") as wav:
            end=wav.getnframes()/wav.getframerate()
    except (wave.Error,EOFError) as e:
        raise ValueError("Expected PCM WAV") from e
    return segments([dict(s,end=min(end,s["end"])) for s in segments(data) if s["start"]<end])


def local(audio, model, language=None):
    if model and model.suffix.lower()==".bin":
        if not model.is_file() or not audio.is_file() or audio.suffix.lower()!=".wav":
            raise ValueError("A trusted local GGML model and WAV file are required")
        try:
            from pywhispercpp.model import Model
            engine=Model(str(model.resolve()),n_threads=3,print_progress=False,print_realtime=False,
                         redirect_whispercpp_logs_to=None)
            parts=engine.transcribe(str(audio.resolve()),language=language or "auto")
            return timed(audio,[dict(start=p.t0/100,end=p.t1/100,text=p.text) for p in parts
                             if p.t1>p.t0 and p.text.strip()])
        except Exception:
            raise ValueError("Check pywhispercpp, local model and audio. No transcript confirmed.") from None
    exe = shutil.which("whisper")
    if not exe or not shutil.which("ffmpeg"):
        raise ValueError("Local Whisper and FFmpeg required. Import timestamped JSON instead.")
    if not audio.is_file() or audio.suffix.lower()!=".wav":
        raise ValueError("Choose an existing local WAV file")
    if not model or not model.is_file() or model.suffix.lower()!=".pt":
        raise ValueError("Choose an existing trusted local Whisper .pt checkpoint")
    with tempfile.TemporaryDirectory() as td:
        cmd=[exe,str(audio.resolve()),"--model",str(model.resolve()),"--output_dir",td,
             "--output_format","json","--task","transcribe","--verbose","False"]
        if language:
            cmd.extend(["--language",language])
        run=subprocess.run(cmd,timeout=1800,capture_output=True,check=False)
        result=Path(td)/(audio.stem+".json")
        if run.returncode or not result.is_file():
            raise ValueError("No usable local transcript. Inspect audio and model compatibility.")
        return timed(audio,json.loads(result.read_text(encoding="utf-8-sig")))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--template",type=Path,required=True)
    p.add_argument("--ref",required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--audio",type=Path)
    g.add_argument("--segments",type=Path)
    p.add_argument("--model",type=Path)
    p.add_argument("--language")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    try:
        if a.out.exists() or not a.out.parent.is_dir():
            raise ValueError("Choose a new output file")
        items=json.loads(a.template.read_text(encoding="utf-8-sig"))
        matches=[r for r in items if r.get("ref")==a.ref]
        if len(matches)!=1:
            raise ValueError("Expected exactly one matching evidence reference")
        note={k:matches[0][k] for k in ("ref","platform","country","id","as_of")}
        if a.segments:
            note["transcript"]=segments(json.loads(a.segments.read_text(encoding="utf-8-sig")))
            note["transcript_source"]="已导入时间戳，未自动回听"
        else:
            note["transcript"]=local(a.audio,a.model,a.language)
            note["transcript_source"]="本机 Whisper，未自动回听"
        with a.out.open("x",encoding="utf-8") as out:
            json.dump(note,out,ensure_ascii=False,indent=2)
        print(a.out)
        return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.TimeoutExpired) as exc:
        print("No transcript saved:",exc,file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
