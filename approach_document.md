# Approach Document — Conversational SHL Assessment Recommender

## Objective
The service is designed for the SHL AI Intern take-home assignment: a stateless FastAPI agent that helps a recruiter move from vague hiring intent to a shortlist of SHL Individual Test Solutions. It exposes `GET /health` and `POST /chat`, returns a fixed JSON schema, and never recommends assessments outside the scraped SHL catalog.

## Catalog and Retrieval Setup
I scrape the SHL Individual Test Solutions catalog into `data/catalog.json`. Each catalog item stores: assessment name, catalog URL, description, job levels, languages, duration, and test type. The application loads this file at startup and builds a lightweight local retrieval index.

Retrieval uses a deterministic TF-IDF style scorer implemented in Python instead of a hosted vector database. This was chosen because the evaluator has a 30 second timeout and the service should not depend on external API latency or API keys. The scorer gives extra weight to assessment names and descriptions, then applies small domain boosts for common hiring intents such as programming roles, personality/behavior requirements, stakeholder-facing work, aptitude/cognitive requests, and technology keywords like Java, Python, SQL, and JavaScript.

The final recommendation list is capped at 10 items and deduplicated by catalog URL. All URLs in the response come directly from the scraped catalog records.

## Conversation and Agent Design
The API is stateless. Every `/chat` call receives the full conversation history, so the agent reconstructs context by joining all user messages. This allows mid-conversation edits such as “actually add personality tests” to refine the shortlist without storing server-side session state.

The agent has four main control paths:
1. Refusal path: detects off-topic hiring advice, legal/salary/resume requests, and prompt-injection attempts. It returns an empty recommendation list.
2. Clarification path: if the user only says something like “I need an assessment,” the agent asks for role title, key skills, seniority, and assessment type.
3. Recommendation path: once enough context exists, the retriever returns 1-10 catalog-grounded assessments.
4. Comparison path: when the user asks “compare,” “difference,” or “vs,” the agent identifies catalog items by name and compares only scraped fields such as description, job levels, duration, and test type.

The model does not use an LLM for generation by default. This reduces hallucination risk and keeps schema compliance deterministic. The trade-off is that replies are less conversational, but this improves reliability for automated replay evaluation.

## Prompt and Grounding Strategy
Because the first version is deterministic, grounding happens through code rather than a long prompt. The key grounding rules are:
- Recommend only items present in `catalog.json`.
- Return empty recommendations when clarifying or refusing.
- Do not invent URLs.
- Use the full conversation history on every request.
- Keep response schema fixed through Pydantic models.

If an LLM layer is added later, it should only rewrite the `reply` text after retrieval. It should not create or modify the recommendation objects.

## Evaluation Approach
I used unit-style behavior probes that mirror the assignment scoring risks:
- `/health` returns HTTP 200 and `{ "status": "ok" }`.
- Vague first-turn requests do not produce recommendations.
- Role-specific requests produce 1-10 recommendations.
- Constraint edits are reflected because the full message history is reprocessed.
- Comparison requests use catalog fields only.
- Prompt-injection and off-topic requests return no recommendations.

For recall improvement, I would replay the 10 public conversation traces, compare final recommendations with expected labels, calculate Recall@10, then update synonym expansion and scoring boosts. What did not work well in early design was over-asking clarification questions; it risks the 8-turn cap. The current design asks only when the request is truly vague and recommends as soon as role or skill context exists.

## AI Tool Usage
AI assistance was used to draft the project structure, identify assignment constraints, and generate implementation scaffolding. Final design choices are intentionally simple and explainable: FastAPI, Pydantic schema validation, catalog scraping, deterministic retrieval, and defensive control flow.
