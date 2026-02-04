"""
Smart Incident Summary Agent - Main Application
A multi-agent AI system for analyzing incidents and sending Slack notifications.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import asyncio
import json
from typing import Optional
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from rich.console import Console
from rich.panel import Panel
from rich.json import JSON as RichJSON

from agents import PlannerAgent, ExecutorAgent, VerifierAgent, AgentResult


# Rich console for CLI output
console = Console()


class IncidentRequest(BaseModel):
    """Request model for incident analysis."""
    task: str
    logs: Optional[str] = None
    send_to_slack: bool = True


class IncidentResponse(BaseModel):
    """Response model for incident analysis."""
    success: bool
    summary: Optional[dict] = None
    solutions: Optional[dict] = None
    slack_sent: bool = False
    verification: Optional[dict] = None
    errors: Optional[list] = None


class SmartIncidentAgent:
    """
    Main orchestrator for the Smart Incident Summary Agent.
    Coordinates Planner, Executor, and Verifier agents.
    """
    
    def __init__(self):
        self.planner = PlannerAgent()
        self.executor = ExecutorAgent()
        self.verifier = VerifierAgent()
    
    async def process_incident(
        self, 
        task: str, 
        logs: Optional[str] = None,
        send_to_slack: bool = True
    ) -> dict:
        """
        Process an incident through the full agent pipeline.
        
        Args:
            task: Natural language description of what to do
            logs: Optional incident logs to analyze
            send_to_slack: Whether to send results to Slack
            
        Returns:
            Complete analysis results
        """
        console.print(Panel("Starting Smart Incident Analysis", style="bold blue"))
        
        errors = []
        
        # Step 1: Planning
        console.print("\n[bold cyan]Phase 1: Planning[/bold cyan]")
        plan_result = await self.planner.execute({
            "task": task,
            "logs": logs
        })
        
        if plan_result.is_failure():
            errors.append(f"Planning failed: {plan_result.error}")
            return {
                "success": False,
                "errors": errors,
                "phase": "planning"
            }
        
        plan = plan_result.data.get("plan", {})
        console.print(f"[OK] Generated plan with {len(plan.get('steps', []))} steps")
        
        # Step 2: Execution
        console.print("\n[bold cyan]Phase 2: Execution[/bold cyan]")
        
        # Prepare context for executor
        execution_context = {
            "logs": logs,
            "send_to_slack": send_to_slack
        }
        
        exec_result = await self.executor.execute({
            "plan": plan,
            "context": execution_context
        })
        
        if exec_result.is_failure():
            errors.append(f"Execution failed: {exec_result.error}")
        
        # Step 3: Verification
        console.print("\n[bold cyan]Phase 3: Verification[/bold cyan]")
        verify_result = await self.verifier.execute({
            "execution_result": exec_result.data,
            "original_task": task
        })
        
        # Build final response
        final_summary = verify_result.data.get("final_summary", {}) if verify_result.data else {}
        verification_data = verify_result.data.get("verification", {}) if verify_result.data else {}
        
        success = verify_result.is_success() or (
            verify_result.status == "partial" and 
            verification_data.get("completeness_score", 0) >= 0.6
        )
        
        result = {
            "success": success,
            "summary": final_summary.get("incident_summary"),
            "solutions": final_summary.get("solutions"),
            "slack_sent": final_summary.get("slack_sent", False),
            "verification": {
                "is_valid": verification_data.get("is_valid"),
                "completeness_score": verification_data.get("completeness_score"),
                "quality_score": verification_data.get("quality_score"),
                "formatted_summary": verification_data.get("formatted_summary")
            },
            "errors": errors if errors else None
        }
        
        # Print summary
        self._print_summary(result)
        
        return result
    
    def _print_summary(self, result: dict):
        """Print a formatted summary to console."""
        console.print("\n" + "="*60)
        
        if result["success"]:
            console.print(Panel("[SUCCESS] Incident Analysis Complete", style="bold green"))
        else:
            console.print(Panel("[WARNING] Incident Analysis Completed with Issues", style="bold yellow"))
        
        if result.get("summary"):
            console.print("\n[bold]Incident Summary:[/bold]")
            console.print(RichJSON(json.dumps(result["summary"], indent=2)))
        
        if result.get("verification", {}).get("formatted_summary"):
            console.print(f"\n[bold]Executive Summary:[/bold]")
            console.print(result["verification"]["formatted_summary"])
        
        if result.get("slack_sent"):
            console.print("\n[green][OK] Notification sent to Slack[/green]")
        
        if result.get("errors"):
            console.print("\n[bold red]Errors:[/bold red]")
            for error in result["errors"]:
                console.print(f"  • {error}")


# FastAPI Application
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    console.print("[green]Smart Incident Summary Agent started[/green]")
    yield
    console.print("[yellow]Shutting down...[/yellow]")


app = FastAPI(
    title="Smart Incident Summary Agent",
    description="AI-powered incident analysis and Slack notification system",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
static_path = Path(__file__).parent / "static"
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

# Initialize the agent
agent = SmartIncidentAgent()


@app.get("/")
async def root():
    """Serve the frontend UI."""
    index_path = static_path / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {
        "status": "healthy",
        "service": "Smart Incident Summary Agent",
        "version": "1.0.0"
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "Smart Incident Summary Agent",
        "version": "1.0.0"
    }


@app.post("/analyze", response_model=IncidentResponse)
async def analyze_incident(request: IncidentRequest):
    """
    Analyze an incident and optionally send to Slack.
    
    - **task**: Natural language description of what to analyze
    - **logs**: Raw incident logs to analyze
    - **send_to_slack**: Whether to send results to Slack (default: true)
    """
    try:
        result = await agent.process_incident(
            task=request.task,
            logs=request.logs,
            send_to_slack=request.send_to_slack
        )
        return IncidentResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/plan")
async def generate_plan(request: IncidentRequest):
    """Generate an execution plan without executing it."""
    planner = PlannerAgent()
    result = await planner.execute({
        "task": request.task,
        "logs": request.logs
    })
    
    if result.is_failure():
        raise HTTPException(status_code=400, detail=result.error)
    
    return result.data


# CLI Interface
async def run_cli():
    """Run the agent in CLI mode."""
    console.print(Panel(
        "[bold blue]Smart Incident Summary Agent[/bold blue]\n"
        "AI-powered incident analysis and Slack notifications",
        title="Welcome"
    ))
    
    # Example logs for testing
    sample_logs = """
