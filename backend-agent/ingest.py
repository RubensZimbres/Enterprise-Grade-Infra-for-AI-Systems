import os
import asyncio
from urllib.parse import quote_plus
from langchain_community.document_loaders import (
    DirectoryLoader,
    PyPDFLoader,
    TextLoader,
)
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_google_vertexai import VertexAIEmbeddings
from langchain_postgres import PGVector
from config import settings


# --- CONFIGURATION ---
DATA_PATH = "./data"
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200


async def ingest_data():
    print(f"Starting Ingestion Pipeline for Project: {settings.PROJECT_ID}")

    # 1. Load Documents
    if not os.path.exists(DATA_PATH):
        print(f"Error: Data directory '{DATA_PATH}' not found.")
        return

    print("📂 Loading documents...")
    # The comment used to claim TXT support while the glob only matched PDFs.
    raw_docs = []
    for glob, loader_cls in (("**/*.pdf", PyPDFLoader), ("**/*.txt", TextLoader)):
        loader = DirectoryLoader(
            DATA_PATH,
            glob=glob,
            loader_cls=loader_cls,
            show_progress=True,
        )
        raw_docs.extend(loader.load())

    if not raw_docs:
        print("No documents found. Exiting.")
        return

    print(f"Loaded {len(raw_docs)} documents.")

    # 2. Split Text (The Art of Chunking)
    print("Splitting documents into chunks...")
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", " ", ""],  # Try to split by paragraph first
    )

    chunks = text_splitter.split_documents(raw_docs)
    print(f"🧩 Generated {len(chunks)} chunks.")

    # 3. Connect to Database (Cloud SQL)
    print("Connecting to Cloud SQL...")
    embeddings = VertexAIEmbeddings(
        model_name="textembedding-gecko@003",
        project=settings.PROJECT_ID,
        location=settings.REGION,
    )

    connection_string = f"postgresql+asyncpg://{quote_plus(settings.DB_USER)}:{quote_plus(settings.DB_PASSWORD)}@{settings.DB_HOST}:5432/{settings.DB_NAME}"

    print(f"💾 Ingesting into database '{settings.DB_NAME}'...")

    vector_store = PGVector(
        embeddings=embeddings,
        collection_name="knowledge_base",
        connection=connection_string,
        use_jsonb=True,
    )

    await vector_store.aadd_documents(chunks)

    print("🎉 Ingestion Complete! Your agent now has a brain.")


if __name__ == "__main__":
    asyncio.run(ingest_data())
