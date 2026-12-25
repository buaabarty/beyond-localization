"""Patch extraction of Agentless (https://github.com/OpenAutoCoder/Agentless, MIT License, Copyright (c) 2024 OpenAutoCoder).

The functions below are copied from agentless/util/postprocess_data.py and agentless/repair/repair.py. Only patch(),
shown_intervals(), diff_files(), and the whole-file edit intervals are added here.
"""
import argparse
import ast
import contextlib
import io
import json
import logging
import re
import subprocess
import tempfile
from collections import OrderedDict
from difflib import unified_diff
from pathlib import Path
from typing import Any


def check_syntax(code):
    if not isinstance(code, list):
        code = [code]

    for c in code:
        if (
            not c.strip()
        ):  # Check for cases where the model didn't return a python block
            return False
        try:
            ast.parse(c)
        except SyntaxError as e:
            return False
    return True


def remove_empty_lines(code: str) -> str:
    # Split the code into lines
    lines = code.splitlines()
    # Remove empty lines
    filtered_lines = [line for line in lines if line.strip() != ""]
    return "\n".join(filtered_lines)


def check_code_differ_by_just_empty_lines(codes, prev_codes) -> bool:

    if not isinstance(codes, list):
        codes = [codes]
        prev_codes = [prev_codes]

    normalized_code1 = ""
    normalized_code2 = ""

    for code, prev_code in zip(codes, prev_codes):
        # Normalize both code snippets
        normalized_code1 += remove_empty_lines(code)
        normalized_code2 += remove_empty_lines(prev_code)

    return normalized_code1 == normalized_code2


def extract_python_blocks(text):
    # Regular expression pattern to match ```python\n{text}\n```
    pattern = r"```python\n(.*?)\n```"

    # Use re.findall to find all matches
    matches = re.findall(pattern, text, re.DOTALL)

    return matches


def split_edit_multifile_commands(
    commands, diff_format=False, str_replace_format=False
) -> dict[str, str]:
    """Split commands based on edited files."""
    file_to_commands = OrderedDict()
    if str_replace_format:
        for command in commands:
            file_name = None
            for json_message in command:
                if json_message["type"] == "tool_use":
                    str_replace_command = json_message["input"]

                    if "command" not in str_replace_command:
                        str_replace_command["command"] = "str_replace"

                    if "path" not in str_replace_command:
                        continue

                    if "command" not in str_replace_command:
                        continue

                    if str_replace_command["command"] == "str_replace":
                        if "old_str" not in str_replace_command:
                            continue

                        if "new_str" not in str_replace_command:
                            # add empty string
                            str_replace_command["new_str"] = ""

                    if str_replace_command["command"] == "insert":
                        if (
                            "insert_line" not in str_replace_command
                            or "new_str" not in str_replace_command
                        ):
                            continue

                    file_name = "'" + str_replace_command["path"] + "'"
                    # deduplicate
                    if (
                        file_name not in file_to_commands
                        or str_replace_command not in file_to_commands[file_name]
                    ):
                        file_to_commands.setdefault(file_name, []).append(
                            str_replace_command
                        )

    elif diff_format:
        for command in commands:
            file_name = None
            for subcommand in command.split(">>>>>>> REPLACE")[:-1]:
                subcommand = subcommand.strip()
                if "<<<<<<< SEARCH" in subcommand:
                    fn = subcommand.split("<<<<<<< SEARCH")[0].lstrip("#").strip()
                    if fn:
                        file_name = "'" + fn + "'"

                if len(subcommand.split("<<<<<<< SEARCH")) != 2:
                    continue
                converted_command = (
                    "<<<<<<< SEARCH"
                    + subcommand.split("<<<<<<< SEARCH")[1]
                    + "\n"
                    + ">>>>>>> REPLACE"
                )
                # deduplicate
                if (
                    file_name not in file_to_commands
                    or converted_command not in file_to_commands[file_name]
                ):
                    file_to_commands.setdefault(file_name, []).append(converted_command)

    else:
        for command in commands:
            for subcommand in command.split("edit_file(")[1:]:
                file_name, start, end, content = subcommand.split(",", 3)
                converted_command = "edit_file(" + ",".join([start, end, content])
                # deduplicate
                if (
                    file_name not in file_to_commands
                    or converted_command not in file_to_commands[file_name]
                ):
                    file_to_commands.setdefault(file_name, []).append(converted_command)

    return file_to_commands


