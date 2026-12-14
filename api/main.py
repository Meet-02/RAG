
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from contextlib import asynccontextmanager
from dotenv import load_dotenv

from src.sim_search import RAGSearch

load_dotenv()

# Initialize RAG when the API starts
@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.rag_search = RAGSearch()
    yield

app = FastAPI(
    title="RAG-Chatbot",
    description="API for the RAG-based document chatbot",
    version="1.0.0",
    lifespan=lifespan
)

# Allow requests from your frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5500",
        "http://127.0.0.1:5500"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# Request format
class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=10)


# Response format
class ChatResponse(BaseModel):
    question: str
    answer: str


# Check whether API is running
@app.get("/")
def home():
    return {"message": "DocuMind AI API is running!"}


# Main chatbot endpoint
@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):

    try:
        rag_search = app.state.rag_search

        answer = rag_search.search_and_summarize(
            query=request.question,
            top_k=request.top_k
        )

        return {
            "question": request.question,
            "answer": answer
        }

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Failed to generate an answer. Check the backend logs."
        )
