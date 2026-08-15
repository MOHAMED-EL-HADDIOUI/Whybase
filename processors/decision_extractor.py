"""Decision extraction using LLM to identify decisions from text."""

import logging
import json
from typing import List, Optional, Tuple
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel, Field
import hashlib

from config import config
from models.decision import Decision, DecisionType, DecisionStatus, SourceType, Document

logger = logging.getLogger(__name__)


class DecisionExtraction(BaseModel):
    """Schema for LLM decision extraction output."""
    
    decisions: List[dict] = Field(
        ..., 
        description="List of decisions found in the text"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "decisions": [
                    {
                        "title": "Use PostgreSQL for new microservice",
                        "description": "The team decided to use PostgreSQL instead of MongoDB for the new user service",
                        "rationale": "PostgreSQL provides better ACID compliance and the team has more experience with it",
                        "context": "Discussion about database choice for the new user authentication service",
                        "decision_type": "technical",
                        "status": "active",
                        "decision_makers": ["Alice", "Bob"],
                        "confidence_score": 0.95,
                        "tags": ["database", "architecture"]
                    }
                ]
            }
        }


class DecisionExtractor:
    """Extracts structured decisions from unstructured text using LLM."""
    
    def __init__(self):
        # Get LLM configuration from config
        llm_config = config.llm_client_config
        
        self.llm = ChatOpenAI(
            model=config.openai_model,
            temperature=0.1,  # Low temperature for consistent extraction
            **llm_config
        )
        
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", """You are an expert at identifying decisions made in conversations and documents.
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

Return your response as a JSON object with a 'decisions' array."""),
            
            ("human", """Extract all decisions from the following text:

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

If no decisions are found, return: {{"decisions": []}}""")
        ])
        
        self.chain = self.prompt | self.llm
    
    def _generate_decision_id(self, source_id: str, title: str) -> str:
        """Generate a unique ID for a decision."""
        content = f"{source_id}:{title}"
        hash_val = hashlib.md5(content.encode()).hexdigest()[:12]
        return f"dec_{hash_val}"
    
    def _parse_llm_response(self, response_text: str) -> List[dict]:
        """Parse LLM response to extract decisions."""
        try:
            # Try to find JSON in the response
            start_idx = response_text.find('{')
            end_idx = response_text.rfind('}') + 1
            
            if start_idx == -1 or end_idx == 0:
                logger.warning("No JSON found in LLM response")
                return []
            
            json_str = response_text[start_idx:end_idx]
            parsed = json.loads(json_str)
            return parsed.get("decisions", [])
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response: {e}")
            logger.debug(f"Response text: {response_text}")
            return []
    
    async def extract_decisions(self, document: Document) -> List[Decision]:
        """Extract decisions from a document."""
        try:
            # Invoke LLM
            response = await self.chain.ainvoke({"text": document.content})
            response_text = response.content if hasattr(response, 'content') else str(response)
            
            # Parse response
            extracted = self._parse_llm_response(response_text)
            
            # Convert to Decision objects
            decisions = []
            for dec in extracted:
                # Skip low-confidence decisions
                confidence = dec.get("confidence_score", 0.0)
                if confidence < config.decision_confidence_threshold:
                    logger.debug(f"Skipping low-confidence decision: {dec.get('title')}")
                    continue
                
                # Determine decision type
                try:
                    decision_type = DecisionType(dec.get("decision_type", "other"))
                except ValueError:
                    decision_type = DecisionType.OTHER
                
                # Determine status
                try:
                    status = DecisionStatus(dec.get("status", "active"))
                except ValueError:
                    status = DecisionStatus.ACTIVE
                
                # Generate ID
                decision_id = self._generate_decision_id(
                    document.id, 
                    dec.get("title", "")[:50]
                )
                
                decision = Decision(
                    id=decision_id,
                    title=dec.get("title", "")[:200],  # Limit length
                    description=dec.get("description", "")[:1000],
                    rationale=dec.get("rationale", "")[:1000],
                    context=dec.get("context", "")[:1000],
                    decision_type=decision_type,
                    status=status,
                    decision_makers=dec.get("decision_makers", []),
                    source_type=document.source_type,
                    source_id=document.id,
                    source_url=document.metadata.get("url"),
                    source_text=document.content[:2000],  # Keep excerpt
                    confidence_score=confidence,
                    tags=dec.get("tags", [])
                )
                decisions.append(decision)
            
            logger.info(f"Extracted {len(decisions)} decisions from document {document.id}")
            return decisions
            
        except Exception as e:
            logger.error(f"Error extracting decisions from document {document.id}: {e}")
            return []
    
    async def extract_decisions_batch(self, documents: List[Document]) -> List[Decision]:
        """Extract decisions from multiple documents."""
        all_decisions = []
        
        for doc in documents:
            decisions = await self.extract_decisions(doc)
            all_decisions.extend(decisions)
        
        logger.info(f"Extracted {len(all_decisions)} total decisions from {len(documents)} documents")
        return all_decisions


# Global extractor instance
extractor = DecisionExtractor()