def parse_diff_edit_commands(
    commands, content, file_loc_intervals: list[tuple[int, int]]
):
    def parse_for_threedots(original, replace, file_loc_intervals, content):
        # if dot dot dot in replace, its always safe to remove it
        if replace.startswith("...\n") and len(replace) > 4:
            # im parsing this first because its used later on
            replace = replace[4:]

        # just dot dot dot, then need to do something special
        if original == "...":
            if not replace[0].isspace():
                # this is okay
                # find a suitable original string to replace
                for interval in file_loc_intervals:
                    start, end = interval
                    start = max(start - 1, 0)
                    context_segment = "\n".join(content.splitlines()[start:end])

                    for line in context_segment.splitlines():
                        if len(line) > 0 and not line[0].isspace():
                            if content.count(line) == 1:
                                original = line
                                # keep the line
                                replace = replace + "\n\n" + line
                                break

                    if original != "...":
                        break

                if original == "...":
                    print("cannot find suitable location")

        # dot dot dot with something else in original, then its safe to replace
        if original.startswith("...\n") and len(original) > 4:
            # remove dot dot dot from original
            original = original[4:]

        return original, replace

    if len(file_loc_intervals) == 0:
        if original in content:
            content = content.replace(original, replace)
            replaced = True
        else:
            print("not replaced")
        return content
    # let's first make sure the intervals are sorted
    file_loc_intervals.sort()
    replaced = False
    # apply the edits from the end of file to the beginning of file
    # this is to make sure context is correct
    for interval in file_loc_intervals[::-1]:
        start, end = interval
        start = max(start - 1, 0)
        context_segment = "\n".join(content.splitlines()[start:end])
        context_segment = "\n" + context_segment + "\n"

        # since we want to replace the original context, let's first check for all edits.
        can_apply = []
        for subcommand in commands:
            if not subcommand.startswith("<<<<<<< SEARCH") and subcommand.endswith(
                ">>>>>>> REPLACE"
            ):
                continue

            subcommand = "\n".join(subcommand.splitlines()[1:-1])
            if len(subcommand.split("\n=======\n")) != 2:
                continue

            original, replace = subcommand.split("\n=======\n")

            original, replace = parse_for_threedots(
                original, replace, file_loc_intervals, content
            )

            original = "\n" + original + "\n"
            replace = "\n" + replace + "\n"

            if original in context_segment:
                can_apply.append(subcommand)

        # apply edits backwards
        for subcommand in can_apply[::-1]:
            original, replace = subcommand.split("\n=======\n")

            original, replace = parse_for_threedots(
                original, replace, file_loc_intervals, content
            )

            original = "\n" + original + "\n"
            replace = "\n" + replace + "\n"
            if (
                original in context_segment
            ):  # This may not be true after some previously applied edits
                context_segment = context_segment.replace(original, replace)
                replaced = True
        # reassembly
        content = (
            "\n".join(content.splitlines()[:start])
            + context_segment
            + "\n".join(content.splitlines()[end:])
        )

    if not replaced:
        print("not replaced")

    return content


def _post_process_multifile_repair(
    raw_output: str,
    file_contents: dict[str, str],
    logger,
    file_loc_intervals: dict[str, list],
    diff_format: bool = False,
    str_replace_format: bool = False,
) -> tuple[list[str], list[str]]:
    if not str_replace_format:
        edit_multifile_commands = extract_python_blocks(raw_output)
    else:
        edit_multifile_commands = raw_output
    edited_files: list[str] = []
    new_contents: list[str] = []
    try:
        file_to_commands = split_edit_multifile_commands(
            edit_multifile_commands,
            diff_format=diff_format,
            str_replace_format=str_replace_format,
        )
    except Exception as exc:
        logger.error(exc)
        return edited_files, new_contents

    logger.info("=== file_to_commands: ===")
    logger.info(json.dumps(file_to_commands, indent=2))

    for edited_file_key, edit_commands in file_to_commands.items():
        edited_file = ""
        new_content = ""
        try:
            logger.info(f"=== edited_file: {edited_file_key} ===")
            logger.info("=== edit_commands: ===")
            for command in edit_commands:
                logger.info(command)
                logger.info("\n" + "-" * 40)
            edited_file = ast.literal_eval(edited_file_key)
            content = file_contents[edited_file]
            if diff_format:
                new_content = parse_diff_edit_commands(
                    edit_commands, content, file_loc_intervals[edited_file]
                )
            elif str_replace_format:
                new_content = parse_str_replace_edit_commands(
                    edit_commands, content, file_loc_intervals[edited_file]
                )
            else:
                new_content = parse_edit_commands(edit_commands, content)
        except Exception as exc:
            logger.error(exc)
            edited_file = ""
            new_content = ""

        if not edited_file or not new_content:
            continue
        edited_files.append(edited_file)
        new_contents.append(new_content)
        diff = list(
            unified_diff(
                content.split("\n"),
                new_content.split("\n"),
                fromfile=edited_file,
                tofile=edited_file,
                lineterm="",
            )
        )
        logger.info("extracted patch:")
        logger.info("\n".join(diff))
        print("\n".join(diff))

    return edited_files, new_contents


