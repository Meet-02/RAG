# import os
# import pickle
# import uuid
# from pathlib import Path
# from typing import List, Any
# import faiss
# import numpy as np
# from src.embeddings import Split_embedding
# from src.data_ingestion import load_all_documents, PROJECT_ROOT

# DEFAULT_STORE = PROJECT_ROOT / "faiss_store"


# class FaissVector(Split_embedding):
#     def __init__(self, persist_dir: str = str(DEFAULT_STORE),
#                  embedding_model: str = "all-MiniLM-L6-v2",
#                  chunk_size: int = 500, chunk_overlap: int = 200):
#         super().__init__(chunk_size=chunk_size, chunk_overlap=chunk_overlap, model=embedding_model)
#         self.persist_dir = Path(persist_dir)
#         self.index = None
#         self.metadata = []
#         self.persist_dir.mkdir(parents=True, exist_ok=True)

#     def build_documents(self, documents: List[Any]) -> None:
#         if not documents:
#             raise ValueError("No documents were supplied to build the vector store.")
#         print(f"Building vector store from {len(documents)} documents.")
#         chunks = self.chunking(documents)
#         vectors = self.embedding(chunks)
#         metadatas = []
#         for chunk in chunks:
#             source = chunk.metadata.get("source")
#             metadatas.append({
#                 "document_title": os.path.basename(source) if source else None,
#                 "source": source,
#                 "source_url": chunk.metadata.get("source_url"),
#                 "page_number": chunk.metadata.get("page"),
#                 "section_heading": chunk.metadata.get("section_heading"),
#                 "chunk_id": str(uuid.uuid4()),
#                 "text": chunk.page_content,
#                 "document_version": chunk.metadata.get("document_version", "1.0"),
#                 "creation_date": chunk.metadata.get("creation_date"),
#                 "update_date": chunk.metadata.get("update_date"),
#                 "department": chunk.metadata.get("department"),
#                 "product": chunk.metadata.get("product"),
#                 "topic": chunk.metadata.get("topic"),
#                 "access_control": chunk.metadata.get("access_control"),
#                 "original_metadata": chunk.metadata,
#             })
#         # Rebuild from scratch rather than appending duplicate vectors.
#         self.index = None
#         self.metadata = []
#         self.add_embeddings(vectors, metadatas)
#         self.save()
#         print(f"Vector store built and saved to {self.persist_dir}.")

#     def add_embeddings(self, embeddings: np.ndarray, metadatas: List[Any]) -> None:
#         if embeddings.ndim != 2 or embeddings.shape[0] == 0:
#             raise ValueError("Embeddings must be a non-empty 2D array.")
#         if len(metadatas) != embeddings.shape[0]:
#             raise ValueError("Number of metadata entries must match vectors.")
#         vectors = np.asarray(embeddings, dtype=np.float32).copy()
#         faiss.normalize_L2(vectors)
#         if self.index is None:
#             self.index = faiss.IndexFlatIP(vectors.shape[1])
#         elif self.index.d != vectors.shape[1]:
#             raise ValueError("Embedding dimension does not match FAISS index.")
#         self.index.add(np.ascontiguousarray(vectors))
#         self.metadata.extend(metadatas)
#         print(f"Added {vectors.shape[0]} vectors to FAISS index.")

#     def save(self) -> None:
#         if self.index is None:
#             raise ValueError("No FAISS index available to save.")
#         self.persist_dir.mkdir(parents=True, exist_ok=True)
#         faiss.write_index(self.index, str(self.persist_dir / "faiss.index"))
#         with open(self.persist_dir / "metadata.pkl", "wb") as file:
#             pickle.dump(self.metadata, file)
#         print(f"Saved FAISS index and metadata to {self.persist_dir}")

