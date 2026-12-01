
import ast
import io
import re
import tokenize


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

SFX_PATTERN = re.compile(
    r"^SFX:\s*([a-z][a-z0-9_]*)\s*@\s*(\d+(?:\.\d+)?)\s*$",
    re.IGNORECASE
)


# --------------------------------------------------
# FIND ANIMATION OPERATIONS
# --------------------------------------------------

def find_animation_operations(source_code):
    """
    Find self.P(), self.Wt(), self.play(), and self.wait()
    calls using AST.
    """

    tree = ast.parse(source_code)
    operations = []

    supported_operations = {"P", "Wt", "play", "wait"}

    for node in ast.walk(tree):

        if not isinstance(node, ast.Call):
            continue

        func = node.func

        if not isinstance(func, ast.Attribute):
            continue

        if not isinstance(func.value, ast.Name):
            continue

        if func.value.id != "self":
            continue

        if func.attr not in supported_operations:
            continue

        operations.append({
            "type": func.attr,
            "line": node.lineno,
            "column": node.col_offset,
            "end_line": node.end_lineno,
            "end_column": node.end_col_offset,
        })

    return sorted(
        operations,
        key=lambda item: (item["line"], item["column"])
    )


# --------------------------------------------------
# EXTRACT SFX COMMENTS
# --------------------------------------------------

def extract_sfx_comments(source_code):
    """
    Extract annotations such as:

    # SFX: ocean @0.0
    # SFX: rumble @0.5
    """

    comments = []

    tokens = tokenize.generate_tokens(
        io.StringIO(source_code).readline
    )

    for token in tokens:

        if token.type != tokenize.COMMENT:
            continue

        comment_text = token.string.lstrip("#").strip()

        match = SFX_PATTERN.match(comment_text)

        if not match:

            if comment_text.upper().startswith("SFX:"):
                comments.append({
                    "line": token.start[0],
                    "error": (
                        f"Invalid SFX annotation: {token.string}"
                    )
                })

            continue

        sound_name = match.group(1).lower()
        offset = float(match.group(2))

        comments.append({
            "line": token.start[0],
            "sound": sound_name,
            "offset": offset,
        })

    return comments


# --------------------------------------------------
# ASSOCIATE COMMENTS WITH OPERATIONS
# --------------------------------------------------

def associate_sfx_with_operations(
    source_code,
    comments,
    operations
):
    """
    Associate each SFX comment with the next animation operation.

    Structural code such as loops and conditionals is allowed
    between the comment and the operation. The next operation
    in source order receives the annotation.
    """

    results = []
    errors = []

    valid_comments = [
        comment for comment in comments
        if "error" not in comment
    ]

    for comment in valid_comments:

        comment_line = comment["line"]

        next_operation = next(
            (
                operation
                for operation in operations
                if operation["line"] > comment_line
            ),
            None
        )

        if next_operation is None:
            errors.append(
                f"Line {comment_line}: No following animation "
                "operation found."
            )
            continue

        results.append({
            "sound": comment["sound"],
            "offset": comment["offset"],
            "operation": next_operation["type"],
            "operation_line": next_operation["line"],
        })

    return results, errors


# --------------------------------------------------
# MAIN PARSER
# --------------------------------------------------

def parse_sfx_annotations(source_code):

    try:

        operations = find_animation_operations(source_code)
        comments = extract_sfx_comments(source_code)

        errors = [
            comment["error"]
            for comment in comments
            if "error" in comment
        ]

        annotations, association_errors = (
            associate_sfx_with_operations(
                source_code,
                comments,
                operations
            )
        )

        errors.extend(association_errors)

        return {
            "success": len(errors) == 0,
            "annotations": annotations,
            "errors": errors,
        }

    except SyntaxError as e:

        return {
            "success": False,
            "annotations": [],
            "errors": [
                f"Python syntax error on line {e.lineno}: {e.msg}"
            ],
        }

    except Exception as e:

        return {
            "success": False,
            "annotations": [],
            "errors": [str(e)],
        }
