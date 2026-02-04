"""
Executor Agent - Executes planned steps by calling appropriate tools.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
import re
from typing import Any, Optional
from agents.base_agent import BaseAgent, AgentResult, AgentStatus
from tools import OpenAISummaryTool, SlackNotificationTool, ToolResult


class ExecutorAgent(BaseAgent):
    """
    Executor Agent that runs through execution plans step by step.
    Handles tool invocation, parameter resolution, and result collection.
    """
    
    def __init__(self):
        self._tools = {
            "openai_summary": OpenAISummaryTool(),
            "slack_notification": SlackNotificationTool()
        }
        self._step_results: dict[int, Any] = {}
        self._max_retries = 3
    
    @property
    def name(self) -> str:
        return "ExecutorAgent"
    
    @property
    def description(self) -> str:
        return "Executes planned steps by invoking tools and managing results"
    
    def _resolve_parameter(self, value: Any, step_results: dict[int, Any]) -> Any:
        """
        Resolve parameter placeholders like {step_1_result}.
        
        Args:
            value: Parameter value that may contain placeholders
            step_results: Results from previous steps
            
        Returns:
            Resolved parameter value
        """
        if not isinstance(value, str):
            return value
        
        # Find all {step_X_result} patterns
        pattern = r'\{step_(\d+)_result\}'
        matches = re.findall(pattern, value)
        
        if not matches:
            return value
        
        # If the entire value is a placeholder, return the actual result
        if re.fullmatch(pattern, value):
            step_id = int(matches[0])
            return step_results.get(step_id)
        
        # Otherwise, do string replacement
        result = value
        for step_id_str in matches:
            step_id = int(step_id_str)
            if step_id in step_results:
                replacement = str(step_results[step_id])
                result = result.replace(f"{{step_{step_id}_result}}", replacement)
        
        return result
    
    def _resolve_parameters(self, parameters: dict, step_results: dict[int, Any]) -> dict:
        """Resolve all parameters in a step."""
        resolved = {}
        for key, value in parameters.items():
            if isinstance(value, dict):
                resolved[key] = self._resolve_parameters(value, step_results)
            elif isinstance(value, list):
                resolved[key] = [self._resolve_parameter(v, step_results) for v in value]
            else:
                resolved[key] = self._resolve_parameter(value, step_results)
        return resolved
    
    async def _execute_step(
        self, 
        step: dict, 
        step_results: dict[int, Any],
        context: Optional[dict] = None
    ) -> ToolResult:
        """
        Execute a single step in the plan.
        
        Args:
            step: Step definition from the plan
            step_results: Results from previous steps
            context: Additional context (e.g., original logs)
            
        Returns:
            ToolResult from the tool execution
        """
        tool_name = step.get("tool")
        parameters = step.get("parameters", {})
        step_id = step.get("step_id")
        
        self.log(f"Executing step {step_id}: {step.get('action')}", "info")
        
        # Check if tool exists
        if tool_name not in self._tools:
            return ToolResult(
                status="failure",
                error=f"Unknown tool: {tool_name}"
            )
        
        tool = self._tools[tool_name]
        
        # Resolve parameter placeholders
        resolved_params = self._resolve_parameters(parameters, step_results)
        
        # Inject context if needed
        if context:
            if tool_name == "openai_summary" and "logs" not in resolved_params:
                resolved_params["logs"] = context.get("logs", "")
        
        # Execute with retry logic
        last_error = None
        for attempt in range(self._max_retries):
            try:
                result = await tool.execute(**resolved_params)
                
                if result.is_success():
                    self.log(f"Step {step_id} completed successfully", "success")
                    return result
                elif result.status == "partial":
                    self.log(f"Step {step_id} partially completed", "warning")
                    return result
                else:
                    last_error = result.error
                    self.log(f"Step {step_id} attempt {attempt + 1} failed: {last_error}", "warning")
                    
            except Exception as e:
                last_error = str(e)
                self.log(f"Step {step_id} attempt {attempt + 1} exception: {last_error}", "error")
            
            # Wait before retry (exponential backoff)
            if attempt < self._max_retries - 1:
                await asyncio.sleep(2 ** attempt)
        
        return ToolResult(
            status="failure",
            error=f"Step failed after {self._max_retries} attempts: {last_error}"
        )
    
    async def execute(self, input_data: Any) -> AgentResult:
        """
        Execute a complete execution plan.
        
        Args:
            input_data: Dict containing 'plan' and optional 'context'
            
        Returns:
            AgentResult with all step results
        """
        self.log("Starting plan execution", "info")
        
        if not isinstance(input_data, dict):
            return AgentResult(
                status=AgentStatus.FAILURE,
                error="Invalid input. Expected dict with 'plan' key."
            )
        
        plan = input_data.get("plan")
        context = input_data.get("context", {})
        
        if not plan:
            return AgentResult(
                status=AgentStatus.FAILURE,
                error="No plan provided in input"
            )
        
        steps = plan.get("steps", [])
        if not steps:
            return AgentResult(
                status=AgentStatus.FAILURE,
                error="Plan contains no steps"
            )
        
        # Sort steps by dependencies
        steps_sorted = sorted(steps, key=lambda s: s.get("step_id", 0))
        
        step_results: dict[int, Any] = {}
        execution_log: list[dict] = []
        failed_steps: list[int] = []
        
        for step in steps_sorted:
            step_id = step.get("step_id")
            
            # Check dependencies
            depends_on = step.get("depends_on") or []
            unmet_deps = [dep for dep in depends_on if dep in failed_steps]
            
            if unmet_deps:
                self.log(f"Skipping step {step_id} due to failed dependencies: {unmet_deps}", "warning")
                failed_steps.append(step_id)
                execution_log.append({
                    "step_id": step_id,
                    "status": "skipped",
                    "reason": f"Dependencies failed: {unmet_deps}"
                })
                continue
            
            # Execute the step
            result = await self._execute_step(step, step_results, context)
            
            # Store result
            if result.is_success() or result.status == "partial":
                step_results[step_id] = result.data
            else:
                failed_steps.append(step_id)
            
            execution_log.append({
                "step_id": step_id,
                "tool": step.get("tool"),
                "status": result.status,
                "error": result.error,
                "has_data": result.data is not None
            })
        
        # Determine overall status
        if not failed_steps:
            overall_status = AgentStatus.SUCCESS
        elif len(failed_steps) == len(steps):
            overall_status = AgentStatus.FAILURE
        else:
            overall_status = AgentStatus.PARTIAL
        
        self.log(
            f"Execution complete: {len(steps) - len(failed_steps)}/{len(steps)} steps succeeded",
            "success" if overall_status == AgentStatus.SUCCESS else "warning"
        )
        
        return AgentResult(
            status=overall_status,
            data={
                "step_results": step_results,
                "execution_log": execution_log,
                "final_result": step_results.get(max(step_results.keys())) if step_results else None
            },
            error=f"Failed steps: {failed_steps}" if failed_steps else None,
            metadata={
                "total_steps": len(steps),
                "successful_steps": len(steps) - len(failed_steps),
                "failed_steps": failed_steps
            }
        )
    
    async def execute_single_tool(self, tool_name: str, **kwargs) -> ToolResult:
        """Convenience method to execute a single tool directly."""
        if tool_name not in self._tools:
            return ToolResult(
                status="failure",
                error=f"Unknown tool: {tool_name}"
            )
        return await self._tools[tool_name].execute(**kwargs)
