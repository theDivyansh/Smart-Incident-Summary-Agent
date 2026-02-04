# Smart Incident Summary Agent

AI-powered incident analysis with Slack notifications. Give it logs, get back summaries and solutions.

## Quick Start

```bash
cd ai_ops_assistant
python -m venv venv && venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# edit .env with your keys
python main.py
```

Open http://localhost:8000 in your browser.

## Environment Variables

Create a `.env` file:

```
python main.py
```

7. Access the application:

- Web Interface: http://localhost:8000
- API Documentation: http://localhost:8000/docs
- Health Check: http://localhost:8000/health

### Running in CLI Mode

To run the agent interactively from the command line:

```
python main.py cli
```

---

## Environment Variables

Create a `.env` file in the project root with the following variables:

```
# Hugging Face API Configuration
HUGGINGFACE_API_KEY=your_huggingface_api_key_here
HUGGINGFACE_MODEL=openai-community/gpt2

# Slack API Configuration (Optional)
SLACK_BOT_TOKEN=xoxb-your-slack-bot-token
SLACK_CHANNEL_ID=C0123456789
```

### Obtaining API Keys

Hugging Face: Create an account at huggingface.co, go to Settings > Access Tokens, and generate a new token.

Slack: Create an app at api.slack.com/apps, enable Bot Token Scopes (chat:write), install to workspace, and copy the Bot User OAuth Token.

---
 
### Agent Pipeline

```
User Request --> Planner Agent --> Executor Agent --> Verifier Agent --> Response
```

### Agents

**Planner Agent**

- Receives the user's natural language task and optional log data
- Analyzes the request to understand intent
- Generates a structured execution plan with ordered steps
- Identifies which tools are needed and their parameters
- Handles dependencies between steps

**Executor Agent**

- Takes the execution plan from the Planner
- Resolves parameter placeholders from previous step results
- Invokes the appropriate tools in sequence
- Implements retry logic with exponential backoff for failures
- Collects and aggregates results from all steps

**Verifier Agent**

- Validates the quality and completeness of execution results
- Checks for required fields in the incident summary
- Calculates completeness and quality scores
- Formats the final output for presentation
- Identifies any issues or missing elements


## Integrated APIs

The system integrates with the following external services:

### Hugging Face Inference API

- **Purpose**: Natural language processing for log analysis and solution generation
- **Model**: openai-community/gpt2 (configurable)
- **Features**: Text generation, structured output extraction
- **Fallback**: Rule-based analysis when API is unavailable
- **Documentation**: https://huggingface.co/docs/api-inference

### Slack Web API

- **Purpose**: Sending incident notifications to team channels
- **Methods Used**: chat.postMessage
- **Features**: Block Kit formatting, rich message layouts
- **Scopes Required**: chat:write
- **Documentation**: https://api.slack.com/methods

---

## Example Prompts

Here are example prompts you can use to test the system. Enter these in the Task Description field or send via the API.

### Example 1: Basic Log Analysis

Task: "Analyze these logs and identify the root cause"

Logs:

```
2024-01-15 10:23:45 ERROR [api-service] Connection timeout to database
2024-01-15 10:23:46 ERROR [api-service] Failed to process request: DBError
2024-01-15 10:23:50 ALERT [monitoring] Service health check failed
```

### Example 2: High CPU Incident

Task: "Summarize this CPU incident and suggest solutions"

Logs:

```
2024-01-15 14:00:00 WARN [worker-01] CPU usage at 85%
2024-01-15 14:05:00 ALERT [worker-01] CPU usage at 95%
2024-01-15 14:06:00 ERROR [worker-01] Request queue backing up
2024-01-15 14:07:00 CRITICAL [monitoring] Worker unresponsive
```

### Example 3: Memory Leak Detection

Task: "Analyze this memory issue and provide immediate actions"

Logs:

```
2024-01-15 08:00:00 INFO [app] Memory usage: 2GB
2024-01-15 12:00:00 WARN [app] Memory usage: 6GB
2024-01-15 14:00:00 ERROR [app] OutOfMemoryError in process 1234
2024-01-15 14:01:00 ALERT [app] Service restarted due to OOM
```

### Example 4: Network Connectivity Issues

Task: "Review these network errors and create an incident summary"

Logs:

```
2024-01-15 09:30:00 ERROR [gateway] Connection refused to upstream server
2024-01-15 09:30:05 ERROR [gateway] Retry 1/3 failed
2024-01-15 09:30:10 ERROR [gateway] Circuit breaker opened
2024-01-15 09:30:15 ALERT [monitoring] 50% of requests failing
```

### Example 5: Simple Text Analysis

Task: "Server is down and users cannot log in. What should we do?"

This example demonstrates that the system can work without detailed logs, using the task description alone to generate recommendations.

---

## Known Limitations

### Language Model Constraints

The system uses the free tier of Hugging Face Inference API with the GPT-2 model. This model has limited context understanding compared to larger models like GPT-4. Complex log analysis may produce generic or less accurate summaries. The system includes rule-based fallbacks to mitigate this limitation.

### Rate Limiting

Free tier API access is subject to rate limits. During high usage periods, requests may be throttled or fail. The system implements retry logic with exponential backoff, but sustained heavy usage may still encounter issues.

### Structured Output Parsing

GPT-2 does not reliably produce JSON output. The system attempts to extract JSON from responses, but may fall back to template-based responses when parsing fails. This is by design to ensure the system always returns usable results.

### Log Format Assumptions

The rule-based fallback analyzer looks for common keywords like "error", "critical", "timeout", and "cpu". Logs using non-standard terminology may not be categorized correctly. For best results, include standard severity indicators in your log data.

### No Persistent Storage

The system does not store incident history or analysis results. Each request is processed independently. If you need historical tracking, consider implementing a database layer or exporting results to external systems.

### Single Language Support

The system is designed for English language logs and prompts. Analysis of logs in other languages may produce unexpected results.

### Local Deployment Only

This implementation is intended for local development and testing. Production deployment would require additional security measures, proper secret management, and infrastructure considerations not covered in this setup.

## API Reference

### POST /analyze

Analyze incident logs and optionally send to Slack.

Request Body:

```json
{
  "task": "Analyze these logs",
  "logs": "Your log content here",
  "send_to_slack": true
}
```

Response:

```json
{
  "success": true,
  "summary": { ... },
  "solutions": { ... },
  "slack_sent": true,
  "verification": { ... },
  "errors": null
}
```

### POST /plan

Generate an execution plan without running it.

### GET /health

Returns service health status.

### GET /

Serves the web interface.
