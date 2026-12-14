from typing import List
import numpy as np
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sentence_transformers import SentenceTransformer


class Split_embedding:
    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 200,
                 model: str = "all-MiniLM-L6-v2"):
        if chunk_size <= 0 or chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError("Require chunk_size > 0 and 0 <= chunk_overlap < chunk_size.")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.model = SentenceTransformer(model)
        print(f"Loaded {model} for embeddings.")

    def chunking(self, documents: List[Document]) -> List[Document]:
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size, chunk_overlap=self.chunk_overlap,
            length_function=len, separators=["\n\n", "\n", " ", ""])
        chunks = splitter.split_documents(documents)
        print(f"Total chunks created: {len(chunks)} from {len(documents)} documents.")
        return chunks

    def embedding(self, chunks: List[Document]) -> np.ndarray:
        if not chunks:
            raise ValueError("No chunks were provided for embedding.")
        texts = [chunk.page_content for chunk in chunks]
        vectors = self.model.encode(texts, convert_to_numpy=True,
                                    normalize_embeddings=True, show_progress_bar=True)
        vectors = np.asarray(vectors, dtype=np.float32)
        print(f"Generated {vectors.shape} embeddings for {len(texts)} chunks.")
        return vectors
