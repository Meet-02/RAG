import os
import secrets
import shutil
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, List, Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from langchain_community.document_loaders import Docx2txtLoader, PyPDFLoader
from pydantic import BaseModel, Field

from api.auth_db import (
    authenticate_user,
    clear_user_conversations,
    create_token,
    create_user,
    decode_token,
    delete_user_conversation,
    get_recent_history,
    get_user_conversations,
    init_db,
    rename_user_conversation,
    save_chat_turn,
)
from src.data_ingestion import DATA_PATH
from src.sim_search import RAGSearch

load_dotenv()
ADMIN_SECRET_KEY = os.getenv("ADMIN_SECRET_KEY") or "change-this-admin-key"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    app.state.rag_search = RAGSearch()
    app.state.vector_store = app.state.rag_search.vectorstore
    yield


app = FastAPI(
    title="RAG-Chatbot",
    description="API for the RAG-based document chatbot",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Admin-Key", "Authorization"],
)


# --- Auth Models & Dependency ---
class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)
    conversation_id: str | None = None
    history: List[ChatMessage] = Field(default_factory=list, max_length=20)


class ChatResponse(BaseModel):
    conversation_id: str
    question: str
    answer: str
    sources: List[dict[str, Any]] = Field(default_factory=list)


def get_current_user(authorization: Annotated[str | None, Header()] = None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated")
    token = authorization.removeprefix("Bearer ").strip()
    payload = decode_token(token)
    if not payload or "sub" not in payload:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    return {"id": payload["sub"], "email": payload.get("email", "")}


@app.get("/")
def home():
    return {"message": "DocuMind AI API is running!"}


# --- Signup & Login Endpoints ---
@app.post("/auth/signup")
def signup(request: SignupRequest):
    try:
        user = create_user(request.name, request.email, request.password)
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")
    token = create_token(user["id"], user["email"])
    return {"token": token, "user": user}


@app.post("/auth/login")
def login(request: LoginRequest):
    user = authenticate_user(request.email, request.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = create_token(user["id"], user["email"])
    return {"token": token, "user": user}


# --- User-Scoped Conversations Endpoints ---
@app.get("/conversations")
def list_user_conversations(current_user: Annotated[dict, Depends(get_current_user)]):
    return {"conversations": get_user_conversations(current_user["id"])}


@app.patch("/conversations/{conversation_id}")
def rename_conversation(
    conversation_id: str,
    request: RenameRequest,
    current_user: Annotated[dict, Depends(get_current_user)],
):
    if not rename_user_conversation(current_user["id"], conversation_id, request.title):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"status": "renamed"}


@app.delete("/conversations/{conversation_id}")
def remove_conversation(
    conversation_id: str,
    current_user: Annotated[dict, Depends(get_current_user)],
):
    if not delete_user_conversation(current_user["id"], conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"status": "deleted"}


@app.delete("/conversations")
def remove_all_conversations(current_user: Annotated[dict, Depends(get_current_user)]):
    clear_user_conversations(current_user["id"])
    return {"status": "cleared"}


# --- Admin Document Management ---
def verify_admin(x_admin_key: Annotated[str | None, Header()] = None):
    if not x_admin_key or not secrets.compare_digest(x_admin_key, ADMIN_SECRET_KEY):
        raise HTTPException(status_code=403, detail="Invalid admin key")


@app.get("/admin/documents", dependencies=[Depends(verify_admin)])
def list_documents():
    DATA_PATH.mkdir(parents=True, exist_ok=True)
    return {
        "documents": sorted(
            path.name
            for path in DATA_PATH.iterdir()
            if path.is_file() and path.suffix.lower() in {".pdf", ".docx"}
        )
    }


@app.post("/admin/documents", dependencies=[Depends(verify_admin)])
def upload_document(file: UploadFile = File(...)):
    filename = Path(file.filename or "").name
    suffix = Path(filename).suffix.lower()
    if not filename or suffix not in {".pdf", ".docx"}:
        raise HTTPException(status_code=400, detail="Only .pdf and .docx files are supported")
    DATA_PATH.mkdir(parents=True, exist_ok=True)
    destination = DATA_PATH / filename
    try:
        with destination.open("wb") as output:
            shutil.copyfileobj(file.file, output)
        store = app.state.vector_store
        store.delete_document(filename)
        loader = PyPDFLoader if suffix == ".pdf" else Docx2txtLoader
        documents = loader(str(destination)).load()
        chunks_added = store.index_documents(documents)
        return {"status": "indexed", "filename": filename, "chunks_added": chunks_added}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to index {filename}: {exc}") from exc


@app.delete("/admin/documents/{filename}", dependencies=[Depends(verify_admin)])
def delete_document(filename: str):
    safe_filename = Path(filename).name
    if not safe_filename or safe_filename != filename or Path(safe_filename).suffix.lower() not in {".pdf", ".docx"}:
        raise HTTPException(status_code=400, detail="Invalid document filename")
    path = DATA_PATH / safe_filename
    if path.exists() and path.is_file():
        path.unlink()
    app.state.vector_store.delete_document(safe_filename)
    return {"status": "deleted", "filename": safe_filename}


# --- User-Scoped Chat Endpoint ---
@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest, current_user: Annotated[dict, Depends(get_current_user)]):
    try:
        rag_search = app.state.rag_search
        user_id = current_user["id"]

        # Load server-side history if conversation exists, otherwise use request history
        history_dicts = (
            get_recent_history(user_id, request.conversation_id)
            if request.conversation_id
            else [msg.model_dump() for msg in request.history]
        )

        answer, sources = rag_search.search_and_summarize(
            query=request.question,
            top_k=request.top_k,
            chat_history=history_dicts,
        )

        title = request.question.strip()[:42]
        saved_conv_id = save_chat_turn(
            user_id=user_id,
            conversation_id=request.conversation_id,
            title=title,
            user_msg=request.question,
            assistant_msg=answer,
            sources=sources,
        )

        return {
            "conversation_id": saved_conv_id,
            "question": request.question,
            "answer": answer,
            "sources": sources,
        }

    except Exception as exc:
        print(f"Chat error: {exc}")
        raise HTTPException(
            status_code=500,
            detail="Failed to generate an answer. Check the backend logs.",
        )