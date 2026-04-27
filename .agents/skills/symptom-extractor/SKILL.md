---
name: symptom-extractor
description: Extracts structured symptoms from a client's free-text description and writes them to a JSON file. Use this skill when a client describes how they feel in natural language and the goal is to capture each distinct symptom as a structured record.
---

## When to Use

- A client or patient describes physical or mental health symptoms in natural language.
- The goal is to produce a machine-readable record of those symptoms for intake, triage, or further processing.
- Input may come from a typed description, a transcript, or a short written note.

## When Not to Use

- The input is already structured (e.g., a filled-out form or an existing symptom list).
- A medical diagnosis or treatment recommendation is needed — this skill only captures what the client reports, it does not interpret or diagnose.
- The text contains no symptom-related content (e.g., scheduling requests, billing questions).

## Expected Inputs

A single free-text string describing the client's symptoms. The text may be brief or detailed. Example:

> "I've had a headache for two days, my throat is sore, and I feel really tired. I also noticed some mild chest tightness this morning."

The input can be provided via:
- `stdin` — pipe text directly to the script
- A file path argument — `python scripts/extract_symptoms.py input.txt`
- The `--text` flag — `python scripts/extract_symptoms.py --text "I have a headache"`

## Step-by-Step Instructions

1. Receive the client's free-text description using one of the input methods above.
2. Run `scripts/extract_symptoms.py`, which sends the text to the Claude API with a structured extraction prompt.
3. The model identifies each distinct symptom in the text and maps it to the output schema.
4. Optional fields (`duration`, `severity`, `body_area`, `notes`) are populated only when evidence exists in the text — never guessed.
5. The result is written to `symptoms.json` in the current working directory.
6. A confirmation line is printed to stdout showing the number of symptoms extracted.

## Expected Output Format

`symptoms.json` is written to the working directory with the following structure:

```json
{
  "generated_at": "2026-04-26T14:30:00+00:00",
  "symptoms": [
    {
      "id": 1,
      "symptom": "headache",
      "description": "I've had a headache for two days",
      "duration": "2 days",
      "severity": "moderate",
      "body_area": "head",
      "notes": ""
    },
    {
      "id": 2,
      "symptom": "sore throat",
      "description": "my throat is sore",
      "severity": "mild"
    }
  ]
}
```

| Field | Required | Description |
|---|---|---|
| `id` | yes | Sequential integer starting at 1 |
| `symptom` | yes | Short canonical name of the symptom |
| `description` | yes | Client's own words describing the symptom |
| `duration` | no | How long the symptom has persisted, if mentioned |
| `severity` | no | `mild`, `moderate`, or `severe` — inferred from language cues |
| `body_area` | no | Affected body region, if applicable |
| `notes` | no | Extra context: onset, triggers, ambiguities, or associated symptoms |

See `references/symptom_schema.json` for the full JSON Schema and `references/severity_guide.md` for severity inference heuristics.

## Limitations and Important Checks

- **No diagnosis**: The output must never include medical diagnoses, differential diagnoses, or treatment advice. Only capture what the client explicitly reports.
- **No fabrication**: Optional fields must be omitted rather than guessed when the text provides no evidence.
- **Ambiguous symptoms**: If a symptom is unclear, still capture it and use the `notes` field to flag the ambiguity (e.g., `"notes": "client's wording was ambiguous — could refer to dizziness or lightheadedness"`).
- **Requires API key**: The script calls the Claude API. `ANTHROPIC_API_KEY` must be set in the environment and `anthropic` must be installed (`pip install anthropic`).
- **One file per run**: Each run overwrites `symptoms.json`. If you need to preserve prior runs, rename or move the file before running again.
