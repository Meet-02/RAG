import os
from typing import Any
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import HumanMessage, AIMessage
from qdrant_client.models import Filter, FieldCondition, MatchText
from src.vec_store import FaissVector, DEFAULT_STORE


class RAGSearch:
    def __init__(
        self,
        persist_dir: str = str(DEFAULT_STORE),
        embedding_model: str = "all-MiniLM-L6-v2",
        llm_model: str = "openai/gpt-oss-20b",
        max_tokens: int = 1200,
    ):
        load_dotenv()
        self.vectorstore = FaissVector(
            persist_dir=persist_dir,
            embedding_model=embedding_model,
        )
        self.vectorstore.load()
        groq_api_key = os.getenv("GROQ_API_KEY")
        if not groq_api_key:
            raise ValueError("GROQ_API_KEY not found. Add it to the project-root .env file.")
        self.llm = ChatGroq(
            api_key=groq_api_key,
            model=llm_model,
            temperature=0,
            max_tokens=max_tokens,
        )
        print(f"[INFO] Groq LLM initialized: {llm_model}")

    def _rewrite_query(self, query: str, chat_history: list[dict[str, Any]]) -> str:
        """Turn ambiguous follow-ups like 'what are function' into 'What are functions in JavaScript?'."""
        if not chat_history:
            return query

        lc_history = []
        for msg in chat_history[-6:]:
            role = msg.get("role")
            content = msg.get("content", "")
            if role == "user":
                lc_history.append(HumanMessage(content=content))
            elif role == "assistant":
                lc_history.append(AIMessage(content=content))

        condense_prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                "Given the conversation history and the latest user question, rewrite the latest "
                "question into a clear, standalone search query that preserves the topic or programming "
                "language from the conversation (for example, Python vs JavaScript). "
                "Do NOT answer the question—return ONLY the rewritten search query.",
            ),
            ("placeholder", "{history}"),
            ("human", "{question}"),
        ])

        rewritten = (condense_prompt | self.llm).invoke({
            "history": lc_history,
            "question": query,
        }).content.strip()

        return rewritten or query

    def _detect_topic_filter(self, standalone_query: str, chat_history: list[dict[str, Any]]) -> Filter | None:
        """If the session is clearly about JavaScript or Python, restrict Qdrant search to that file."""
        combined_text = (
            standalone_query + " " + " ".join(m.get("content", "") for m in chat_history[-4:])
        ).lower()

        has_js = "javascript" in combined_text or "es6" in combined_text or "dom" in combined_text
        has_py = "python" in combined_text

        if has_js and not has_py:
            return Filter(
                must=[FieldCondition(key="document_title", match=MatchText(text="JavaScript"))]
            )
        if has_py and not has_js:
            return Filter(
                must=[FieldCondition(key="document_title", match=MatchText(text="python"))]
            )
        return None

    def search_and_summarize(
        self,
        query: str,
        top_k: int = 5,
        chat_history: list[dict[str, Any]] | None = None,
    ) -> tuple[str, list[dict[str, Any]]]:
        history = chat_history or []

        # 1. Rewrite follow-up query using session history before searching Qdrant
        standalone_query = self._rewrite_query(query, history)
        print(f"[DEBUG] Rewritten query: {standalone_query}")

        # 2. Detect active document topic filter and retrieve matching chunks
        topic_filter = self._detect_topic_filter(standalone_query, history)
        results = self.vectorstore.query(
            standalone_query,
            top_k=top_k,
            query_filter=topic_filter,
        )
        if not results:
            return "Answer not found in uploaded documents.", []

        context = "\n\n".join(
            f"[{item['metadata'].get('document_title', 'Document')} - Page {item['metadata'].get('page_number', 'N/A')}]\n"
            f"{item['metadata'].get('text', '')}"
            for item in results
        )

        # Build deduplicated source citations from retrieved chunks
        seen = set()
        sources: list[dict[str, Any]] = []
        for item in results:
            meta = item.get("metadata", {})
            title = meta.get("document_title", "Document")
            page = meta.get("page_number")
            key = (title, page)
            if key not in seen:
                seen.add(key)
                sources.append({
                    "document_title": title,
                    "page_number": page,
                    "similarity": round(float(item.get("similarity", 0.0)), 3),
                })

        # 3. Format recent turns so the final LLM response stays consistent with the session
        history_text = "\n".join(
            f"{msg['role'].capitalize()}: {msg['content']}"
            for msg in history[-6:]
        )

        prompt = (
            "You are a helpful document assistant. Answer the user's question using ONLY the provided "
            "document context and conversation history.\n\n"
            "Instructions:\n"
            "- Keep the answer strictly scoped to the language, subject, or topic established in the "
            "conversation history (e.g., if the user was discussing Python, answer only for Python).\n"
            "- Interpret technical terms and abbreviations using the surrounding document context.\n"
            "- Do not reject relevant information merely because the question is phrased briefly.\n"
            "- Consider all retrieved chunks together before deciding that information is unavailable.\n"
            "- Give a clear, detailed explanation appropriate to the question.\n"
            "- Use headings, steps, and bullet points where useful.\n"
            "- Include examples or code only if supported by the document context.\n"
            "- Do not add outside knowledge or invent missing details.\n"
            "- If the context does not contain enough information, reply exactly:\n"
            "Answer not found in uploaded documents.\n\n"
            f"Conversation History:\n{history_text or 'None'}\n\n"
            f"Document Context:\n{context}\n\n"
            f"User Question: {query}\n"
            "Answer:"
        )

        response = self.llm.invoke(prompt)
        answer = (response.content if hasattr(response, "content") else str(response)).strip()

        if answer == "Answer not found in uploaded documents.":
            sources = []

        return answer, sources