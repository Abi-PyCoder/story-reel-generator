
import numpy as np
import soundfile as sf
import torch
from kokoro import KPipeline

print("Initializing Kokoro...")

pipeline = KPipeline(lang_code="a")

text = """
Someone offers you your dream life.
Endless wealth, luxury, everything you've ever wanted.

There's just one catch.

Every night, when you fall asleep, your memory resets.

Would you take that deal?
"""

voices = [
    "af_heart",
    "af_bella",
    "af_nicole",
    "am_michael",
    "bf_emma",
]

for voice in voices:
    print(f"\nGenerating voice: {voice}")

    chunks = pipeline(
        text,
        voice=voice,
        speed=1.0,
        split_pattern=r"\n+"
    )

    audio_chunks = []

    for _, _, audio in chunks:
        audio_chunks.append(audio)

    if audio_chunks:
        final_audio = np.concatenate(audio_chunks)

        output_path = f"kokoro_{voice}.wav"

        sf.write(output_path, final_audio, 24000)

        print(f"Saved: {output_path}")

print("\nAll voice tests completed!")
