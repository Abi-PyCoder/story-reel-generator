
import asyncio
from pathlib import Path

import edge_tts
import numpy as np
import soundfile as sf

from kokoro import KPipeline


# --------------------------------------------------
# KOKORO PIPELINE CACHE
# --------------------------------------------------

_kokoro_pipeline = None


def get_kokoro_pipeline():

    global _kokoro_pipeline

    if _kokoro_pipeline is None:
        _kokoro_pipeline = KPipeline(lang_code="a")

    return _kokoro_pipeline


# --------------------------------------------------
# EDGE TTS
# --------------------------------------------------

async def generate_edge_speech_async(text, voice, output_path):

    communicate = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate="+10%"
    )

    await communicate.save(str(output_path))


def generate_edge_speech(text, voice, output_path):

    asyncio.run(
        generate_edge_speech_async(
            text,
            voice,
            output_path
        )
    )


# --------------------------------------------------
# KOKORO TTS
# --------------------------------------------------

def generate_kokoro_speech(text, voice, output_path):

    pipeline = get_kokoro_pipeline()

    chunks = pipeline(
        text,
        voice=voice,
        speed=1.1,
        split_pattern=r"\n+"
    )

    audio_chunks = []

    for _, _, audio in chunks:
        audio_chunks.append(np.asarray(audio))

    if not audio_chunks:
        raise Exception("Kokoro did not generate any audio.")

    final_audio = np.concatenate(audio_chunks)

    sf.write(
        str(output_path),
        final_audio,
        24000
    )


# --------------------------------------------------
# MAIN GENERATION FUNCTION
# --------------------------------------------------

def generate_speech(text, voice, output_path, provider="Edge TTS"):

    try:

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if provider == "Edge TTS":

            generate_edge_speech(
                text,
                voice,
                output_path
            )

        elif provider == "Kokoro":

            generate_kokoro_speech(
                text,
                voice,
                output_path
            )

        else:

            return False, f"Unsupported TTS provider: {provider}"

        if not output_path.exists() or output_path.stat().st_size == 0:
            return False, "Audio file was not generated."

        return True, str(output_path)

    except Exception as e:

        return False, str(e)
