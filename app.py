
import streamlit as st
from pathlib import Path
from datetime import datetime
import uuid
import re
import subprocess

from src.animation.animation_runner import render_animation
from src.audio.voice_generator import generate_speech
from src.rendering.video_renderer import fuse_video
from src.subtitles.subtitle_generator import generate_subtitles


# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="2D Story Reel Generator",
    page_icon="🎬",
    layout="wide"
)

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
EXPORTS_DIR = DATA_DIR / "exports"

ASSET_DIR = BASE_DIR / "assets/music"
SFX_DIR = BASE_DIR / "assets/sfx"   

SUPPORTED_AUDIO = {
    ".mp3", ".wav", ".ogg", ".m4a", ".aac", ".flac"
}


# --------------------------------------------------
# MUSIC FUNCTIONS
# --------------------------------------------------

def get_music_categories():

    if not ASSET_DIR.exists():
        return {}

    categories = {}

    for folder in sorted(ASSET_DIR.iterdir()):

        if folder.is_dir():

            tracks = sorted(
                file for file in folder.iterdir()
                if file.is_file()
                and file.suffix.lower() in SUPPORTED_AUDIO
            )

            if tracks:
                categories[folder.name] = tracks

    return categories


# --------------------------------------------------
# CREATE DIRECTORIES
# --------------------------------------------------

for folder in [
    "scripts",
    "animation_code",
    "audio",
    "scenes",
    "subtitles",
    "exports"
]:
    (DATA_DIR / folder).mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# SESSION STATE
# --------------------------------------------------

def initialize_session():

    defaults = {
        "stage": 1,
        "script_input": "",
        "animation_input": "",
        "run_id": None,
        "run_dir": None,
        "audio_path": None,
        "audio_duration": None,
        "target_duration": None,
        "tts_provider": "Edge TTS"
    }

    for key, value in defaults.items():

        if key not in st.session_state:
            st.session_state[key] = value


def reset_inputs():

    st.session_state["stage"] = 1
    st.session_state["script_input"] = ""
    st.session_state["animation_input"] = ""

    st.session_state["run_id"] = None
    st.session_state["run_dir"] = None

    st.session_state["audio_path"] = None
    st.session_state["audio_duration"] = None
    st.session_state["target_duration"] = None


initialize_session()


# --------------------------------------------------
# AUDIO DURATION
# --------------------------------------------------

def get_audio_duration(audio_path):

    result = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path)
        ],
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        raise Exception(result.stderr)

    return float(result.stdout.strip())


# --------------------------------------------------
# DASHBOARD DATA
# --------------------------------------------------

def get_generated_videos():

    videos = list(EXPORTS_DIR.glob("*/final_video.mp4"))

    legacy_video = EXPORTS_DIR / "final_video.mp4"

    if legacy_video.exists():
        videos.append(legacy_video)

    return sorted(
        videos,
        key=lambda path: path.stat().st_mtime,
        reverse=True
    )


generated_videos = get_generated_videos()


# --------------------------------------------------
# DASHBOARD UI
# --------------------------------------------------

st.title("🎬 2D Story Reel Generator")

st.caption(
    "Create, manage, and export your animated stories."
)

st.divider()

st.subheader("📊 Dashboard")

col1, col2 = st.columns(2)

with col1:

    st.metric(
        "Total Videos Generated",
        len(generated_videos)
    )

with col2:

    st.metric(
        "Videos Generated Today",
        sum(
            datetime.fromtimestamp(video.stat().st_mtime).date()
            == datetime.now().date()
            for video in generated_videos
        )
    )


# --------------------------------------------------
# VIDEO HISTORY
# --------------------------------------------------

st.subheader("📁 Recent Videos")

if not generated_videos:

    st.info(
        "No videos generated yet. Create your first story below!"
    )

else:

    for video_path in generated_videos[:5]:

        video_name = (
            video_path.parent.name
            if video_path.parent != EXPORTS_DIR
            else "Previous Video"
        )

        with st.expander(f"🎥 {video_name}"):

            st.video(str(video_path))

            with open(video_path, "rb") as video_file:

                st.download_button(
                    label="Download Video",
                    data=video_file,
                    file_name=f"{video_name}.mp4",
                    mime="video/mp4",
                    key=f"download_{video_name}"
                )


st.divider()


# --------------------------------------------------
# CREATE NEW STORY
# --------------------------------------------------

st.subheader("✨ Create a New Story")


# ==================================================
# STEP 1: SCRIPT AND AUDIO GENERATION
# ==================================================

