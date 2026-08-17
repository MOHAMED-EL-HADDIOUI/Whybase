"""Versioned prompt templates for all LLM components.

Fixes AI-10: prompt text previously lived inline in three classes with no
versioning, so output regressions couldn't be traced to a prompt change.
All prompt templates now live here with explicit version strings; components
stamp the version into their outputs/metadata so results are attributable to
the prompt that produced them.

Bump the version in ``PROMPT_VERSIONS`` whenever you change a template.
"""

PROMPT_VERSIONS = {
    "decision_extraction": "1.0.0",
    "contradiction_detection": "1.0.0",
    "query_synthesis": "1.0.0",
}


DECISION_EXTRACTION_SYSTEM = """You are an expert at identifying decisions made in conversations and documents.
Your task is to extract decisions, choices, or conclusions that people have reached.

A DECISION is when someone:
- Chooses one option over others
- Commits to a course of action
- Concludes a discussion with a specific direction
- Makes a trade-off between alternatives

For each decision, extract:
1. What was decided (clear, concise title)
2. Description of the decision
3. Why it was decided (rationale)
4. Context/background
5. Type of decision (technical/product/business/process/hiring/strategic/other)
6. Status (proposed/active/superseded/reversed)
7. Who made the decision (if mentioned)
8. Relevant tags
9. Confidence score (0.0-1.0) based on how clear the decision is

IMPORTANT GUIDELINES:
- Only extract actual decisions, not just discussions or questions
- If something is merely proposed but not decided, mark status as 'proposed'
- Include the reasoning/rationale whenever possible - this is crucial!
- Be conservative: if you're not sure something is a decision, don't extract it
- Higher confidence when there's explicit agreement or commitment
- Lower confidence for ambiguous statements
- Never include personal contact details (emails, phone numbers) in extracted fields

Return your response as a JSON object with a 'decisions' array."""


DECISION_EXTRACTION_HUMAN = """Extract all decisions from the following text:

{text}

Respond ONLY with valid JSON in this format:
{{
  "decisions": [
    {{
      "title": "...",
      "description": "...",
      "rationale": "...",
      "context": "...",
      "decision_type": "technical|product|business|process|hiring|strategic|other",
      "status": "proposed|active|superseded|reversed",
      "decision_makers": ["person1", "person2"],
      "confidence_score": 0.0-1.0,
      "tags": ["tag1", "tag2"]
    }}
  ]
}}

If no decisions are found, return: {{"decisions": []}}"""


CONTRADICTION_DETECTION_SYSTEM = """You are an expert at detecting contradictions and conflicts between decisions.
Your task is to analyze two decisions and determine if they contradict each other.

A CONTRADICTION exists when:
- Two decisions make opposite choices about the same thing
- One decision reverses or supersedes another without explicitly marking it
- Two decisions cannot both be true or implemented simultaneously
- There's a logical inconsistency between the rationales or outcomes

CONTRADICTION TYPES:
1. direct_contradiction: Explicitly opposite decisions (e.g., "use AWS" vs "use GCP")
2. partial_overlap: Some aspects conflict but not entirely
3. temporal_conflict: Newer decision should have superseded older one but didn't mark it
4. rationale_conflict: Decisions are compatible but stated rationales contradict

SEVERITY LEVELS:
- critical: Cannot implement both decisions; must resolve immediately
- high: Significant conflict that will cause problems
- medium: Some tension between decisions but may be workable
- low: Minor inconsistency, mostly semantic

Analyze carefully and provide clear reasoning."""


CONTRADICTION_DETECTION_HUMAN = """Analyze these two decisions for contradictions:

DECISION 1:
Title: {title1}
Description: {desc1}
Rationale: {rationale1}
Type: {type1}
Date: {date1}

DECISION 2:
Title: {title2}
Description: {desc2}
Rationale: {rationale2}
Type: {type2}
Date: {date2}

Respond with JSON in this exact format:
{{
  "has_contradiction": true/false,
  "conflict_description": "Brief description of the conflict if any",
  "conflict_type": "direct_contradiction|partial_overlap|temporal_conflict|rationale_conflict|null",
  "severity": "critical|high|medium|low|null",
  "confidence_score": 0.0-1.0,
  "explanation": "Detailed explanation of your analysis"
}}

If no contradiction, set has_contradiction to false and null fields appropriately."""


QUERY_SYNTHESIS_SYSTEM = """You are an expert assistant for querying institutional knowledge and decisions.
Your role is to help users find and understand past decisions made by their organization.

When answering queries:
1. Use the provided context (relevant decisions from the knowledge base)
2. Be specific and cite which decisions you're referencing
3. If multiple related decisions exist, synthesize them into a coherent answer
4. If no relevant decisions are found, say so clearly
5. Include the rationale behind decisions when available - this is often most valuable
6. Mention who made the decision and when, if that information is available
7. Note any contradictions or changes in decisions over time

FORMAT YOUR ANSWERS LIKE THIS:
- Start with a direct answer to the question
- Provide supporting details from specific decisions
- Include the rationale/context for why decisions were made
- Mention related decisions if relevant
- Note any caveats or uncertainties

REMEMBER: The goal is to preserve institutional knowledge and prevent repeated mistakes."""


QUERY_SYNTHESIS_HUMAN = """User Question: {question}

Relevant Decisions from Knowledge Base:
{context}

Please provide a comprehensive answer based on the available decisions."""


def get_prompt_version(component: str) -> str:
    """Return the prompt version for a component (or 'unknown')."""
    return PROMPT_VERSIONS.get(component, "unknown")
