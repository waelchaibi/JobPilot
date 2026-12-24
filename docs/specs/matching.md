# Matching Engine — Initial Specification

## Purpose

Rank jobs by how well their stated requirements and conditions align with the candidate's verified profile and configurable preferences.

A score is a prioritization aid, not a probability of interview, hiring, or success.

## Inputs

- Candidate skills and proficiency context.
- Candidate experience and project evidence.
- Candidate education and languages.
- Candidate preferences.
- Extracted job requirements.
- Job location, contract, seniority and salary information.
- Scoring configuration and version.

## Initial dimensions

| Dimension | Initial weight |
|---|---:|
| Technical skills | 35 |
| Experience alignment | 20 |
| Seniority alignment | 15 |
| Location and contract | 15 |
| Languages | 10 |
| Salary alignment | 5 |

Weights are configurable and must be validated. They should sum to 100, or be normalized by a documented deterministic rule.

## Missing information

Do not treat unknown data as a negative fact.

Examples:
- No salary listed: salary is unknown, not zero.
- Skill absent from CV: unverified, not necessarily absent.
- No stated language level: unknown.
- Job seniority unclear: unknown.

For missing dimensions, either:
1. Exclude the dimension and renormalize the remaining applicable weights, while showing coverage; or
2. Apply an explicitly configured neutral treatment.

The first approach is recommended for v1. Display a data-coverage indicator so that a high score based on incomplete information is not misleading.

Sprint 4 implements the first approach. A dimension with insufficient known data is stored as `null`, excluded from the overall score, and listed under `unknowns`. Coverage is the share of configured weight that belonged to scored dimensions.

Scoring version `2.0` is deterministic. Each technical requirement is classified as equivalent, strongly related, partially related, unrelated, or uncertain. Exact names match first. Known aliases map to a canonical skill. Different expressions with the same meaning are compared with the local multilingual model `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`. Related skills receive a partial score and an explanation that they are not equivalent. A skill absent from the profile is unverified, not a confirmed gap. Once candidate skills can be compared, an unverified technical requirement contributes 0 to the technical average and therefore lowers the score. If technical skills were not compared, the overall score is capped at 49 and is not a strong technical fit.

The original requirement wording, canonical skill, context, supporting evidence, relationship, confidence, and source section are stored on the match. Model output is not flattened to a keyword array. Embeddings are computed in process. No pgvector dimension is hardcoded, because this version compares short phrases rather than stored document vectors.

## Skill matching

Normalize synonyms and related terms carefully. Distinguish:
- Exact match.
- Equivalent technology or concept.
- Related/transferable skill.
- Unverified.
- Explicit mismatch.

Do not claim that related skills are equivalent without explanation.

## Output schema

```json
{
  "overall_score": 0,
  "coverage": 0,
  "score_breakdown": {
    "technical_skills": null,
    "experience_alignment": null,
    "seniority_alignment": null,
    "location_contract": null,
    "languages": null,
    "salary": null
  },
  "strengths": [],
  "gaps": [],
  "unknowns": [],
  "concerns": [],
  "evidence_refs": [],
  "recommendation": "consider",
  "scoring_version": "1.0"
}
```

Use `null` for unavailable dimension scores. Validate all outputs.

## Evaluation

Build a manually reviewed dataset of representative job descriptions. Measure:
- Requirement extraction accuracy.
- Match ranking usefulness.
- False positives.
- False negatives.
- Stability across repeated runs.
- Whether explanations cite actual candidate evidence.

Collect candidate feedback on shortlist/dismiss decisions. Do not automatically change weights without showing the proposed change and obtaining approval.
