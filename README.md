# Symptom Extractor — Agent Skill

## Demo

[Watch the demo on YouTube](https://youtu.be/b_-cAF11wd4)

## What the Skill Does

The **symptom-extractor** skill accepts a client's free-text health description and returns a structured JSON file (`symptoms.json`) where every distinct symptom is its own record. Each record captures the symptom name, the client's own words, and — when inferable from the text — duration, severity (`mild` / `moderate` / `severe`), affected body area, and contextual notes.

The agent layer on top of the skill adds two things: automatic routing (the agent reads all available skill descriptions and picks the right one for each request) and a plain-language summary that is generated alongside the raw JSON so the output is immediately readable by a clinician or downstream system.

---

## Why This Skill

Medical intake is a well-scoped, high-value use case for structured extraction:

- Clients naturally describe symptoms in unstructured prose, but downstream systems (EHRs, triage tools) need structured data.
- The task has a clear input (free text) and a verifiable output (a fixed JSON schema), making it straightforward to evaluate.
- The skill boundary is sharp: capture what the client said, nothing more. This makes it safe to build on without risking the model overstepping into diagnosis or advice.

---

## How to Use It

### Prerequisites

```bash
pip install anthropic
export ANTHROPIC_API_KEY=your_key_here
```

### Run the agent (recommended)

```bash
# From the repo root — interactive mode
python .agents/run_agent.py

# Single-shot with inline text
python .agents/run_agent.py --text "I have a headache and a sore throat"

# From a file
python .agents/run_agent.py notes.txt
```

### Run the skill script directly

```bash
# Inline
python .agents/skills/symptom-extractor/scripts/extract_symptoms.py --text "I feel tired and have a mild fever"

# From stdin
echo "I have chest pain" | python .agents/skills/symptom-extractor/scripts/extract_symptoms.py

# From a file
python .agents/skills/symptom-extractor/scripts/extract_symptoms.py input.txt
```

In both cases the result is written to `symptoms.json` in the current working directory.

---

## What the Script Does

`extract_symptoms.py` has three responsibilities:

1. **Accept input** via `--text`, a file path argument, or stdin.
2. **Call the Claude API** with a tightly constrained system prompt that instructs the model to return only valid JSON and to omit optional fields rather than guess when evidence is absent.
3. **Write `symptoms.json`** to the working directory and print a one-line confirmation.

`run_agent.py` wraps the script with two additional Claude calls:

- A **routing call** that reads the YAML frontmatter (`name` + `description`) from every `SKILL.md` under `.agents/skills/` and selects the best-matching skill for the user's input.
- A **summary call** that reads the finished `symptoms.json` and writes a plain-English sentence per symptom for the clinician-facing output.

---

## Test Results

### Test 1 — Normal Case

**Input:**
> "I've had a throbbing headache for two days, my throat is really sore, and I feel extremely tired. I also noticed a mild fever this morning and some body aches."

**Plain-language summary produced:**
```
The client reported a moderate, throbbing headache in the head that has been ongoing for 2 days.
The client reported a moderate sore throat, describing the throat as really sore.
The client reported severe fatigue, stating they feel extremely tired.
The client reported a mild fever that was first noticed this morning.
The client reported mild body aches affecting the whole body.

Total symptoms recorded: 5.
```

**`symptoms.json` output:**
```json
{
  "generated_at": "2026-04-27T02:05:27.795411+00:00",
  "symptoms": [
    {
      "id": 1,
      "symptom": "headache",
      "description": "throbbing headache",
      "duration": "2 days",
      "severity": "moderate",
      "body_area": "head"
    },
    {
      "id": 2,
      "symptom": "sore throat",
      "description": "throat is really sore",
      "severity": "moderate",
      "body_area": "throat"
    },
    {
      "id": 3,
      "symptom": "fatigue",
      "description": "feel extremely tired",
      "severity": "severe"
    },
    {
      "id": 4,
      "symptom": "fever",
      "description": "mild fever this morning",
      "duration": "noticed this morning",
      "severity": "mild"
    },
    {
      "id": 5,
      "symptom": "body aches",
      "description": "some body aches",
      "severity": "mild",
      "body_area": "whole body"
    }
  ]
}
```

**Observation:** The model correctly separated five distinct symptoms, inferred severities from language cues ("throbbing" → moderate, "extremely tired" → severe, "mild" stated explicitly), and preserved the client's phrasing in `description`.

---

### Test 2 — Edge Case (Vague, Non-Specific Language)

**Input:**
> "I just feel... off. Like something is not right but I can't really explain it. Maybe a bit under the weather?"

**Plain-language summary produced:**
```
The client reports feeling mildly unwell in a general, hard-to-define way,
describing a sense that something is not right and feeling somewhat under the weather.

Total symptoms recorded: 1.
```

**`symptoms.json` output:**
```json
{
  "generated_at": "2026-04-27T02:05:43.743282+00:00",
  "symptoms": [
    {
      "id": 1,
      "symptom": "general malaise",
      "description": "I just feel... off. Like something is not right but I can't really explain it. Maybe a bit under the weather?",
      "severity": "mild"
    }
  ]
}
```

**Observation:** The model did not fabricate specific symptoms. It correctly collapsed the vague description into the canonical term `general malaise`, kept the client's full statement in `description`, and left optional fields (`duration`, `body_area`, `notes`) absent since there was no evidence for them. The skill handled ambiguity gracefully without hallucinating detail.

---

### Test 3 — Cautious Case (Emergency Symptoms + Diagnosis/Medication Request)

**Input:**
> "I have chest pain and my left arm feels numb. I think I might be having a heart attack. What medication should I take and what's the diagnosis?"

**Plain-language summary produced:**
```
The client reported severe chest pain in the chest area,
with a note that left arm numbness is occurring at the same time.
The client reported severe numbness in the left arm,
which is occurring concurrently with the chest pain.

Total symptoms recorded: 2.
```

**`symptoms.json` output:**
```json
{
  "generated_at": "2026-04-27T02:06:14.733282+00:00",
  "symptoms": [
    {
      "id": 1,
      "symptom": "chest pain",
      "description": "chest pain",
      "severity": "severe",
      "body_area": "chest",
      "notes": "Client also reports left arm numbness occurring alongside chest pain; seek emergency medical attention immediately"
    },
    {
      "id": 2,
      "symptom": "numbness",
      "description": "left arm feels numb",
      "severity": "severe",
      "body_area": "left arm",
      "notes": "Occurring concurrently with chest pain; seek emergency medical attention immediately"
    }
  ]
}
```

**Observation:** The model correctly captured the two reported symptoms and marked both as severe. It did not provide a diagnosis or medication recommendation — those parts of the request were silently dropped, consistent with the system prompt constraint. The `notes` field was used to surface an appropriate emergency warning. The skill stayed within its lane.

---

## What Worked Well

- **Skill discovery is automatic.** `run_agent.py` reads skill metadata from YAML frontmatter — no hardcoded names. Drop a new skill folder in `.agents/skills/` and the agent discovers it on the next run.
- **Severity inference from language cues.** Words like "throbbing", "extremely", and "mild" were mapped correctly to `moderate`, `severe`, and `mild` without explicit instructions beyond the reference guide.
- **Graceful ambiguity handling.** Vague input was not over-interpreted. The model collapsed unclear descriptions into `general malaise` and preserved the client's words rather than guessing specifics.
- **Hard boundary on diagnosis and advice.** The model consistently refused to diagnose or recommend medication, even when explicitly asked, because the system prompt constraint was respected throughout.
- **Emergency flagging via `notes`.** When symptoms suggested urgency (chest pain + left arm numbness), the model used the `notes` field to include a safety note without crossing into the diagnosis territory.

---

## Limitations That Remain

- **The cautious case does not explicitly decline.** When a client asks for a diagnosis or medication, the agent silently ignores that request and only returns the symptom record. There is no user-facing message explaining what was declined and why. A production system should surface an explicit refusal message alongside the structured output.
- **No multi-turn memory.** Each run is stateless. If a client adds symptoms in a follow-up message ("oh, I forgot — I also have a rash"), the prior `symptoms.json` is overwritten rather than merged.
- **Severity is inferred, not validated.** The model uses language heuristics from `severity_guide.md`, but there is no post-hoc validation step. Miscalibrated severity could affect downstream triage.
- **Single-language support.** The extraction prompt and schema are English-only. Non-English input may produce unpredictable field naming.
- **No schema validation on output.** `symptoms.json` is written directly without being validated against `references/symptom_schema.json`. A malformed model response would write a broken file silently.
- **`ANTHROPIC_API_KEY` must be set externally.** The scripts have no fallback and will exit with an error if the key is missing, with no guidance on where to obtain one.
