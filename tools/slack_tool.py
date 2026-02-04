"""
Slack Tool for sending incident notifications.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
from typing import Optional, Any
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from dotenv import load_dotenv

from tools.base_tool import BaseTool, ToolResult, ToolStatus

load_dotenv()


class SlackNotificationTool(BaseTool):
    """Tool for sending formatted incident summaries to Slack."""
    
    def __init__(self):
        self._client: Optional[WebClient] = None
        self._default_channel: Optional[str] = None
    
    @property
    def name(self) -> str:
        return "slack_notification"
    
    @property
    def description(self) -> str:
        return "Send formatted incident summaries and alerts to a Slack channel"
    
    @property
    def required_params(self) -> list[str]:
        return ["message"]
    
    def _get_client(self) -> WebClient:
        """Lazy initialization of Slack client."""
        if self._client is None:
            token = os.getenv("SLACK_BOT_TOKEN")
            if not token:
                raise ValueError("SLACK_BOT_TOKEN environment variable is required")
            self._client = WebClient(token=token)
            self._default_channel = os.getenv("SLACK_CHANNEL_ID")
        return self._client
    
    def _format_incident_blocks(self, incident_data: dict) -> list[dict]:
        """
        Format incident data into Slack Block Kit format.
        
        Args:
            incident_data: Structured incident summary and solutions
            
        Returns:
            List of Slack blocks
        """
        blocks = []
        
        summary = incident_data.get("summary", {})
        solutions = incident_data.get("solutions", {})
        
        # Header
        severity = summary.get("severity", "unknown").upper()
        severity_emoji = {
            "CRITICAL": "[CRITICAL]",
            "HIGH": "[HIGH]",
            "MEDIUM": "[MEDIUM]",
            "LOW": "[LOW]"
        }.get(severity, "[UNKNOWN]")
        
        blocks.append({
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"{severity_emoji} Incident Alert - {severity} Severity",
                "emoji": True
            }
        })
        
        blocks.append({"type": "divider"})
        
        # Summary Section
        if summary.get("summary"):
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Summary:*\n{summary.get('summary')}"
                }
            })
        
        # Affected Services
        affected_services = summary.get("affected_services", [])
        if affected_services:
            services_text = ", ".join(f"`{s}`" for s in affected_services)
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Affected Services:* {services_text}"
                }
            })
        
        # Root Cause
        if summary.get("root_cause"):
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Root Cause:*\n{summary.get('root_cause')}"
                }
            })
        
        # Metrics
        metrics = summary.get("metrics", {})
        if metrics:
            metrics_text = []
            if metrics.get("error_count"):
                metrics_text.append(f"• Error Count: `{metrics['error_count']}`")
            if metrics.get("affected_users"):
                metrics_text.append(f"• Affected Users: `{metrics['affected_users']}`")
            if metrics.get("duration"):
                metrics_text.append(f"• Duration: `{metrics['duration']}`")
            
            if metrics_text:
                blocks.append({
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*Metrics:*\n" + "\n".join(metrics_text)
                    }
                })
        
        blocks.append({"type": "divider"})
        
        # Immediate Actions
        immediate_actions = solutions.get("immediate_actions", [])
        if immediate_actions:
            actions_text = []
            for action in immediate_actions[:5]:  # Limit to 5 actions
                priority = action.get("priority", "-")
                action_desc = action.get("action", "")
                actions_text.append(f"{priority}. {action_desc}")
            
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Immediate Actions:*\n" + "\n".join(actions_text)
                }
            })
        
        # Resolution Time Estimate
        if solutions.get("estimated_resolution_time"):
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Estimated Resolution Time:* {solutions.get('estimated_resolution_time')}"
                }
            })
        
        # Escalation Notice
        if solutions.get("escalation_needed"):
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "[ALERT] *Escalation Required* - Please notify on-call lead immediately."
                }
            })
        
        # Footer with timestamp
        blocks.append({
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": "Generated by Smart Incident Summary Agent"
                }
            ]
        })
        
        return blocks
    
    async def execute(self, **kwargs) -> ToolResult:
        """
        Send a message to Slack.
        
        Args:
            message: Plain text message OR structured incident data
            channel: Slack channel ID (optional, uses default from env)
            format_as_incident: Whether to format as incident blocks (default: True if message is dict)
            
        Returns:
            ToolResult with send status
        """
        validation_error = self.validate_params(**kwargs)
        if validation_error:
            return ToolResult(
                status=ToolStatus.FAILURE,
                error=validation_error
            )
        
        message = kwargs.get("message")
        channel = kwargs.get("channel")
        format_as_incident = kwargs.get("format_as_incident")
        
        try:
            client = self._get_client()
            target_channel = channel or self._default_channel
            
            if not target_channel:
                return ToolResult(
                    status=ToolStatus.FAILURE,
                    error="No Slack channel specified. Set SLACK_CHANNEL_ID or provide channel parameter."
                )
            
            # Determine if we should format as incident blocks
            if format_as_incident is None:
                format_as_incident = isinstance(message, dict)
            
            # Run Slack API call in thread pool
            loop = asyncio.get_event_loop()
            
            if format_as_incident and isinstance(message, dict):
                blocks = self._format_incident_blocks(message)
                fallback_text = message.get("summary", {}).get("summary", "Incident Alert")
                
                response = await loop.run_in_executor(
                    None,
                    lambda: client.chat_postMessage(
                        channel=target_channel,
                        text=fallback_text,
                        blocks=blocks
                    )
                )
            else:
                # Plain text message
                text = message if isinstance(message, str) else str(message)
                response = await loop.run_in_executor(
                    None,
                    lambda: client.chat_postMessage(
                        channel=target_channel,
                        text=text
                    )
                )
            
            return ToolResult(
                status=ToolStatus.SUCCESS,
                data={
                    "channel": response["channel"],
                    "timestamp": response["ts"],
                    "message_sent": True
                },
                metadata={
                    "formatted_as_incident": format_as_incident
                }
            )
            
        except SlackApiError as e:
            error_msg = e.response.get("error", str(e))
            return ToolResult(
                status=ToolStatus.FAILURE,
                error=f"Slack API error: {error_msg}",
                metadata={"slack_error_code": error_msg}
            )
        except ValueError as e:
            return ToolResult(
                status=ToolStatus.FAILURE,
                error=f"Configuration error: {str(e)}"
            )
        except Exception as e:
            return ToolResult(
                status=ToolStatus.FAILURE,
                error=f"Slack tool execution failed: {str(e)}"
            )
    
    async def send_incident_alert(self, incident_data: dict, channel: Optional[str] = None) -> ToolResult:
        """Convenience method for sending formatted incident alerts."""
        return await self.execute(
            message=incident_data,
            channel=channel,
            format_as_incident=True
        )
    
    async def send_simple_message(self, text: str, channel: Optional[str] = None) -> ToolResult:
        """Convenience method for sending plain text messages."""
        return await self.execute(
            message=text,
            channel=channel,
            format_as_incident=False
        )
