"""Repair prompt and patch extraction of KGCompass (https://github.com/GLEAM-Lab/KGCompass, MIT License, Copyright (c) 2025 GLEAM Lab).

The template and the functions below are copied from kgcompass/repair.py, kgcompass/utils.py, and
collect_submission_by_sample.py. Only prompt() and patch() are rearranged to work without a repository checkout.
"""
import ast
import contextlib
import difflib
import io
import re
from collections import OrderedDict

MAX_SIZE = 200_000_000  # characters

BASE_PROMPT_TEMPLATE = """
We are currently solving the following issue within our repository. Here is the issue text:
--- BEGIN ISSUE ---
{problem_statement}
--- END ISSUE ---

Below are some code segments, each from a relevant file. One or more of these files may contain bugs.
--- BEGIN FILE ---
```
{content}
```
--- END FILE ---

Please first localize the bug based on the issue statement, and then generate *SEARCH/REPLACE* edits to fix the issue.

Every *SEARCH/REPLACE* edit must use this format:
1. The file path
2. The start of search block: <<<<<<< SEARCH
3. A contiguous chunk of lines to search for in the existing source code
4. The dividing line: =======
5. The lines to replace into the source code
6. The end of the replace block: >>>>>>> REPLACE

Here is an example for python:

```python
### django/core/management/commands/migrate.py
- start_line : 15
- end_line : 17
<<<<<<< SEARCH
    def my_method(self):
        result = 1 + 1
        return result
=======
    def my_method(self):
        result = 1 + 2  # Fixed the calculation
        return result
>>>>>>> REPLACE
```

IMPORTANT NOTES:
1. Line numbers start from 1 (not 0)
2. The SEARCH block must match the exact content and indentation from the original file
3. The REPLACE block must maintain proper indentation relative to the surrounding code
4. Only include the specific lines that need to be changed
5. If modifying a method, include its entire definition in both blocks if it helps clarity
6. Only generate edits when actual changes are needed
7. Verify that the replacement code is actually different from the original

Please note that the *SEARCH/REPLACE* edit REQUIRES PROPER INDENTATION. If you would like to add a line like '        print(x)', you must fully write that out, with all those spaces before the code!
Wrap the *SEARCH/REPLACE* edit in blocks ```python...```.
"""


def check_syntax(code):
    if not code.strip():
        return False
    try:
        ast.parse(code)
    except SyntaxError as e:
        print(f"SyntaxError: {e}")
        return False
    return True


def extract_python_blocks(text):
    # Regular expression pattern to match ```python\n{text}\n```
    pattern = r"```python\n(.*?)\n```"

    # Use re.findall to find all matches
    matches = re.findall(pattern, text, re.DOTALL)

    if len(matches) == 0:
        return [text]

    return matches


def split_edit_multifile_commands(commands) -> dict[str, str]:
    """Split commands based on edited files."""
    file_to_commands = OrderedDict()
    for command in commands:
        file_name = None
        start_line = None
        end_line = None

        for subcommand in command.split(">>>>>>> REPLACE")[:-1]:
            subcommand = subcommand.strip()
            if "### " in subcommand:
                lines = subcommand.split('\n')
                for line in lines:
                    if line.startswith('### '):
                        file_name = "'" + line.replace('### ', '').strip() + "'"
                    elif line.startswith('- start_line'):
                        try:
                            start_line = int(line.split(':', 1)[1].strip())
                        except (IndexError, ValueError):
                            start_line = None
                    elif line.startswith('- end_line'):
                        try:
                            end_line = int(line.split(':', 1)[1].strip())
                        except (IndexError, ValueError):
                            end_line = None

            if len(subcommand.split("<<<<<<< SEARCH")) != 2:
                continue

            converted_command = {
                'command': (
                    "<<<<<<< SEARCH"
                    + subcommand.split("<<<<<<< SEARCH")[1]
                    + "\n"
                    + ">>>>>>> REPLACE"
                ),
                'start_line': start_line,
                'end_line': end_line
            }

            if file_name not in file_to_commands:
                file_to_commands[file_name] = []

            if not any(cmd['command'] == converted_command['command']
                      for cmd in file_to_commands[file_name]):
                file_to_commands[file_name].append(converted_command)

    return file_to_commands