if st.session_state["stage"] == 1:

    st.markdown("### Step 1: Generate Narration")

    script = st.text_area(
        "Voice-over Narrative",
        height=250,
        placeholder="Paste your narration script here...",
        key="script_input"
    )


    # TTS PROVIDER
    provider = st.selectbox(
        "TTS Provider",
        ["Edge TTS", "Kokoro"],
        key="tts_provider"
    )

    # AVAILABLE VOICES
    voice_options = {

        "Edge TTS": [
            "en-US-AriaNeural",
            "en-US-GuyNeural"
        ],

        "Kokoro": [
            "af_heart",
            "af_bella",
            "af_nicole",
            "am_michael",
            "bf_emma"
        ]
    }

    voice = st.selectbox(
        "Narration Voice",
        voice_options[provider],
        key=f"voice_{provider.lower().replace(' ', '_')}"
    )


    if st.button(
        "🎙️ Generate Narration & Calculate Duration",
        type="primary"
    ):

        if not script.strip():

            st.error("Please enter a narration script.")

        else:

            run_id = (
                datetime.now().strftime("%Y%m%d_%H%M%S")
                + "_"
                + uuid.uuid4().hex[:6]
            )

            RUN_DIR = EXPORTS_DIR / run_id

            SCRIPT_DIR = RUN_DIR / "scripts"
            AUDIO_DIR = RUN_DIR / "audio"

            SCRIPT_DIR.mkdir(parents=True, exist_ok=True)
            AUDIO_DIR.mkdir(parents=True, exist_ok=True)

            # Save narration script
            (SCRIPT_DIR / "script.txt").write_text(
                script,
                encoding="utf-8"
            )

            audio_extension = ".wav" if provider == "Kokoro" else ".mp3"

            audio_path = AUDIO_DIR / f"narration{audio_extension}"

            # Generate narration
            with st.spinner(
                "Generating voice narration..."
            ):

                audio_success, audio_result = generate_speech(
                    script,
                    voice,
                    audio_path,
                    provider=provider
                )

            if not audio_success:

                st.error("Voice generation failed.")
                st.code(audio_result)

            else:

                try:

                    # Calculate actual duration
                    audio_duration = get_audio_duration(
                        audio_result
                    )

                    target_duration = audio_duration + 0.5

                    # Save everything in session state
                    st.session_state["run_id"] = run_id
                    st.session_state["run_dir"] = str(RUN_DIR)

                    st.session_state["audio_path"] = str(
                        audio_result
                    )

                    st.session_state["audio_duration"] = (
                        audio_duration
                    )

                    st.session_state["target_duration"] = (
                        target_duration
                    )

                    # Move to next stage
                    st.session_state["stage"] = 2

                    st.rerun()

                except Exception as e:

                    st.error(
                        f"Could not determine audio duration: {e}"
                    )


# ==================================================
# STEP 2: ANIMATION CODE AND VIDEO GENERATION
# ==================================================

