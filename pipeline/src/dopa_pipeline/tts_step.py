"""音声ステップ: ショートの台本のセリフを VOICEVOX で読み上げ、1 本の音声につなぐ（本番では Fargate で動く）。

セリフごとの開始・終了の秒数は、合成した音声の実際の長さから決める（LLM には秒数を決めさせない）。
画面の Remotion Player は、この秒数で字幕と話者の切り替えを描く。

    DOPA_VOICEVOX_URL           VOICEVOX Engine の URL（既定は http://127.0.0.1:50021）
    DOPA_VOICEVOX_WAIT_SECONDS  VOICEVOX Engine が応答するまで待つ上限（既定 0 = 待たない）
"""

import io
import os
import time
import wave

import httpx

from dopa_pipeline.backend import DataApi, Row
from dopa_pipeline.jobs import now, run_job
from dopa_pipeline.parse_step import load_material
from dopa_pipeline.storage import Storage, material_key

# VOICEVOX の話者 id（ノーマルのスタイル）。クレジット表記は画面が出す
SPEAKERS = {"zundamon": 3, "metan": 2}
SPEED_SCALE = 1.15
# 冒頭・セリフの間・シーンの間・末尾の無音（秒）
LEAD_IN, LINE_GAP, SCENE_GAP, TAIL = 0.3, 0.25, 0.6, 0.8


class Voicevox:
    def __init__(self, base_url: str, wait_seconds: int = 0):
        self.client = httpx.Client(base_url=base_url, timeout=120)
        self.wait_seconds = wait_seconds

    @classmethod
    def from_env(cls) -> "Voicevox":
        return cls(
            os.environ.get("DOPA_VOICEVOX_URL", "http://127.0.0.1:50021"),
            int(os.environ.get("DOPA_VOICEVOX_WAIT_SECONDS", "0")),
        )

    def wait_until_ready(self) -> None:
        started = time.monotonic()
        while True:
            try:
                version = self.client.get("/version", timeout=5).raise_for_status().text
                print(f"[tts] VOICEVOX {version} ready ({time.monotonic() - started:.0f}s)", flush=True)
                return
            except httpx.HTTPError as e:
                if time.monotonic() - started > self.wait_seconds:
                    raise TimeoutError(f"VOICEVOX が {self.wait_seconds} 秒たっても応答しない: {e}") from e
                time.sleep(3)

    def synthesize(self, text: str, speaker: int) -> bytes:
        query = self.client.post("/audio_query", params={"text": text, "speaker": speaker}).raise_for_status().json()
        query["speedScale"] = SPEED_SCALE
        query["prePhonemeLength"] = 0.05
        query["postPhonemeLength"] = 0.05
        return self.client.post("/synthesis", params={"speaker": speaker}, json=query).raise_for_status().content


def build_audio(episode: dict, synthesize) -> tuple[bytes, list[dict], float]:
    """台本のセリフを読み上げてつなぎ、(WAV, セリフごとの秒数, 全体の秒数) を返す。

    timeline はエピソードのセリフの並び順で、{"scene", "line", "start", "end"}。
    """
    frames = bytearray()
    timeline: list[dict] = []
    params = None

    def silence(seconds: float) -> None:
        frames.extend(b"\0" * (round(seconds * params.framerate) * params.sampwidth * params.nchannels))

    for s, scene in enumerate(episode["scenes"]):
        for i, line in enumerate(scene["lines"]):
            with wave.open(io.BytesIO(synthesize(line["text"], SPEAKERS[line["speaker"]]))) as w:
                if params is None:
                    params = w.getparams()
                    silence(LEAD_IN)
                elif w.getparams()[:3] != params[:3]:
                    raise ValueError("VOICEVOX の出力の形式がセリフによって違う")
                else:
                    silence(SCENE_GAP if i == 0 else LINE_GAP)
                start = len(frames) / (params.framerate * params.sampwidth * params.nchannels)
                frames.extend(w.readframes(w.getnframes()))
                end = len(frames) / (params.framerate * params.sampwidth * params.nchannels)
                timeline.append({"scene": s, "line": i, "start": round(start, 3), "end": round(end, 3)})
    silence(TAIL)

    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams(params)
        w.writeframes(bytes(frames))
    duration = len(frames) / (params.framerate * params.sampwidth * params.nchannels)
    return out.getvalue(), timeline, round(duration, 3)


def run_tts(api: DataApi, storage: Storage, material_id: str, voicevox: Voicevox) -> None:
    material = load_material(api, material_id)
    generation_id = material.get("current_generation_id")
    if not generation_id:
        raise LookupError("表示中の世代がない。先に dopa generate を最後まで流す")

    # 資料を「完了」にするのは、音声までできてから。投稿はもう表示されているので、音声で失敗しても「完了」にする
    with run_job(api, material, "tts", status_on_failure="ready") as job:
        shorts: list[Row] = api.select(
            "shorts",
            {"material_id": f"eq.{material_id}", "generation_id": f"eq.{generation_id}", "audio_s3_key": "is.null"},
        )
        job.progress(0, len(shorts), phase="waiting_voicevox")
        voicevox.wait_until_ready()
        job.progress(0, phase="synthesizing")
        for n, short in enumerate(shorts, 1):
            started = time.monotonic()
            audio, timeline, duration = build_audio(short["episode"], voicevox.synthesize)
            key = material_key(material_id, f"shorts/{short['id']}/audio.wav")
            storage.put(key, audio, "audio/wav")
            api.update(
                "shorts",
                {"id": f"eq.{short['id']}"},
                {"audio_s3_key": key, "timeline": timeline, "duration_seconds": duration},
            )
            job.progress(n)
            print(f"[tts] {n}/{len(shorts)} {duration:.1f}s of audio in {time.monotonic() - started:.1f}s", flush=True)
        job.progress(len(shorts), phase="done")
        api.update("materials", {"id": f"eq.{material_id}"}, {"status": "ready", "updated_at": now()})
