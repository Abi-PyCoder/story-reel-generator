
import ast
import json
import subprocess
from pathlib import Path

from src.audio.sfx_parser import parse_sfx_annotations


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SFX_DIR = PROJECT_ROOT / "assets" / "sfx"


# --------------------------------------------------
# SFX CODE INSTRUMENTATION
# --------------------------------------------------

def instrument_sfx_code(
    animation_code,
    sfx_events_path,
    warnings_path=None
):
    """
    Parse SFX annotations, validate their files,
    and inject runtime timestamp recording calls.
    """

    parsed = parse_sfx_annotations(animation_code)

    if not parsed["success"]:
        return False, parsed["errors"]

    annotations = parsed["annotations"]

    warnings = []
    valid_annotations = []

    # --------------------------------------------------
    # VALIDATE SFX FILES
    # --------------------------------------------------

    for annotation in annotations:

        sound_name = annotation["sound"]
        sfx_file = SFX_DIR / f"{sound_name}.mp3"

        if not sfx_file.is_file():

            warnings.append(
                f"Missing SFX file: {sfx_file.name} "
                f"(annotation on line {annotation['operation_line']})"
            )

            continue

        valid_annotations.append(annotation)

    # Save warnings for inspection.
    if warnings_path:
        Path(warnings_path).write_text(
            "\n".join(warnings) if warnings else "No SFX warnings.",
            encoding="utf-8"
        )

    for warning in warnings:
        print(f"[SFX WARNING] {warning}")

    # No valid SFX annotations.
    if not valid_annotations:
        return True, animation_code

    # --------------------------------------------------
    # PARSE ANIMATION AST
    # --------------------------------------------------

    tree = ast.parse(animation_code)

    scene_class = next(
        (
            node for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
            and node.name == "StoryAnimation"
        ),
        None
    )

    if scene_class is None:
        return False, ["StoryAnimation class not found."]

    # --------------------------------------------------
    # BUILD RUNTIME SFX RECORDING METHOD
    # --------------------------------------------------

    output_path = str(sfx_events_path)

    helper_method = f'''
def _record_sfx(self, cues):
    if not hasattr(self, "_sfx_events"):
        self._sfx_events = []

    for cue in cues:
        event_time = float(
        getattr(self, "clock", getattr(self.renderer, "time", 0.0))
        ) + float(cue["offset"])

        self._sfx_events.append({{
            "sound": cue["sound"],
            "timestamp": round(event_time, 4),
            "offset": cue["offset"],
            "operation": cue["operation"]
        }})

    json_module = __import__("json")
    pathlib_module = __import__("pathlib")

    pathlib_module.Path({output_path!r}).write_text(
        json_module.dumps(self._sfx_events, indent=4),
        encoding="utf-8"
    )
'''

    # --------------------------------------------------
    # FIND INSERTION POINT FOR HELPER
    # --------------------------------------------------

    first_statement_index = 0

    # Preserve the class docstring if one exists.
    if scene_class.body:
        first_statement = scene_class.body[0]

        is_docstring = (
            isinstance(first_statement, ast.Expr)
            and isinstance(
                first_statement.value,
                (ast.Constant, ast.Str)
            )
        )

        if is_docstring and len(scene_class.body) > 1:
            first_statement_index = 1

    if not scene_class.body:
        return False, ["StoryAnimation class is empty."]

    first_statement = scene_class.body[first_statement_index]

    first_line = first_statement.lineno

    if (
        hasattr(first_statement, "decorator_list")
        and first_statement.decorator_list
    ):
        first_line = min(
            first_line,
            *(
                decorator.lineno
                for decorator in first_statement.decorator_list
            )
        )

    class_indent = scene_class.col_offset
    method_indent = " " * (class_indent + 4)

    helper_lines = [
        method_indent + line if line.strip() else line
        for line in helper_method.strip("\n").splitlines()
    ]

    # --------------------------------------------------
    # GROUP ANNOTATIONS BY OPERATION
    # --------------------------------------------------

    grouped_annotations = {}

    for annotation in valid_annotations:

        operation_line = annotation["operation_line"]

        grouped_annotations.setdefault(
            operation_line, []
        ).append({
            "sound": annotation["sound"],
            "offset": annotation["offset"],
            "operation": annotation["operation"]
        })

    # --------------------------------------------------
    # PREPARE SOURCE INSERTIONS
    # --------------------------------------------------

    insertions = {}

    insertions.setdefault(first_line, []).extend(
        [line + "\n" for line in helper_lines]
    )

    source_lines = animation_code.splitlines(keepends=True)

    for operation_line, cues in grouped_annotations.items():

        original_line = source_lines[operation_line - 1]

        indentation = original_line[
            :len(original_line) - len(original_line.lstrip())
        ]

        cue_code = (
            f"{indentation}self._record_sfx({cues!r})\n"
        )

        insertions.setdefault(operation_line, []).append(cue_code)

    # --------------------------------------------------
    # APPLY INSERTIONS
    # --------------------------------------------------

    instrumented_lines = []

    for line_number in range(1, len(source_lines) + 1):

        if line_number in insertions:
            instrumented_lines.extend(
                insertions[line_number]
            )

        instrumented_lines.append(
            source_lines[line_number - 1]
        )

    instrumented_code = "".join(instrumented_lines)

    # --------------------------------------------------
    # VALIDATE GENERATED PYTHON
    # --------------------------------------------------

    try:
        ast.parse(instrumented_code)

    except SyntaxError as e:
        return False, [
            f"Instrumentation syntax error on line {e.lineno}: {e.msg}"
        ]

    return True, instrumented_code


# --------------------------------------------------
# RENDER ANIMATION
# --------------------------------------------------

def render_animation(animation_code, output_dir):

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    animation_file = output_dir / "animation.py"
    sfx_events_path = output_dir / "sfx_events.json"
    sfx_warnings_path = output_dir / "sfx_warnings.txt"

    try:

        # --------------------------------------------------
        # INITIALIZE EVENT LOG
        # --------------------------------------------------

        sfx_events_path.write_text(
            "[]",
            encoding="utf-8"
        )

        # --------------------------------------------------
        # INSTRUMENT SFX ANNOTATIONS
        # --------------------------------------------------

        success, result = instrument_sfx_code(
            animation_code,
            sfx_events_path,
            sfx_warnings_path
        )

        if not success:
            return False, "\n".join(result)

        updated_animation_code = result

        # --------------------------------------------------
        # WRITE ANIMATION FILE
        # --------------------------------------------------

        animation_file.write_text(
            updated_animation_code,
            encoding="utf-8"
        )

        # --------------------------------------------------
        # MANIM COMMAND
        # --------------------------------------------------

        command = [
            "manim",
            "-ql",
            "--media_dir", str(output_dir / "media"),
            str(animation_file),
            "StoryAnimation"
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=1200
        )

        if result.returncode != 0:
            return False, result.stderr

        # --------------------------------------------------
        # FIND RENDERED VIDEO
        # --------------------------------------------------

        video_files = list(
            (output_dir / "media" / "videos").rglob(
                "StoryAnimation.mp4"
            )
        )

        if not video_files:
            return False, "Rendered video not found."

        return True, str(video_files[0])

    except subprocess.TimeoutExpired:
        return False, "Animation rendering timed out."

    except Exception as e:
        return False, str(e)
