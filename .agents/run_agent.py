"""
run_agent.py  —  Symptom Intake Agent

Orchestrates skill discovery, intent routing, script execution, and
coherent output presentation. Run from the repo root:

    python .agents/run_agent.py

The agent reads from stdin interactively, or accepts --text / a file path
for single-shot use (same interface as the underlying skill script).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import anthropic

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

AGENTS_DIR = Path(__file__).parent
SKILLS_DIR = AGENTS_DIR / "skills"
AGENT_MD = AGENTS_DIR / "AGENT.md"

# ---------------------------------------------------------------------------
# Skill discovery
# ---------------------------------------------------------------------------

def _parse_frontmatter(text: str) -> dict[str, str]:
    """Return key/value pairs from the first YAML frontmatter block."""
    match = re.match(r"^---\s*\n(.*?)\n---", text, re.DOTALL)
    if not match:
        return {}
    result: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            result[key.strip()] = value.strip()
    return result


def discover_skills() -> list[dict]:
    """Scan SKILLS_DIR and return a list of skill metadata dicts."""
    skills = []
    for skill_dir in sorted(SKILLS_DIR.iterdir()):
        skill_md = skill_dir / "SKILL.md"
        if not skill_dir.is_dir() or not skill_md.exists():
            continue
        fm = _parse_frontmatter(skill_md.read_text(encoding="utf-8"))
        name = fm.get("name") or skill_dir.name
        description = fm.get("description", "No description provided.")
        skills.append(
            {
                "name": name,
                "description": description,
                "dir": skill_dir,
                "skill_md": skill_md,
            }
        )
    return skills


# ---------------------------------------------------------------------------
# Intent routing
# ---------------------------------------------------------------------------

ROUTING_SYSTEM = """\
You are a request router for a medical intake agent.
You will be given a list of available skills (name + description) and a user message.
Reply with ONLY the skill name that best matches the request, or the word NONE if no skill fits.
Do not explain your choice.
"""


def route_request(client: anthropic.Anthropic, user_text: str, skills: list[dict]) -> str | None:
    """Return the matching skill name, or None if no skill fits."""
    skill_list = "\n".join(
        f"- {s['name']}: {s['description']}" for s in skills
    )
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=64,
        system=ROUTING_SYSTEM,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Available skills:\n{skill_list}\n\n"
                    f"User message:\n{user_text}"
                ),
            }
        ],
    )
    answer = message.content[0].text.strip()
    return None if answer.upper() == "NONE" else answer


# ---------------------------------------------------------------------------
# Skill execution
# ---------------------------------------------------------------------------

def run_skill_script(skill: dict, user_text: str) -> Path:
    """Run the skill's extract script and return the path to symptoms.json."""
    scripts_dir = skill["dir"] / "scripts"
    script = scripts_dir / "extract_symptoms.py"
    if not script.exists():
        raise FileNotFoundError(f"Script not found: {script}")

    result = subprocess.run(
        [sys.executable, str(script), "--text", user_text],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Skill script failed (exit {result.returncode}):\n{result.stderr.strip()}"
        )

    output_path = Path("symptoms.json")
    if not output_path.exists():
        raise FileNotFoundError("symptoms.json was not produced by the skill script.")
    return output_path


# ---------------------------------------------------------------------------
# Output formatting
# ---------------------------------------------------------------------------

SUMMARY_SYSTEM = """\
You are a medical intake assistant writing a plain-language summary for a clinician.
You will receive a JSON object containing extracted symptoms.
Write one clear sentence per symptom describing what the client reported.
Do not diagnose or give medical advice. Do not add symptoms that are not in the JSON.
End with a single line: "Total symptoms recorded: <n>."
"""


def format_output(client: anthropic.Anthropic, symptoms_path: Path) -> str:
    """Use Claude to write a plain-language summary of the symptoms JSON."""
    data = json.loads(symptoms_path.read_text(encoding="utf-8"))

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        system=SUMMARY_SYSTEM,
        messages=[
            {
                "role": "user",
                "content": json.dumps(data, indent=2),
            }
        ],
    )
    summary = message.content[0].text.strip()

    json_block = json.dumps(data, indent=2, ensure_ascii=False)
    return (
        f"--- Plain-Language Summary ---\n"
        f"{summary}\n\n"
        f"--- Structured Output (symptoms.json) ---\n"
        f"{json_block}\n\n"
        f"Output written to: {symptoms_path.resolve()}"
    )


# ---------------------------------------------------------------------------
# Agent entry point
# ---------------------------------------------------------------------------

def load_agent_system_prompt() -> str:
    if AGENT_MD.exists():
        text = AGENT_MD.read_text(encoding="utf-8")
        # Strip frontmatter
        text = re.sub(r"^---\s*\n.*?\n---\s*\n", "", text, flags=re.DOTALL)
        return text.strip()
    return "You are a medical intake assistant."


def run(user_text: str) -> None:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("Error: ANTHROPIC_API_KEY environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    # 1. Discover skills
    skills = discover_skills()
    if not skills:
        print("No skills found in .agents/skills/. Exiting.")
        return
    print(f"[agent] Discovered {len(skills)} skill(s): {', '.join(s['name'] for s in skills)}")

    # 2. Route the request
    matched_name = route_request(client, user_text, skills)
    if matched_name is None:
        available = ", ".join(s["name"] for s in skills)
        print(
            f"\nThis request is outside my current scope.\n"
            f"I can help with: {available}.\n"
            f"Please describe your symptoms and I will capture them for you."
        )
        return

    skill = next((s for s in skills if s["name"] == matched_name), None)
    if skill is None:
        print(f"[agent] Router returned unknown skill '{matched_name}'. Aborting.")
        return
    print(f"[agent] Routing to skill: {skill['name']}")

    # 3. Execute the skill script
    try:
        output_path = run_skill_script(skill, user_text)
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"[agent] Skill execution failed: {exc}", file=sys.stderr)
        sys.exit(1)

    # 4. Format and present the output
    output = format_output(client, output_path)
    print()
    print(output)


def main() -> None:
    parser = argparse.ArgumentParser(description="Symptom Intake Agent")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("file", nargs="?", help="Path to a text file with client description")
    group.add_argument("--text", "-t", help="Client description as a string")
    args = parser.parse_args()

    if args.text:
        user_text = args.text
    elif args.file:
        user_text = Path(args.file).read_text(encoding="utf-8")
    else:
        print("Describe your symptoms (press Enter twice when done):")
        lines = []
        try:
            while True:
                line = input()
                lines.append(line)
                if len(lines) >= 2 and lines[-1] == "" and lines[-2] == "":
                    break
        except EOFError:
            pass
        user_text = "\n".join(lines).strip()

    if not user_text:
        print("No input provided. Exiting.")
        sys.exit(1)

    run(user_text)


if __name__ == "__main__":
    main()
