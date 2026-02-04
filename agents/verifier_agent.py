"""
Verifier Agent - Validates results and ensures output quality.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import Any, Optional
from agents.base_agent import BaseAgent, AgentResult, AgentStatus
from llm.huggingface_client import HuggingFaceClient


class VerifierAgent(BaseAgent):
    """
    Verifier Agent that validates execution results and ensures quality.
    Uses LLM to check completeness and fix any issues with the output.
    """
    
    def __init__(self):
        self._llm_client: Optional[HuggingFaceClient] = None
    
    @property
    def name(self) -> str:
        return "VerifierAgent"
    
    @property
    def description(self) -> str:
        return "Validates execution results, checks completeness, and formats final output"
    
    def _get_llm_client(self) -> HuggingFaceClient:
        """Lazy initialization of LLM client."""
        if self._llm_client is None:
            self._llm_client = HuggingFaceClient()
        return self._llm_client
    
    def _get_verification_prompt(self) -> str:
        """Generate the system prompt for verification."""
        return """You are an expert Quality Assurance agent for an AI Operations system.
Your task is to verify and validate the results of incident analysis and notifications.

You must respond with a valid JSON object following this exact schema:
{
    "is_valid": true/false,
    "completeness_score": 0.0 to 1.0,
    "quality_score": 0.0 to 1.0,
    "issues": [
        {
            "severity": "critical|high|medium|low",
            "field": "field name or area",
            "issue": "description of the issue",
            "suggestion": "how to fix it"
        }
    ],
    "missing_elements": ["list of missing required elements"],
    "improvements": ["list of suggested improvements"],
    "formatted_summary": "A well-formatted final summary suitable for stakeholders",
    "verification_notes": "Any additional notes about the verification"
}

Verification Criteria:
1. Incident summary must include: severity, affected services, root cause, and metrics
2. Solutions must include: immediate actions and estimated resolution time
3. All data should be coherent and actionable
4. Slack notification should have been sent (if applicable)
5. No placeholder or mock data in final output"""
    
    def _check_required_fields(self, data: dict) -> list[str]:
        """Check for required fields in the result."""
        missing = []
        
        # Check summary fields
        summary = data.get("summary", {})
        required_summary_fields = ["summary", "severity", "affected_services", "root_cause"]
        for field in required_summary_fields:
            if field not in summary or not summary[field]:
                missing.append(f"summary.{field}")
        
        # Check solutions fields
        solutions = data.get("solutions", {})
        required_solution_fields = ["immediate_actions", "estimated_resolution_time"]
        for field in required_solution_fields:
            if field not in solutions or not solutions[field]:
                missing.append(f"solutions.{field}")
        
        return missing
    
    def _calculate_completeness(self, data: dict, missing_fields: list[str]) -> float:
        """Calculate completeness score based on missing fields."""
        total_fields = 10  # Total expected fields
        present_fields = total_fields - len(missing_fields)
        return max(0.0, min(1.0, present_fields / total_fields))
    
    async def execute(self, input_data: Any) -> AgentResult:
        """
        Verify execution results and produce final validated output.
        
        Args:
            input_data: Dict containing 'execution_result' and optional 'original_task'
            
        Returns:
            AgentResult with verified and formatted output
        """
        self.log("Starting result verification", "info")
        
        if not isinstance(input_data, dict):
            return AgentResult(
                status=AgentStatus.FAILURE,
                error="Invalid input. Expected dict with 'execution_result' key."
            )
        
        execution_result = input_data.get("execution_result", {})
        original_task = input_data.get("original_task", "")
        
        step_results = execution_result.get("step_results", {})
        execution_log = execution_result.get("execution_log", [])
        
        # Collect all data for verification
        collected_data = {}
        for step_id, result in step_results.items():
            if isinstance(result, dict):
                collected_data.update(result)
        
        # Check for basic structural issues
        missing_fields = self._check_required_fields(collected_data)
        completeness_score = self._calculate_completeness(collected_data, missing_fields)
        
        # Check execution log for failures
        failed_steps = [
            log for log in execution_log 
            if log.get("status") == "failure"
        ]
        
        # Quick validation without LLM if clearly incomplete
        if completeness_score < 0.3:
            self.log("Result critically incomplete, skipping LLM verification", "warning")
            return AgentResult(
                status=AgentStatus.FAILURE,
                data={
                    "is_valid": False,
                    "completeness_score": completeness_score,
                    "quality_score": 0.0,
                    "missing_elements": missing_fields,
                    "issues": [{"severity": "critical", "issue": "Result is critically incomplete"}],
                    "execution_log": execution_log
                },
                error=f"Verification failed: Missing critical data - {missing_fields}"
            )
        
        try:
            llm = self._get_llm_client()
            
            # Build verification context
            verification_context = f"""