#     def load(self) -> None:
#         index_path = self.persist_dir / "faiss.index"
#         metadata_path = self.persist_dir / "metadata.pkl"
#         if not index_path.exists() or not metadata_path.exists():
#             raise FileNotFoundError(f"FAISS files not found in {self.persist_dir}. Run `python app.py --rebuild` first.")
#         self.index = faiss.read_index(str(index_path))
#         with open(metadata_path, "rb") as file:
#             self.metadata = pickle.load(file)
#         if self.index.ntotal != len(self.metadata):
#             raise ValueError("FAISS index and metadata count do not match.")
#         print(f"Loaded FAISS index with {self.index.ntotal} vectors.")

#     def query(self, query_text: str, top_k: int = 2):
#         if not query_text or not query_text.strip():
#             raise ValueError("query_text cannot be empty.")
#         query_vector = self.model.encode([query_text], convert_to_numpy=True,
#                                          normalize_embeddings=True).astype(np.float32)
#         return self.search(query_vector, top_k=top_k)

#     def search(self, query_embedding: np.ndarray, top_k: int = 2):
#         if self.index is None:
#             raise ValueError("FAISS index is not loaded or built.")
#         if top_k <= 0:
#             raise ValueError("top_k must be greater than zero.")
#         query_embedding = np.asarray(query_embedding, dtype=np.float32)
#         if query_embedding.ndim == 1:
#             query_embedding = query_embedding.reshape(1, -1)
#         if query_embedding.ndim != 2 or query_embedding.shape[1] != self.index.d:
#             raise ValueError("Query embedding shape does not match FAISS index.")
#         faiss.normalize_L2(query_embedding)
#         k = min(top_k, self.index.ntotal)
#         distances, indices = self.index.search(np.ascontiguousarray(query_embedding), k)
#         results = []
#         for idx, score in zip(indices[0], distances[0]):
#             if idx >= 0:
#                 results.append({"index": int(idx), "similarity": float(score),
#                                 "metadata": self.metadata[idx]})
#         return results


# if __name__ == "__main__":
#     docs = load_all_documents()
#     FaissVector().build_documents(docs)

import os
import uuid
from pathlib import Path
from typing import List, Any
import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue,
)
from src.embeddings import Split_embedding
from src.data_ingestion import load_all_documents, PROJECT_ROOT

DEFAULT_STORE = PROJECT_ROOT / "qdrant_store"
COLLECTION_NAME = "rag_documents"


