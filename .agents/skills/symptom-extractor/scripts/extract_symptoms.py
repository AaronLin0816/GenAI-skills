"""
extract_symptoms.py

Reads a client symptom description from stdin (or a file path argument),
calls the Claude API to extract structured symptoms, and writes symptoms.json
to the current working directory.

Usage:
    echo "I have a headache and sore throat" | python extract_symptoms.py
    python extract_symptoms.py input.txt
    python extract_symptoms.py --text "I have a headache and sore throat"
"""

import argparse
import json
import sys
from datetime import datetime, timezone

import anthropic

SYSTEM_PROMPT = """\
You are a medical intake assistant. Your job is to extract symptoms from a \
client's free-text description and return them as structured JSON.

Rules:
- Extract every distinct symptom mentioned.
- Do NOT add diagnoses or medical advice.
- Use the client's own words in the "description" field.
- Infer severity (mild/moderate/severe) from language cues if not stated explicitly.
- Omit optional fields rather than guessing when there is no evidence in the text.
- Return ONLY valid JSON — no prose, no markdown fences.

Output schema (return exactly this structure):
{
  "symptoms": [
    {
      "id": 1,
      "symptom": "<canonical short name>",
      "description": "<client's words>",
      "duration": "<duration string or omit>",
      "severity": "mild|moderate|severe or omit",
      "body_area": "<body region or omit>",
      "notes": "<extra context or omit>"
    }
  ]
}
"""


def extract_symptoms(text: str) -> dict:
    client = anthropic.Anthropic()

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2048,
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": f"Client description:\n\n{text}",
            }
        ],
    )

    raw = message.content[0].text.strip()
    parsed = json.loads(raw)

    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "symptoms": parsed.get("symptoms", []),
    }
    return result


def main():
    parser = argparse.ArgumentParser(description="Extract symptoms from client text")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("file", nargs="?", help="Path to a text file with client description")
    group.add_argument("--text", "-t", help="Client description as a string")
    args = parser.parse_args()

    if args.text:
        client_text = args.text
    elif args.file:
        with open(args.file, "r", encoding="utf-8") as f:
            client_text = f.read()
    else:
        client_text = sys.stdin.read()

    client_text = client_text.strip()
    if not client_text:
        print("Error: no input text provided.", file=sys.stderr)
        sys.exit(1)

    result = extract_symptoms(client_text)

    output_path = "symptoms.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    count = len(result["symptoms"])
    print(f"Extracted {count} symptom(s) → {output_path}")


if __name__ == "__main__":
    main()
