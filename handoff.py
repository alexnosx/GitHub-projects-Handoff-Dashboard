from dataclasses import dataclass
from datetime import datetime
import re

import yaml


class InvalidHandoff(ValueError):
    """The repository returned a file that cannot be used as a handoff."""


@dataclass(frozen=True)
class Handoff:
    description: str
    state: str
    last_worked_on: datetime
    last_assistant: str
    status: str
    next_action: str


def handoff_prompt(repository_url: str) -> str:
    return f"""Create or update the root HANDOFF.md for {repository_url}.
Confirm you are in that repository. Check its default branch, recent commits,
existing handoff, project notes and local changes. Preserve detailed records.
Use verified facts. Distinguish local work from what is published or deployed.
If the status or next action is unclear, ask me. Leave out secrets and personal data.

In Next action, write one short sentence naming who acts next, what they should do
and where to continue, when known. Put the key reference early. Use a role or public
username when appropriate. Keep private names, paths, local messages and secrets out.
Do not invent missing details.

Change only HANDOFF.md. Use this format, replacing every placeholder.
Choose one state. Use your own name, for example Codex, Claude, Gemini, Grok,
GitHub Copilot, Cursor or ChatGPT. Other names are welcome. Use "AI assistant"
if you cannot identify yourself. Use the system clock with
a timezone offset for a new handoff or a meaningful update. If the existing
handoff is already current, leave it unchanged.

---
description: "<What this project does in one sentence>"
state: <active, waiting, paused or done>
last_worked_on: "<ISO 8601 date and time with offset>"
last_assistant: "<Your assistant name>"
---

## Status
<Current result, verification and any blocker in one or two sentences.>

## Next action
<Who acts next, what they should do and where to continue.>

Show me the result. Ask before committing or pushing HANDOFF.md to the default branch."""


def parse_handoff(text: str) -> Handoff:
    parts = re.split(r"^---[ \t]*\r?$", text, maxsplit=2, flags=re.MULTILINE)
    if len(parts) != 3 or parts[0]:
        raise InvalidHandoff("Expected a YAML header between --- lines.")

    try:
        header = yaml.safe_load(parts[1])
    except (yaml.YAMLError, ValueError) as error:
        raise InvalidHandoff("Invalid YAML header or last_worked_on timestamp.") from error
    if not isinstance(header, dict):
        raise InvalidHandoff("Expected fields in the YAML header.")

    timestamp = header.get("last_worked_on")
    if isinstance(timestamp, str):
        try:
            timestamp = datetime.fromisoformat(timestamp)
        except ValueError as error:
            raise InvalidHandoff("Invalid last_worked_on timestamp.") from error
    if not isinstance(timestamp, datetime) or timestamp.utcoffset() is None:
        raise InvalidHandoff("last_worked_on needs a date, time and timezone offset.")

    description = header.get("description")
    state = header.get("state")
    assistant = header.get("last_assistant")
    if not isinstance(description, str) or not description.strip():
        raise InvalidHandoff("Missing project description.")
    if state not in ("active", "waiting", "paused", "done"):
        raise InvalidHandoff("Expected state to be active, waiting, paused or done.")
    if assistant is not None and not isinstance(assistant, str):
        raise InvalidHandoff("Expected a single assistant name in last_assistant.")
    assistant = " ".join((assistant or "").split())
    if assistant.casefold() in ("", "unknown", "n/a", "other"):
        assistant = "AI assistant"

    sections = re.split(r"^##[ \t]+([^\n]+)$", parts[2].replace("\r\n", "\n"), flags=re.MULTILINE)
    headings = [heading.strip() for heading in sections[1::2]]
    if headings.count("Status") > 1 or headings.count("Next action") > 1:
        raise InvalidHandoff("Expected one Status and one Next action section.")
    body = {heading: content.strip() for heading, content in zip(headings, sections[2::2])}
    if not body.get("Status") or not body.get("Next action"):
        raise InvalidHandoff("Expected non-empty Status and Next action sections.")
    return Handoff(description.strip(), state, timestamp, assistant, body["Status"], body["Next action"])