def parse_diff_edit_commands_strict(commands, content, only_one_replace=False):
    def parse_for_threedots(original, replace, content):
        if replace.startswith("...\n") and len(replace) > 4:
            replace = replace[4:]

        if original == "...":
            if not replace[0].isspace():
                for line in content.splitlines():
                    if len(line) > 0 and not line[0].isspace():
                        if content.count(line) == 1:
                            original = line
                            replace = replace + "\n\n" + line
                            break

                if original == "...":
                    print("Can't find a suitable replacement position")

        if original.startswith("...\n") and len(original) > 4:
            original = original[4:]

        return original, replace

    replaced = False

    for command in reversed(commands):
        search_replace = command['command'].split('<<<<<<< SEARCH')[1]
        search_replace_parts = search_replace.split('\n=======\n')
        if len(search_replace_parts) != 2:
            continue

        original = search_replace_parts[0].strip()
        replace = search_replace_parts[1].split('>>>>>>> REPLACE')[0].strip()

        original, replace = parse_for_threedots(original, replace, content)

        if original in content:
            if only_one_replace:
                content = content.replace(original, replace, 1)
            else:
                content = content.replace(original, replace)
            replaced = True
            print("Successfully applied changes")
        else:
            print("Content doesn't match")
            print("Expected content:", original)

    if not replaced:
        print("No changes were made")

    return content


def adjust_command_indentation(command: dict, indent_change: int) -> dict:
    """
    Copied from kgcompass/repair.py: adjust indentation inside SEARCH/REPLACE blocks.
    """
    search_replace = command["command"].split("\n=======\n")
    search_part = search_replace[0].split("<<<<<<< SEARCH")[1].strip("\n")
    replace_part = search_replace[1].split(">>>>>>> REPLACE")[0].strip("\n")

    def adjust_lines(text: str) -> str:
        lines = text.splitlines()
        if indent_change < 0:
            n = abs(indent_change)
            return "\n".join(line[n:] if line.startswith(" " * n) else line for line in lines)
        return "\n".join(" " * indent_change + line for line in lines)

    adjusted_search = adjust_lines(search_part)
    adjusted_replace = adjust_lines(replace_part)

    return {
        "command": f"<<<<<<< SEARCH\n{adjusted_search}\n=======\n{adjusted_replace}\n>>>>>>> REPLACE",
        "start_line": command.get("start_line"),
        "end_line": command.get("end_line"),
    }


def format_entity_content(item):
    return (f"### {item['file_path']}\n"
            f"- signature : {item['signature']}\n"
            f"- start_line : {item['start_line']}\n"
            f"- end_line : {item['end_line']}\n"
            f"...\n{item['source_code']}\n...\n\n")


def prompt(locations):
    """The repair prompt for the locations of one task."""
    entities = locations['related_entities']
    issues = sorted(entities.get('issues') or [], key=lambda x: x.get('similarity', 0), reverse=True)
    statement = ''
    if issues:
        statement = f"### {issues[0]['title']}\n{issues[0]['content']}"
        if len(issues) > 1 and issues[1].get('similarity', 0) > 0.1:
            statement += f"\n\n### {issues[1]['title']}\n{issues[1]['content']}"
    statement = (statement or locations.get('issue', 'No issue description provided.')).replace('\r', '')
    methods = sorted(entities.get('methods') or [], key=lambda x: x.get('similarity', 0), reverse=True)
    content = '## Relevant Methods\n' + ''.join(map(format_entity_content, methods)) if methods else ''
    return BASE_PROMPT_TEMPLATE.format(problem_statement=statement, content=content or 'No related code snippets found.')


def new_content(commands, old):
    """The file after the edits. The fallbacks shift the indentation and then replace only the first match."""
    for once in (False, True):
        for shift in (0, -4, 4, -8, 8):
            shifted = [adjust_command_indentation(c, shift) for c in commands] if shift else commands
            new = parse_diff_edit_commands_strict(shifted, old, only_one_replace=once)
            if new != old and check_syntax(new):
                return new
    return old


def expanded_size(commands, old):
    """Length of the file after the edits. An empty search block matches between all characters."""
    size = len(old)
    for command in commands:
        parts = command['command'].split('<<<<<<< SEARCH')[1].split('\n=======\n')
        if len(parts) == 2 and not parts[0].strip():
            size *= 1 + len(parts[1].split('>>>>>>> REPLACE')[0].strip())
    return size


def patch(text, sources):
    """The patch of a response. A response whose edits exceed the memory gives no patch."""
    diffs = {}
    with contextlib.redirect_stdout(io.StringIO()):
        for name, commands in split_edit_multifile_commands(extract_python_blocks(text)).items():
            path = (name or '').strip("'")
            if path.startswith('..'):
                path = '/'.join(path.split('/')[2:])
            path = path.lstrip('/')
            if path not in sources:
                continue
            old = sources[path]
            if expanded_size(commands, old) > MAX_SIZE:
                return ''
            new = new_content(commands, old)
            diff = ''.join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), fromfile=f'a/{path}', tofile=f'b/{path}'))
            if diff:
                diffs[path] = f'diff --git a/{path} b/{path}\n' + diff + ('' if diff.endswith('\n') else '\n')
    return ''.join(diffs[p] for p in sorted(diffs))
