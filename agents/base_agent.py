"""
Base Agent Interface for all agents in the system.
"""
from abc import ABC, abstractmethod
from typing import Any, Optional
from pydantic import BaseModel
from enum import Enum


class AgentStatus(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    PARTIAL = "partial"
    PENDING = "pending"


class AgentResult(BaseModel):
    """Standardized result from agent execution."""
    status: AgentStatus
    data: Optional[Any] = None
    error: Optional[str] = None
    metadata: Optional[dict] = None
    
    def is_success(self) -> bool:
        return self.status == AgentStatus.SUCCESS
    
    def is_failure(self) -> bool:
        return self.status == AgentStatus.FAILURE


class BaseAgent(ABC):
    """Abstract base class for all agents."""
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Unique identifier for the agent."""
        pass
    
    @property
    @abstractmethod
    def description(self) -> str:
        """Description of what the agent does."""
        pass
    
    @abstractmethod
    async def execute(self, input_data: Any) -> AgentResult:
        """
        Execute the agent's primary function.
        
        Args:
            input_data: Input data for the agent to process
            
        Returns:
            AgentResult with status, data, and optional error
        """
        pass
    
    def log(self, message: str, level: str = "info"):
        """Simple logging helper."""
        prefix = {
            "info": "[INFO]",
            "success": "[OK]",
            "warning": "[WARN]",
            "error": "[ERROR]"
        }.get(level, "*")
        print(f"[{self.name}] {prefix} {message}")
