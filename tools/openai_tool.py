"""
OpenAI Tool for log summarization and solution generation.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
from typing import Optional
from tools.base_tool import BaseTool, ToolResult, ToolStatus
from llm.huggingface_client import HuggingFaceClient


class OpenAISummaryTool(BaseTool):
    """Tool for summarizing logs and generating solutions using HuggingFace."""
    
    def __init__(self):
        self._client: Optional[HuggingFaceClient] = None
    
    @property
    def name(self) -> str:
        return "openai_summary"
    
    @property
    def description(self) -> str:
        return "Summarize incident logs, extract key information, and suggest solutions using LLM"
    
    @property
    def required_params(self) -> list[str]:
        return ["logs"]
    
    def _get_client(self) -> HuggingFaceClient:
        """Lazy initialization of HuggingFace client."""
        if self._client is None:
            self._client = HuggingFaceClient()
        return self._client
    
    async def execute(self, **kwargs) -> ToolResult:
        """
        Execute log summarization and solution generation.
        
        Args:
            logs: Raw log data to analyze
            include_solutions: Whether to generate solutions (default: True)
            
        Returns:
            ToolResult with summary and solutions
        """
        validation_error = self.validate_params(**kwargs)
        if validation_error:
            return ToolResult(
                status=ToolStatus.FAILURE,
                error=validation_error
            )
        
        logs = kwargs.get("logs")
        include_solutions = kwargs.get("include_solutions", True)
        
        try:
            client = self._get_client()
            
            # Run summarization in thread pool (OpenAI client is sync)
            loop = asyncio.get_event_loop()
            summary = await loop.run_in_executor(
                None,
                client.summarize_logs,
                logs
            )
            
            if "error" in summary:
                return ToolResult(
                    status=ToolStatus.FAILURE,
                    error=summary.get("error"),
                    data={"raw": summary.get("raw")}
                )
            
            result_data = {"summary": summary}
            
            # Generate solutions if requested
            if include_solutions:
                solutions = await loop.run_in_executor(
                    None,
                    client.suggest_solutions,
                    summary
                )
                
                if "error" not in solutions:
                    result_data["solutions"] = solutions
                else:
                    # Partial success - we have summary but solutions failed
                    return ToolResult(
                        status=ToolStatus.PARTIAL,
                        data=result_data,
                        error=f"Solutions generation failed: {solutions.get('error')}",
                        metadata={"summary_success": True, "solutions_success": False}
                    )
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data=result_data,
                metadata={
                    "model": client.model,
                    "summary_success": True,
                    "solutions_success": include_solutions
                }
            )
            
        except ValueError as e:
            return ToolResult(
                status=ToolStatus.FAILURE,
                error=f"Configuration error: {str(e)}"
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.FAILURE,
                error=f"OpenAI tool execution failed: {str(e)}"
            )
    
    async def summarize_only(self, logs: str) -> ToolResult:
        """Convenience method for summarization without solutions."""
        return await self.execute(logs=logs, include_solutions=False)
    
    async def full_analysis(self, logs: str) -> ToolResult:
        """Convenience method for full analysis with solutions."""
        return await self.execute(logs=logs, include_solutions=True)
