"""
Hugging Face LLM Client for structured outputs and reasoning.
Uses free Hugging Face Inference API.
"""
import os
import json
import re
from typing import Any, Optional
import httpx
from dotenv import load_dotenv

load_dotenv()


class HuggingFaceClient:
    """Client for interacting with Hugging Face Inference API for LLM-powered reasoning."""
    
    def __init__(self):
        self.api_key = os.getenv("HUGGINGFACE_API_KEY", "")
        # Use openai-community/gpt2 as requested
        self.model = os.getenv("HUGGINGFACE_MODEL", "openai-community/gpt2")
        self.api_url = f"https://api-inference.huggingface.co/models/{self.model}"
        
        # Fallback models in case primary is unavailable
        self.fallback_models = [
            "gpt2-medium",
            "gpt2-large",
            "distilgpt2"
        ]
        
        self.headers = {
            "Content-Type": "application/json"
        }
        if self.api_key:
            self.headers["Authorization"] = f"Bearer {self.api_key}"
    
    def _extract_json(self, text: str) -> dict:
        """Extract JSON from LLM response text."""
        # Try to find JSON in the response
        json_patterns = [
            r'\{[\s\S]*\}',  # Match any JSON object
            r'\[[\s\S]*\]',  # Match any JSON array
        ]
        
        for pattern in json_patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                try:
                    return json.loads(match)
                except json.JSONDecodeError:
                    continue
        
        # If no valid JSON found, return error
        return {"error": "Could not extract JSON from response", "raw": text}
    
    def generate_structured_output(
        self,
        system_prompt: str,
        user_prompt: str,
        response_format: Optional[dict] = None,
        temperature: float = 0.7,
        max_tokens: int = 500
    ) -> dict:
        """
        Generate structured JSON output from the LLM.
        """
        # GPT-2 style prompt - simpler format works better
        full_prompt = f"""{system_prompt}

Task: {user_prompt}

Response (JSON format):"""

        payload = {
            "inputs": full_prompt,
            "parameters": {
                "temperature": temperature,
                "max_new_tokens": max_tokens,
                "return_full_text": False,
                "do_sample": True,
                "top_p": 0.9
            }
        }
        
        # Try primary model then fallbacks
        models_to_try = [self.model] + self.fallback_models
        last_error = None
        
        for model in models_to_try:
            try:
                api_url = f"https://api-inference.huggingface.co/models/{model}"
                with httpx.Client(timeout=120.0) as client:
                    response = client.post(
                        api_url,
                        headers=self.headers,
                        json=payload
                    )
                    
                    if response.status_code == 503:
                        # Model is loading, try next
                        continue
                    
                    if response.status_code in [410, 404]:
                        # Model unavailable, try next
                        continue
                    
                    response.raise_for_status()
                    result = response.json()
                    
                    if isinstance(result, list) and len(result) > 0:
                        generated_text = result[0].get("generated_text", "")
                    else:
                        generated_text = str(result)
                    
                    return self._extract_json(generated_text)
                    
            except httpx.TimeoutException:
                last_error = "Request timed out. The model may be loading."
                continue
            except Exception as e:
                last_error = str(e)
                continue
        
        return {"error": f"LLM request failed after trying all models: {last_error}"}
    
    def _generate_fallback_summary(self, logs: str) -> dict:
        """Generate a rule-based fallback summary when LLM fails."""
        logs_lower = logs.lower()
        
        # Detect severity
        severity = "medium"
        if any(word in logs_lower for word in ["critical", "fatal", "crash", "down", "outage"]):
            severity = "critical"
        elif any(word in logs_lower for word in ["error", "failed", "exception", "timeout"]):
            severity = "high"
        elif any(word in logs_lower for word in ["warning", "warn", "slow", "degraded"]):
            severity = "medium"
        else:
            severity = "low"
        
        # Detect affected services
        services = []
        common_services = ["api", "database", "server", "web", "auth", "cache", "queue", "worker"]
        for svc in common_services:
            if svc in logs_lower:
                services.append(svc)
        if not services:
            services = ["unknown service"]
        
        # Extract error patterns
        error_patterns = []
        if "cpu" in logs_lower or "95%" in logs or "100%" in logs:
            error_patterns.append("High CPU usage detected")
        if "memory" in logs_lower or "oom" in logs_lower:
            error_patterns.append("Memory issues detected")
        if "timeout" in logs_lower:
            error_patterns.append("Timeout errors")
        if "connection" in logs_lower:
            error_patterns.append("Connection issues")
        if not error_patterns:
            error_patterns = ["General incident reported"]
        
        return {
            "summary": f"Incident detected with {severity} severity affecting {', '.join(services)}. {' '.join(error_patterns)}.",
            "severity": severity,
            "affected_services": services,
            "root_cause": f"Analysis indicates issues related to: {', '.join(error_patterns)}",
            "error_patterns": error_patterns,
            "timeline": [{"timestamp": "now", "event": "Incident reported"}],
            "metrics": {"error_count": 1, "affected_users": "unknown", "duration": "ongoing"}
        }
    
    def _generate_fallback_solutions(self, incident_summary: dict) -> dict:
        """Generate rule-based fallback solutions when LLM fails."""
        severity = incident_summary.get("severity", "medium")
        error_patterns = incident_summary.get("error_patterns", [])
        
        immediate_actions = []
        investigation_steps = []
        preventive_measures = []
        
        # Generate actions based on patterns
        patterns_str = " ".join(error_patterns).lower()
        
        if "cpu" in patterns_str:
            immediate_actions.append({"priority": 1, "action": "Check for runaway processes", "command": "top -c"})
            immediate_actions.append({"priority": 2, "action": "Scale up resources or restart affected service"})
            investigation_steps.append("Review process CPU usage with 'top' or 'htop'")
            investigation_steps.append("Check for infinite loops or resource-heavy operations")
            preventive_measures.append("Implement CPU usage alerts at 80% threshold")
        
        if "memory" in patterns_str:
            immediate_actions.append({"priority": 1, "action": "Check memory usage", "command": "free -h"})
            immediate_actions.append({"priority": 2, "action": "Restart services with memory leaks"})
            investigation_steps.append("Analyze heap dumps for memory leaks")
            preventive_measures.append("Configure memory limits and alerts")
        
        if "timeout" in patterns_str or "connection" in patterns_str:
            immediate_actions.append({"priority": 1, "action": "Check network connectivity"})
            immediate_actions.append({"priority": 2, "action": "Verify dependent services are healthy"})
            investigation_steps.append("Review connection pool settings")
            preventive_measures.append("Implement connection pooling and retry logic")
        
        if not immediate_actions:
            immediate_actions.append({"priority": 1, "action": "Review logs for detailed error messages"})
            immediate_actions.append({"priority": 2, "action": "Check service health status"})
            investigation_steps.append("Gather more diagnostic information")
            preventive_measures.append("Improve monitoring and alerting")
        
        return {
            "immediate_actions": immediate_actions,
            "investigation_steps": investigation_steps if investigation_steps else ["Gather more logs", "Review recent changes"],
            "preventive_measures": preventive_measures if preventive_measures else ["Implement better monitoring"],
            "monitoring_recommendations": ["Set up comprehensive alerting", "Monitor key metrics"],
            "runbook_link": "incident-response-runbook",
            "escalation_needed": severity in ["critical", "high"],
            "estimated_resolution_time": "15 minutes" if severity == "low" else "30-60 minutes" if severity == "medium" else "1-2 hours"
        }
    
    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> str:
        """Generate plain text response from the LLM."""
        full_prompt = f"<s>[INST] {system_prompt}\n\n{user_prompt} [/INST]"
        
        payload = {
            "inputs": full_prompt,
            "parameters": {
                "temperature": temperature,
                "max_new_tokens": max_tokens,
                "return_full_text": False
            }
        }
        
        try:
            with httpx.Client(timeout=120.0) as client:
                response = client.post(
                    self.api_url,
                    headers=self.headers,
                    json=payload
                )
                response.raise_for_status()
                result = response.json()
                
                if isinstance(result, list) and len(result) > 0:
                    return result[0].get("generated_text", "")
                return str(result)
                
        except Exception as e:
            return f"Error: {str(e)}"
    
    def summarize_logs(self, logs: str) -> dict:
        """Summarize incident logs and extract key information."""
        system_prompt = """You are an expert DevOps incident analyst. Analyze the provided logs and return a JSON response with this exact structure:
{
    "summary": "Brief 2-3 sentence summary of the incident",
    "severity": "critical or high or medium or low",
    "affected_services": ["list", "of", "affected", "services"],
    "root_cause": "Identified or suspected root cause",
    "error_patterns": ["list of error patterns found"],
    "timeline": [{"timestamp": "time", "event": "description"}],
    "metrics": {"error_count": 0, "affected_users": "estimate", "duration": "duration"}
}"""

        result = self.generate_structured_output(
            system_prompt=system_prompt,
            user_prompt=f"Analyze these incident logs:\n\n{logs}",
            response_format={"type": "json_object"}
        )
        
        # If LLM failed, use fallback
        if "error" in result:
            print("[INFO] LLM unavailable, using intelligent rule-based analysis...")
            return self._generate_fallback_summary(logs)
        
        return result
    
    def suggest_solutions(self, incident_summary: dict) -> dict:
        """Generate solution suggestions based on incident summary."""
        system_prompt = """You are an expert DevOps engineer. Based on the incident summary, provide solutions in this exact JSON format:
{
    "immediate_actions": [{"priority": 1, "action": "description", "command": "optional command"}],
    "investigation_steps": ["Step 1", "Step 2"],
    "preventive_measures": ["measure 1", "measure 2"],
    "monitoring_recommendations": ["recommendation 1"],
    "runbook_link": "suggested runbook name",
    "escalation_needed": false,
    "estimated_resolution_time": "time estimate"
}"""

        result = self.generate_structured_output(
            system_prompt=system_prompt,
            user_prompt=f"Provide solutions for this incident:\n\n{json.dumps(incident_summary, indent=2)}",
            response_format={"type": "json_object"}
        )
        
        # If LLM failed, use fallback
        if "error" in result:
            print("[INFO] LLM unavailable, using intelligent rule-based solutions...")
            return self._generate_fallback_solutions(incident_summary)
        
        return result