2024-01-15 10:23:45 ERROR [payment-service] Connection timeout to database cluster db-prod-01
2024-01-15 10:23:46 ERROR [payment-service] Failed to process payment for user_id=12345: DatabaseConnectionError
2024-01-15 10:23:47 WARN  [api-gateway] Increased latency detected on /api/payments endpoint (avg: 2500ms)
2024-01-15 10:23:48 ERROR [payment-service] Circuit breaker OPEN for database connections
2024-01-15 10:23:50 ERROR [payment-service] 150 failed transactions in the last 5 minutes
2024-01-15 10:23:52 ALERT [monitoring] Payment success rate dropped to 45% (threshold: 95%)
2024-01-15 10:23:55 ERROR [payment-service] Connection pool exhausted: 0/100 connections available
2024-01-15 10:24:00 INFO  [ops-alert] Paging on-call engineer: payment service degradation
    """
    
    console.print("\n[bold]Sample task:[/bold] Analyze these incident logs and send a summary to Slack")
    console.print("\n[bold]Sample logs loaded[/bold]")
    
    # Get user input or use defaults
    console.print("\nPress Enter to use sample data, or type your own task:")
    user_input = input("> ").strip()
    
    task = user_input if user_input else "Analyze these incident logs, summarize the issue, suggest solutions, and send to Slack"
    
    console.print("\nEnter logs (press Enter twice to finish, or Enter once to use sample):")
    logs_input = []
    while True:
        line = input()
        if line == "":
            break
        logs_input.append(line)
    
    logs = "\n".join(logs_input) if logs_input else sample_logs
    
    # Process the incident
    result = await agent.process_incident(
        task=task,
        logs=logs,
        send_to_slack=True
    )
    
    return result


def main():
    """Main entry point."""
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "cli":
        # Run in CLI mode
        asyncio.run(run_cli())
    else:
        # Run as API server
        import uvicorn
        console.print("[bold green]Starting API server...[/bold green]")
        console.print("API documentation available at: http://localhost:8000/docs")
        uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