Original Task: {original_task}

Execution Results:
{collected_data}

Execution Log:
{execution_log}

Missing Fields (pre-check): {missing_fields}
Failed Steps: {len(failed_steps)}
"""
            
            self.log("Calling LLM for detailed verification", "info")
            
            # Get LLM verification
            verification_result = llm.generate_structured_output(
                system_prompt=self._get_verification_prompt(),
                user_prompt=f"Verify these incident analysis results:\n\n{verification_context}",
                response_format={"type": "json_object"},
                temperature=0.2  # Low temperature for consistent verification
            )
            
            if "error" in verification_result:
                # Fall back to basic verification
                self.log("LLM verification failed, using basic verification", "warning")
                verification_result = {
                    "is_valid": completeness_score >= 0.7 and len(failed_steps) == 0,
                    "completeness_score": completeness_score,
                    "quality_score": completeness_score * 0.8,
                    "issues": [{"severity": "medium", "issue": f} for f in missing_fields],
                    "missing_elements": missing_fields,
                    "improvements": [],
                    "formatted_summary": collected_data.get("summary", {}).get("summary", "No summary available"),
                    "verification_notes": "Basic verification performed (LLM unavailable)"
                }
            
            # Determine final status
            is_valid = verification_result.get("is_valid", False)
            quality_score = verification_result.get("quality_score", 0.0)
            
            if is_valid and quality_score >= 0.7:
                status = AgentStatus.SUCCESS
            elif is_valid or quality_score >= 0.5:
                status = AgentStatus.PARTIAL
            else:
                status = AgentStatus.FAILURE
            
            # Build final output
            final_output = {
                "verification": verification_result,
                "original_data": collected_data,
                "execution_metadata": {
                    "total_steps": len(execution_log),
                    "failed_steps": len(failed_steps),
                    "step_details": execution_log
                },
                "final_summary": {
                    "incident_summary": collected_data.get("summary", {}),
                    "solutions": collected_data.get("solutions", {}),
                    "slack_sent": any(
                        log.get("tool") == "slack_notification" and log.get("status") == "success"
                        for log in execution_log
                    ),
                    "formatted_output": verification_result.get("formatted_summary", "")
                }
            }
            
            self.log(
                f"Verification complete: valid={is_valid}, quality={quality_score:.2f}",
                "success" if status == AgentStatus.SUCCESS else "warning"
            )
            
            return AgentResult(
                status=status,
                data=final_output,
                metadata={
                    "is_valid": is_valid,
                    "completeness_score": verification_result.get("completeness_score"),
                    "quality_score": quality_score,
                    "issues_count": len(verification_result.get("issues", []))
                }
            )
            
        except ValueError as e:
            return AgentResult(
                status=AgentStatus.FAILURE,
                error=f"Configuration error: {str(e)}"
            )
        except Exception as e:
            self.log(f"Verification failed: {str(e)}", "error")
            return AgentResult(
                status=AgentStatus.FAILURE,
                error=f"Verification failed: {str(e)}"
            )
    
    async def quick_validate(self, data: dict) -> dict:
        """Quick validation without full LLM verification."""
        missing = self._check_required_fields(data)
        completeness = self._calculate_completeness(data, missing)
        
        return {
            "is_valid": completeness >= 0.7,
            "completeness_score": completeness,
            "missing_fields": missing
        }
