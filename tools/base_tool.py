"""
Base Tool Interface for all tools in the system.
"""
from abc import ABC, abstractmethod
from typing import Any, Optional
from pydantic import BaseModel
from enum import Enum


class ToolStatus(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    PARTIAL = "partial"


class ToolResult(BaseModel):
    """Standardized result from tool execution."""
    status: ToolStatus
    data: Optional[Any] = None
    error: Optional[str] = None
    metadata: Optional[dict] = None
    
    def is_success(self) -> bool:
        return self.status == ToolStatus.SUCCESS
    
    def is_failure(self) -> bool:
        return self.status == ToolStatus.FAILURE


class BaseTool(ABC):
    """Abstract base class for all tools."""
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Unique identifier for the tool."""
        pass
    
    @property
    @abstractmethod
    def description(self) -> str:
        """Description of what the tool does."""
        pass
    
    @property
    @abstractmethod
    def required_params(self) -> list[str]:
        """List of required parameters for the tool."""
        pass
    
    @abstractmethod
    async def execute(self, **kwargs) -> ToolResult:
        """
        Execute the tool with given parameters.
        
        Args:
            **kwargs: Tool-specific parameters
            
        Returns:
            ToolResult with status, data, and optional error
        """
        pass
    
    def validate_params(self, **kwargs) -> Optional[str]:
        """
        Validate that all required parameters are provided.
        
        Returns:
            Error message if validation fails, None otherwise
        """
        missing = [p for p in self.required_params if p not in kwargs or kwargs[p] is None]
        if missing:
            return f"Missing required parameters: {', '.join(missing)}"
        return None
    
    def to_schema(self) -> dict:
        """Return tool schema for LLM function calling."""
        return {
            "name": self.name,
            "description": self.description,
            "required_params": self.required_params
        }
