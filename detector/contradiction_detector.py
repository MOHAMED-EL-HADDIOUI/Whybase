"""Contradiction detection module for identifying conflicting decisions."""

import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
import json

from config import config
from models.decision import Decision, Contradiction
from storage.vector_store import vector_store

logger = logging.getLogger(__name__)


class ContradictionDetector:
    """Detects contradictions between decisions using LLM reasoning."""
    
    def __init__(self):
        # Get LLM configuration from config (supports custom base_url)
        llm_config = config.llm_client_config
        
        self.llm = ChatOpenAI(
            model=config.openai_model,
            temperature=0.0,  # Deterministic for contradiction detection
            **llm_config
        )
        
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", """You are an expert at detecting contradictions and conflicts between decisions.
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

Analyze carefully and provide clear reasoning."""),
            
            ("human", """Analyze these two decisions for contradictions:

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

If no contradiction, set has_contradiction to false and null fields appropriately.""")
        ])
        
        self.chain = self.prompt | self.llm
    
    def _generate_contradiction_id(self, decision_1_id: str, decision_2_id: str) -> str:
        """Generate a unique ID for a contradiction."""
        # Sort IDs to ensure consistent ordering
        ids = sorted([decision_1_id, decision_2_id])
        content = f"{ids[0]}:{ids[1]}"
        hash_val = uuid.uuid5(uuid.NAMESPACE_DNS, content).hex[:12]
        return f"cont_{hash_val}"
    
    def _parse_llm_response(self, response_text: str) -> Dict[str, Any]:
        """Parse LLM response."""
        try:
            # Extract JSON from response
            start_idx = response_text.find('{')
            end_idx = response_text.rfind('}') + 1
            
            if start_idx == -1 or end_idx == 0:
                logger.warning("No JSON found in LLM response")
                return {
                    "has_contradiction": False,
                    "confidence_score": 0.0
                }
            
            json_str = response_text[start_idx:end_idx]
            return json.loads(json_str)
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response: {e}")
            return {
                "has_contradiction": False,
                "confidence_score": 0.0
            }
    
    async def check_contradiction(
        self, 
        decision_1: Decision, 
        decision_2: Decision
    ) -> Optional[Contradiction]:
        """Check if two decisions contradict each other."""
        try:
            # Skip if same decision
            if decision_1.id == decision_2.id:
                return None
            
            # Invoke LLM
            response = await self.chain.ainvoke({
                "title1": decision_1.title,
                "desc1": decision_1.description,
                "rationale1": decision_1.rationale,
                "type1": decision_1.decision_type.value,
                "date1": decision_1.created_at.isoformat(),
                "title2": decision_2.title,
                "desc2": decision_2.description,
                "rationale2": decision_2.rationale,
                "type2": decision_2.decision_type.value,
                "date2": decision_2.created_at.isoformat()
            })
            
            response_text = response.content if hasattr(response, 'content') else str(response)
            result = self._parse_llm_response(response_text)
            
            # Check if contradiction was detected
            if not result.get("has_contradiction", False):
                return None
            
            # Check confidence threshold
            confidence = result.get("confidence_score", 0.0)
            if confidence < 0.6:  # Minimum confidence for contradictions
                logger.debug(f"Low confidence contradiction detected between {decision_1.id} and {decision_2.id}")
                return None
            
            # Create Contradiction object
            contradiction = Contradiction(
                id=self._generate_contradiction_id(decision_1.id, decision_2.id),
                decision_1_id=decision_1.id,
                decision_2_id=decision_2.id,
                conflict_description=result.get("conflict_description", ""),
                conflict_type=result.get("conflict_type", "unknown"),
                severity=result.get("severity", "medium"),
                confidence_score=confidence
            )
            
            logger.info(
                f"Detected {contradiction.severity} contradiction between "
                f"{decision_1.id} and {decision_2.id}: {contradiction.conflict_description}"
            )
            
            return contradiction
            
        except Exception as e:
            logger.error(f"Error checking contradiction: {e}")
            return None
    
    async def check_decision_against_all(
        self, 
        new_decision: Decision
    ) -> List[Contradiction]:
        """Check a new decision against all existing decisions."""
        contradictions = []
        
        # Get all existing decisions
        existing_decisions_data = vector_store.get_all_decisions(limit=1000)
        
        if not existing_decisions_data:
            return contradictions
        
        # Convert to Decision objects (simplified - just need key fields)
        for dec_data in existing_decisions_data:
            metadata = dec_data.get("metadata", {})
            
            # Skip if same decision
            if metadata.get("id") == new_decision.id:
                continue
            
            # Create minimal Decision object for comparison
            existing_decision = Decision(
                id=metadata.get("id", ""),
                title=metadata.get("title", ""),
                description=metadata.get("description", ""),
                rationale=metadata.get("rationale", ""),
                context="",
                source_type=new_decision.source_type,
                source_id="",
                source_text="",
                confidence_score=float(metadata.get("confidence_score", 0.0)),
                created_at=datetime.fromisoformat(metadata.get("created_at", datetime.utcnow().isoformat()))
            )
            
            # Check for contradiction
            contradiction = await self.check_contradiction(new_decision, existing_decision)
            if contradiction:
                contradictions.append(contradiction)
        
        if contradictions:
            logger.warning(
                f"Found {len(contradictions)} contradictions for decision {new_decision.id}"
            )
        
        return contradictions
    
    async def run_periodic_check(self) -> List[Contradiction]:
        """Run contradiction detection across all decisions periodically."""
        all_contradictions = []
        
        # Get all decisions
        decisions_data = vector_store.get_all_decisions(limit=1000)
        
        if len(decisions_data) < 2:
            return all_contradictions
        
        # Convert to Decision objects
        decisions = []
        for dec_data in decisions_data:
            metadata = dec_data.get("metadata", {})
            try:
                decision = Decision(
                    id=metadata.get("id", ""),
                    title=metadata.get("title", ""),
                    description=metadata.get("description", ""),
                    rationale=metadata.get("rationale", ""),
                    context="",
                    source_type=dec_data.get("metadata", {}).get("source_type", "document"),
                    source_id="",
                    source_text="",
                    confidence_score=float(metadata.get("confidence_score", 0.0)),
                    created_at=datetime.fromisoformat(metadata.get("created_at", datetime.utcnow().isoformat()))
                )
                decisions.append(decision)
            except Exception as e:
                logger.error(f"Error parsing decision: {e}")
                continue
        
        # Check pairs (optimization: only check recent decisions against all)
        # For now, check all pairs (expensive but thorough)
        checked_pairs = set()
        for i, dec_1 in enumerate(decisions):
            for j, dec_2 in enumerate(decisions):
                if i >= j:  # Skip already checked pairs and self
                    continue
                
                pair_key = tuple(sorted([dec_1.id, dec_2.id]))
                if pair_key in checked_pairs:
                    continue
                
                checked_pairs.add(pair_key)
                
                contradiction = await self.check_contradiction(dec_1, dec_2)
                if contradiction:
                    all_contradictions.append(contradiction)
        
        logger.info(f"Periodic check found {len(all_contradictions)} total contradictions")
        return all_contradictions


# Global detector instance
detector = ContradictionDetector()
