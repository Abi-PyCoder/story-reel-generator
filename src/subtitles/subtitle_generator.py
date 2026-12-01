
from pathlib import Path
from faster_whisper import WhisperModel
import re


BASE_DIR = Path(__file__).resolve().parents[2]

FONT_DIR = BASE_DIR / "asset" / "fonts"
FONT_NAME = "Poppins"

# Load the model once instead of loading it for every generation.
MODEL = WhisperModel(
    "base.en",
    device="cpu",
    compute_type="int8"
)


def format_timestamp(seconds):
    """
    Convert seconds into ASS timestamp format:
    H:MM:SS.cc
    """
    total_centiseconds = round(seconds * 100)

    hours = total_centiseconds // 360000
    minutes = (total_centiseconds % 360000) // 6000
    remaining = total_centiseconds % 6000

    secs = remaining // 100
    centiseconds = remaining % 100

    return f"{hours}:{minutes:02}:{secs:02}.{centiseconds:02}"


def clean_word(word):
    """Clean unnecessary whitespace while preserving punctuation."""
    return word.strip()


def group_words(words, max_words=2):
    """
    Group timestamped words into chunks of maximum max_words.

    Each word should contain:
    {
        "word": "...",
        "start": 0.0,
        "end": 0.5
    }
    """

    groups = []

    for i in range(0, len(words), max_words):
        chunk = words[i:i + max_words]

        if not chunk:
            continue

        text = " ".join(item["word"] for item in chunk)

        groups.append({
            "text": text,
            "start": chunk[0]["start"],
            "end": chunk[-1]["end"]
        })

    return groups


def generate_ass_file(subtitle_groups, output_path):
    """Generate a styled ASS subtitle file."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    ass_header = """[Script Info]
Title: Story Reel Subtitles
ScriptType: v4.00+
WrapStyle: 2
ScaledBorderAndShadow: yes
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Poppins,66,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,3,1,2,80,80,460,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    dialogue_lines = []

    for group in subtitle_groups:
        start = format_timestamp(group["start"])
        end = format_timestamp(group["end"])

        # Escape special ASS formatting characters.
        text = group["text"].replace("\\", r"\\")
        text = text.replace("{", r"\{").replace("}", r"\}")

        dialogue_lines.append(
            f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}"
        )

    with open(output_path, "w", encoding="utf-8-sig") as file:
        file.write(ass_header)
        file.write("\n".join(dialogue_lines))

    return output_path


def generate_subtitles(
    audio_path,
    output_path,
    max_words=2,
    language="en"
):
    """
    Transcribe audio, extract word timestamps,
    group words and generate an ASS subtitle file.
    """

    audio_path = Path(audio_path)
    output_path = Path(output_path)

    if not audio_path.exists():
        raise FileNotFoundError(
            f"Narration audio not found: {audio_path}"
        )

    segments, info = MODEL.transcribe(
        str(audio_path),
        language=language,
        word_timestamps=True,
        vad_filter=True,
        beam_size=5
    )

    words = []

    for segment in segments:
        if not segment.words:
            continue

        for word_info in segment.words:
            word = clean_word(word_info.word)

            if not word:
                continue

            words.append({
                "word": word,
                "start": word_info.start,
                "end": word_info.end
            })

    if not words:
        raise RuntimeError(
            "No words detected in the narration audio."
        )

    subtitle_groups = group_words(
        words,
        max_words=max_words
    )

    ass_path = generate_ass_file(
        subtitle_groups,
        output_path
    )

    return {
        "subtitle_path": str(ass_path),
        "word_count": len(words),
        "subtitle_count": len(subtitle_groups),
        "language": info.language
    }