class FaissVector(Split_embedding):
    """Drop-in Qdrant replacement preserving the existing interface across app.py, api/main.py, and sim_search.py."""

    def __init__(
        self,
        persist_dir: str = str(DEFAULT_STORE),
        embedding_model: str = "all-MiniLM-L6-v2",
        chunk_size: int = 500,
        chunk_overlap: int = 200,
        collection_name: str = COLLECTION_NAME,
    ):
        super().__init__(chunk_size=chunk_size, chunk_overlap=chunk_overlap, model=embedding_model)
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name
        # Local persistent disk storage (swap to url="http://localhost:6333" if using Docker later)
        self.client = QdrantClient(path=str(self.persist_dir))

    def _build_metadatas(self, chunks: List[Any]) -> List[dict]:
        metadatas = []
        for chunk in chunks:
            source = chunk.metadata.get("source")
            metadatas.append({
                "document_title": os.path.basename(source) if source else None,
                "source": source,
                "source_url": chunk.metadata.get("source_url"),
                "page_number": chunk.metadata.get("page"),
                "section_heading": chunk.metadata.get("section_heading"),
                "chunk_id": str(uuid.uuid4()),
                "text": chunk.page_content,
                "document_version": chunk.metadata.get("document_version", "1.0"),
                "creation_date": chunk.metadata.get("creation_date"),
                "update_date": chunk.metadata.get("update_date"),
                "department": chunk.metadata.get("department"),
                "product": chunk.metadata.get("product"),
                "topic": chunk.metadata.get("topic"),
                "access_control": chunk.metadata.get("access_control"),
                "original_metadata": chunk.metadata,
            })
        return metadatas

    def build_documents(self, documents: List[Any]) -> None:
        if not documents:
            raise ValueError("No documents were supplied to build the vector store.")
        print(f"Building Qdrant vector store from {len(documents)} documents.")
        chunks = self.chunking(documents)
        vectors = self.embedding(chunks)

        # Recreate collection from scratch so rebuilds do not duplicate chunks
        if self.client.collection_exists(self.collection_name):
            self.client.delete_collection(self.collection_name)

        self.client.create_collection(
            collection_name=self.collection_name,
            vectors_config=VectorParams(size=vectors.shape[1], distance=Distance.COSINE),
        )

        metadatas = self._build_metadatas(chunks)
        self.add_embeddings(vectors, metadatas)
        print(f"Qdrant collection '{self.collection_name}' built and persisted to {self.persist_dir}.")

    def index_documents(self, documents: List[Any]) -> int:
        """Chunk and index one document set without replacing other documents."""
        if not documents:
            raise ValueError("No documents were supplied to index.")
        chunks = self.chunking(documents)
        vectors = self.embedding(chunks)
        if not self.client.collection_exists(self.collection_name):
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=vectors.shape[1], distance=Distance.COSINE),
            )
        metadatas = self._build_metadatas(chunks)
        self.add_embeddings(vectors, metadatas)
        return len(chunks)

    def delete_document(self, filename: str) -> None:
        """Delete only points whose document_title exactly matches filename."""
        if not self.client.collection_exists(self.collection_name):
            return
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=Filter(
                must=[FieldCondition(key="document_title", match=MatchValue(value=filename))]
            ),
            wait=True,
        )

    def add_embeddings(self, embeddings: np.ndarray, metadatas: List[Any]) -> None:
        if embeddings.ndim != 2 or embeddings.shape[0] == 0:
            raise ValueError("Embeddings must be a non-empty 2D array.")
        if len(metadatas) != embeddings.shape[0]:
            raise ValueError("Number of metadata entries must match vectors.")

        vectors = np.asarray(embeddings, dtype=np.float32)
        points = [
            PointStruct(
                id=meta.get("chunk_id") or str(uuid.uuid4()),
                vector=vectors[idx].tolist(),
                payload=meta,
            )
            for idx, meta in enumerate(metadatas)
        ]

        self.client.upsert(collection_name=self.collection_name, points=points)
        print(f"Upserted {len(points)} points to Qdrant collection '{self.collection_name}'.")

    def save(self) -> None:
        # QdrantClient(path=...) persists automatically on upsert; kept for interface compatibility
        pass

    def load(self) -> None:
        if not self.client.collection_exists(self.collection_name):
            raise FileNotFoundError(
                f"Qdrant collection '{self.collection_name}' not found in {self.persist_dir}. "
                "Run `python -m src.vec_store` first."
            )
        info = self.client.get_collection(self.collection_name)
        print(f"Loaded Qdrant collection '{self.collection_name}' with {info.points_count} vectors.")

    def query(self, query_text: str, top_k: int = 5, query_filter: Filter | None = None):
        if not query_text or not query_text.strip():
            raise ValueError("query_text cannot be empty.")
        query_vector = self.model.encode(
            [query_text], convert_to_numpy=True, normalize_embeddings=True
        ).astype(np.float32)
        return self.search(query_vector, top_k=top_k, query_filter=query_filter)

    def search(self, query_embedding: np.ndarray, top_k: int = 5, query_filter: Filter | None = None):
        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")
        query_embedding = np.asarray(query_embedding, dtype=np.float32)
        if query_embedding.ndim == 2:
            query_vector = query_embedding[0].tolist()
        elif query_embedding.ndim == 1:
            query_vector = query_embedding.tolist()
        else:
            raise ValueError("Invalid query embedding shape.")

        hits = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=query_filter,
            with_payload=True,
            limit=top_k,
        ).points

        results = []
        for hit in hits:
            results.append({
                "index": hit.id,
                "similarity": float(hit.score),
                "metadata": hit.payload,
            })
        return results


if __name__ == "__main__":
    docs = load_all_documents()
    FaissVector().build_documents(docs)