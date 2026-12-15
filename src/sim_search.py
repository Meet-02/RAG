import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from src.vec_store import FaissVector, DEFAULT_STORE


class RAGSearch:
    def __init__(self, persist_dir: str = str(DEFAULT_STORE),
                 embedding_model: str = "all-MiniLM-L6-v2",
                 llm_model: str = "openai/gpt-oss-20b", max_tokens: int = 1200):
        load_dotenv()
        self.vectorstore = FaissVector(persist_dir=persist_dir,
                                       embedding_model=embedding_model)
        self.vectorstore.load()
        groq_api_key = os.getenv("GROQ_API_KEY")
        if not groq_api_key:
            raise ValueError("GROQ_API_KEY not found. Add it to the project-root .env file.")
        self.llm = ChatGroq(api_key=groq_api_key, model=llm_model,
                            temperature=0, max_tokens=max_tokens)
        print(f"[INFO] Groq LLM initialized: {llm_model}")

    def search_and_summarize(self, query: str, top_k: int = 5) -> str:
        if not query or not query.strip():
            raise ValueError("Query cannot be empty.")
        results = self.vectorstore.query(query, top_k=max(top_k,8))
        print("\n========== RETRIEVAL RESULTS ==========")
        print("Query:", query)

        for i, item in enumerate(results):
            print(f"\nResult {i + 1}")
            print("Similarity:", item["similarity"])
            print("Source:", item["metadata"].get("source"))
            print("Page Number:", item["metadata"].get("page_number"))
            print("Text:", item["metadata"].get("text", "")[:300])

        print("=======================================\n")
        context = "\n\n".join(
            item["metadata"].get("text", "")
            for item in results if item.get("metadata") and item["metadata"].get("text")
        )
        if not context.strip():
            return "Answer not found in uploaded documents."
        prompt = f"""You are a document-based question-answering assistant.
        Answer using ONLY the context below.

        Instructions:
        - Interpret technical terms and abbreviations using the surrounding document context.
        - Do not reject relevant information merely because the question is phrased briefly.
        - Consider all retrieved chunks together before deciding that information is unavailable.
        - Give a clear, detailed explanation appropriate to the question.
        - Use headings, steps, and bullet points where useful.
        - Include examples or code only if supported by the context.
        - Do not add outside knowledge or invent missing details.
        - If the context does not contain enough information, reply exactly:
        Answer not found in uploaded documents.

        Context:
        {context}

        Question:
        {query}

        Answer:
        """
        response = self.llm.invoke(prompt)
        return response.content
