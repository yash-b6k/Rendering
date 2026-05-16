from fastapi import FastAPI
from .catalog import load_catalog
from .models import ChatRequest, ChatResponse
from .recommender import generate_response

app = FastAPI(title="Conversational SHL Assessment Recommender", version="1.0.0")
CATALOG_INDEX = load_catalog()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    reply, recommendations, end = generate_response(CATALOG_INDEX, request.messages)
    return ChatResponse(reply=reply, recommendations=recommendations, end_of_conversation=end)