def post_process_raw_output(
    raw_output_text: str,
    file_contents: dict[str, str],
    logger,
    file_loc_intervals: dict[str, list],
    args: argparse.Namespace,
) -> tuple[str, str, list[str], list[str], list[str]]:
    git_diffs = ""
    raw_git_diffs = ""
    edited_files: list[str] = []
    new_contents: list[str] = []
    contents: list[str] = []
    try:
        edited_files, new_contents = _post_process_multifile_repair(
            raw_output_text,
            file_contents,
            logger,
            file_loc_intervals,
            diff_format=args.diff_format,
            str_replace_format=args.str_replace_format,
        )
        contents = [file_contents[edited_file] for edited_file in edited_files]
        git_diff = diff_files(edited_files, contents, new_contents)
        raw_git_diffs += "\n" + git_diff.replace("\\ No newline at end of file\n", "")
        syntax_success = check_syntax(new_contents)
        differ_by_empty_lines = check_code_differ_by_just_empty_lines(
            new_contents, contents
        )
        logger.info(f"{differ_by_empty_lines = }")
        if syntax_success and not differ_by_empty_lines:
            git_diffs = raw_git_diffs
        else:
            git_diffs = ""
    except Exception as exc:
        print(raw_output_text)
        print(exc)

    return git_diffs, raw_git_diffs, contents, edited_files, new_contents


def _build_file_loc_intervals(
    loc: dict[str, Any], file_contents: dict[str, str], args: argparse.Namespace
) -> dict[str, list]:
    file_loc_intervals: dict[str, list] = {}
    for pred_file, content in file_contents.items():
        line_count = len(content.splitlines())
        file_loc_intervals[pred_file] = [(1, line_count)] if line_count else []
    return file_loc_intervals


def diff_files(paths, old, new):
    """git diff between the old and the new content of the files."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        for side, contents in (('a', old), ('b', new)):
            for path, content in zip(paths, contents):
                target = Path(folder) / side / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content.encode('utf-8'))
        result = subprocess.run(['git', '-c', 'core.autocrlf=false', 'diff', '--no-index', '--no-prefix', 'a', 'b'], cwd=folder, capture_output=True)
        if result.returncode not in (0, 1):
            raise RuntimeError(result.stderr.decode('utf-8', 'replace'))
        return result.stdout.decode('utf-8')


def shown_intervals(prompt, sources):
    """File -> first and last line of each code segment that the prompt shows. A line with three dots separates the segments."""
    code = prompt.split('--- BEGIN FILE ---\n```\n', 1)[1].split('\n```\n--- END FILE ---', 1)[0]
    headers = [m for m in re.finditer(r'^### (\S+)\n', code, re.M) if m[1] in sources]
    intervals = {}
    for header, following in zip(headers, headers[1:] + [None]):
        section = code[header.end():following.start() if following else len(code)]
        lines, segments, position = sources[header[1]].split('\n'), [[]], 0
        for line in section.rstrip('\n').split('\n'):
            if line == '...':
                segments.append([])
            else:
                segments[-1].append(line)
        found = intervals.setdefault(header[1], [])
        for segment in filter(None, segments):
            start = next((i for i in range(position, len(lines) - len(segment) + 1) if lines[i:i + len(segment)] == segment), None)
            if start is None:
                raise ValueError(f'the prompt shows other code than {header[1]}')
            position = start + len(segment)
            if found and start == found[-1][1] + 1 and lines[start - 1] == '...':  # three dots in the source itself
                found[-1] = (found[-1][0], position)
            else:
                found.append((start + 1, position))
    return intervals


def patch(text, sources, intervals=None):
    """The patch of a response, and the patch before Agentless rejects invalid syntax and edits of blank lines only.

    The edits apply to the given line intervals of each file, or to whole files."""
    args = argparse.Namespace(diff_format=True, str_replace_format=False)
    logger = logging.Logger('quiet')
    logger.addHandler(logging.NullHandler())
    if intervals is None:
        intervals = _build_file_loc_intervals({}, sources, args)
    with contextlib.redirect_stdout(io.StringIO()):
        files, _ = _post_process_multifile_repair(text, sources, logger, intervals, diff_format=True)
        saved = {f: sources[f] for f in files}
        final, raw, *_ = post_process_raw_output(text, saved, logger, intervals, args)
    return final.lstrip(), raw.lstrip()
