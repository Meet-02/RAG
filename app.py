import argparse
from src.data_ingestion import load_all_documents
from src.vec_store import FaissVector
from src.sim_search import RAGSearch

def main():
    parser = argparse.ArgumentParser(description="Document-based RAG chatbot")
    parser.add_argument("--rebuild", action="store_true", help="Reload files from data/ and rebuild the FAISS index.")
    args = parser.parse_args()

    if args.rebuild:
        documents = load_all_documents()
        FaissVector().build_documents(documents)

    rag_search = RAGSearch()
    print("\nChatbot is ready. Type 'exit' to stop.")
    while True:
        query = input("\nYou: ").strip()
        if query.lower() in {"exit", "quit"}:
            print("Chatbot: Goodbye!")
            break
        if not query:
            continue
        try:
            answer = rag_search.search_and_summarize(query, top_k=3)
            print(f"\nChatbot: {answer}")
        except Exception as exc:
            print(f"\nError: {exc}")

if __name__ == "__main__":
    main()