elif st.session_state["stage"] == 2:

    st.markdown("### Step 2: Add Animation Code")

    audio_path = Path(
        st.session_state["audio_path"]
    )

    audio_duration = st.session_state["audio_duration"]
    target_duration = st.session_state["target_duration"]

    # Display generated audio
    st.success("Narration generated successfully!")

    st.audio(str(audio_path))

    st.info(
        f"Audio duration: {audio_duration:.2f}s | "
        f"Animation target: {target_duration:.2f}s"
    )

    st.caption(
        "Use the duration above when preparing your animation code. "
        "The application will automatically replace TOTAL_DURATION."
    )

    animation_code = st.text_area(
        "Animation Code",
        height=400,
        placeholder="Paste your Manim Python code here...",
        key="animation_input"
    )

    st.divider()

    # --------------------------------------------------
    # BACKGROUND MUSIC
    # --------------------------------------------------

    st.markdown("### 3. Background Music")

    music_categories = get_music_categories()

    if not music_categories:

        st.warning(
            "No background music found in the asset folder."
        )

        selected_music = None

    else:

        category = st.selectbox(
            "Select Music Category",
            list(music_categories.keys())
        )

        music_tracks = music_categories[category]

        track_options = ["No Background Music"] + [
            track.name for track in music_tracks
        ]

        selected_track = st.selectbox(
            "Choose Background Track",
            track_options
        )

        selected_music = None

        if selected_track != "No Background Music":

            selected_music = next(
                track for track in music_tracks
                if track.name == selected_track
            )

            st.audio(str(selected_music))

    st.divider()

    # --------------------------------------------------
    # SOUND EFFECTS
    # --------------------------------------------------

    if SFX_DIR.exists():

        sfx_files = list(SFX_DIR.glob("*.mp3"))

        st.success(
            f"Sound effects ready: {len(sfx_files)} MP3 files found."
        )

    else:

        st.warning(
            "SFX folder not found. Sound effects will be skipped."
        )

    # --------------------------------------------------
    # GENERATION PIPELINE
    # --------------------------------------------------

    col1, col2 = st.columns([1, 3])

    with col1:

        if st.button("⬅️ Back"):

            st.session_state["stage"] = 1
            st.rerun()

    with col2:

        generate_button = st.button(
            "🚀 Generate Story Reel",
            type="primary"
        )

    if generate_button:

        if not animation_code.strip():

            st.error("Please enter animation code.")

        else:

            RUN_DIR = Path(
                st.session_state["run_dir"]
            )

            CODE_DIR = RUN_DIR / "animation_code"
            SCENE_DIR = RUN_DIR / "scenes"
            SUBTITLE_DIR = RUN_DIR / "subtitles"

            CODE_DIR.mkdir(parents=True, exist_ok=True)
            SCENE_DIR.mkdir(parents=True, exist_ok=True)
            SUBTITLE_DIR.mkdir(parents=True, exist_ok=True)

            audio_result = Path(
                st.session_state["audio_path"]
            )

            # --------------------------------------------------
            # STEP 1: GENERATE SUBTITLES
            # --------------------------------------------------

            st.markdown("#### Generating Subtitles")

            subtitle_path = SUBTITLE_DIR / "subtitles.ass"

            try:

                with st.spinner(
                    "Generating word-synchronised subtitles..."
                ):

                    subtitle_info = generate_subtitles(
                        audio_path=audio_result,
                        output_path=subtitle_path,
                        max_words=2,
                        language="en"
                    )

                st.success("Subtitles generated successfully!")

                st.caption(
                    f"Detected {subtitle_info['word_count']} words "
                    f"and generated "
                    f"{subtitle_info['subtitle_count']} subtitle groups."
                )

            except Exception as e:

                st.error(
                    f"Subtitle generation failed: {e}"
                )

                st.stop()

            # --------------------------------------------------
            # STEP 2: UPDATE TOTAL_DURATION
            # --------------------------------------------------

            target_duration = st.session_state[
                "target_duration"
            ]

            updated_code, replacements = re.subn(
                r"(?m)^(\s*TOTAL_DURATION\s*=\s*)[0-9]+(?:\.[0-9]+)?",
                rf"\g<1>{target_duration:.2f}",
                animation_code,
                count=1
            )

            if replacements == 0:

                st.error(
                    "TOTAL_DURATION was not found in the animation code. "
                    "Please ensure the code contains "
                    "TOTAL_DURATION = 40.0."
                )

                st.stop()

            # Save updated animation code
            (CODE_DIR / "animation.py").write_text(
                updated_code,
                encoding="utf-8"
            )

            # --------------------------------------------------
            # STEP 3: RENDER ANIMATION
            # --------------------------------------------------

            with st.spinner(
                "Rendering animation..."
            ):

                animation_success, animation_result = render_animation(
                    updated_code,
                    SCENE_DIR
                )

            if not animation_success:

                st.error("Animation rendering failed.")
                st.code(animation_result)

                st.stop()

            st.success("Animation rendered successfully!")

            # --------------------------------------------------
            # CHECK GENERATED SFX EVENTS
            # --------------------------------------------------

            import json

            sfx_events_path = SCENE_DIR / "sfx_events.json"

            if sfx_events_path.exists():

                with sfx_events_path.open("r", encoding="utf-8") as file:
                    sfx_events = json.load(file)

                st.info(
                    f"Detected {len(sfx_events)} sound-effect events."
                )

            else:

                st.warning("No SFX event log was generated.")

            # --------------------------------------------------
            # STEP 4: FUSE VIDEO AND AUDIO
            # --------------------------------------------------

            final_video_path = RUN_DIR / "final_video.mp4"

            with st.spinner(
                "Combining animation, narration, music and subtitles..."
            ):

                fusion_success, fusion_result = fuse_video(
                    animation_result,
                    audio_result,
                    final_video_path,
                    background_music_path=selected_music,
                    subtitle_path=subtitle_path,
                    sfx_events_path=SCENE_DIR / "sfx_events.json",
                    sfx_dir=SFX_DIR,
                    sfx_volume=0.30
                )

            if not fusion_success:

                st.error("Video fusion failed.")
                st.code(fusion_result)

                st.stop()

            # --------------------------------------------------
            # SUCCESS
            # --------------------------------------------------

            st.balloons()

            st.success(
                "Your story reel has been generated successfully!"
            )

            st.subheader("🎬 Final Video")

            st.video(fusion_result)

            with open(fusion_result, "rb") as video_file:

                st.download_button(
                    label="⬇️ Download Final Video",
                    data=video_file,
                    file_name=(
                        f"story_reel_"
                        f"{st.session_state['run_id']}.mp4"
                    ),
                    mime="video/mp4"
                )

            st.caption(
                f"Saved permanently in: "
                f"data/exports/{st.session_state['run_id']}/"
            )

            st.divider()

            st.button(
                "➕ Start New Story",
                on_click=reset_inputs
            )
