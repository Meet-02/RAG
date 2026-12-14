from pathlib import Path
from typing import List
from langchain_core.documents import Document
from langchain_community.document_loaders import PyPDFLoader, TextLoader, CSVLoader, Docx2txtLoader
from langchain_community.document_loaders.excel import UnstructuredExcelLoader

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_ROOT / "data"


def _load_files(pattern: str, loader_class, data_dir: Path = DATA_PATH) -> List[Document]:
    documents = []
    files = sorted(Path(data_dir).glob(pattern))
    print(f"Found {len(files)} {pattern} files")
    for file_path in files:
        try:
            loaded = loader_class(str(file_path)).load()
            documents.extend(loaded)
            print(f"Loaded {file_path.name}: {len(loaded)} document(s)")
        except Exception as exc:
            print(f"Could not load {file_path.name}: {exc}")
    return documents


def load_pdf(data_dir: Path = DATA_PATH):
    return _load_files("*.pdf", PyPDFLoader, data_dir)


def load_txt(data_dir: Path = DATA_PATH):
    return _load_files("*.txt", TextLoader, data_dir)


def load_word(data_dir: Path = DATA_PATH):
    return _load_files("*.docx", Docx2txtLoader, data_dir)


def load_excel(data_dir: Path = DATA_PATH):
    return _load_files("*.xlsx", UnstructuredExcelLoader, data_dir)


def load_csv(data_dir: Path = DATA_PATH):
    return _load_files("*.csv", CSVLoader, data_dir)


def load_all_documents(data_dir: Path = DATA_PATH):
    data_dir = Path(data_dir)
    if not data_dir.exists():
        raise FileNotFoundError(f"Data directory does not exist: {data_dir}")
    docs = []
    for loader in (load_pdf, load_txt, load_word, load_excel, load_csv):
        docs.extend(loader(data_dir))
    print(f"Total documents loaded: {len(docs)}")
    return docs
