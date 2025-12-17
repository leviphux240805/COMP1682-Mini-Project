import os
import faiss
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from langchain_text_splitters import RecursiveCharacterTextSplitter
from docx import Document
from dotenv import load_dotenv

load_dotenv()

# Configuration
class RAGConfig:
    EMBEDDING_MODEL = "BAAI/bge-m3"
    DOC_DIR = "data"
    BIN_DIR = "bins"
    CHUNK_DIR = "chunks"
    CHUNK_SIZE = 500
    CHUNK_OVERLAP = 50
    DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'

# File Extraction
def extract_text_from_docx(file_path):
    try:
        doc = Document(file_path)
        return "\n".join([para.text for para in doc.paragraphs])
    except Exception as e:
        print(f"Error reading DOCX {file_path}: {e}")
        return ""

def extract_text_from_md(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()
    except Exception as e:
        print(f"Error reading Markdown {file_path}: {e}")
        return ""

def extract_text_from_file(file_path):
    if file_path.endswith('.md'):
        return extract_text_from_md(file_path)
    elif file_path.endswith('.docx'):
        return extract_text_from_docx(file_path)
    return ""

# Vector Search Engine
class VectorSearchManager:
    def __init__(self):
        self.indices = {}
        self.chunks_dict = {}
        self.model = None

    def initialize(self):
        print("🔄 Loading embedding model...")
        self.model = SentenceTransformer(RAGConfig.EMBEDDING_MODEL, device=RAGConfig.DEVICE)

        print("🔄 Loading indices...")
        if not os.path.exists(RAGConfig.BIN_DIR):
            os.makedirs(RAGConfig.BIN_DIR)
            return False

        files_loaded = 0
        for bin_file in os.listdir(RAGConfig.BIN_DIR):
            if bin_file.endswith('.bin'):
                key = bin_file.replace('faiss_index_', '').replace('.bin', '')
                try:
                    self.indices[key] = faiss.read_index(os.path.join(RAGConfig.BIN_DIR, bin_file))
                    
                    chunk_path = os.path.join(RAGConfig.CHUNK_DIR, f'chunks_{key}.txt')
                    if os.path.exists(chunk_path):
                        with open(chunk_path, 'r', encoding='utf-8') as f:
                            self.chunks_dict[key] = f.read().split('\n---\n')[:-1]
                        files_loaded += 1
                except Exception as e:
                    print(f"Error loading index for {key}: {e}")
        
        print(f"✅ Loaded {files_loaded} document indices.")
        return files_loaded > 0

    def get_filenames(self):
        return list(os.listdir(RAGConfig.DOC_DIR))

    def build_index(self):
        print("🔄 Building indices from data directory...")
        if not os.path.exists(RAGConfig.DOC_DIR):
            os.makedirs(RAGConfig.DOC_DIR)
            print("Created data directory. Please add files.")
            return

        os.makedirs(RAGConfig.BIN_DIR, exist_ok=True)
        os.makedirs(RAGConfig.CHUNK_DIR, exist_ok=True)

        if not self.model:
             self.model = SentenceTransformer(RAGConfig.EMBEDDING_MODEL, device=RAGConfig.DEVICE)

        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=RAGConfig.CHUNK_SIZE, 
            chunk_overlap=RAGConfig.CHUNK_OVERLAP,
            length_function=len,
            separators=["\n\n", "\n", " ", ""]
        )

        for file_name in os.listdir(RAGConfig.DOC_DIR):
            if not file_name.endswith(('.md', '.docx')):
                continue
            
            print(f"Processing {file_name}...")
            file_path = os.path.join(RAGConfig.DOC_DIR, file_name)
            text = extract_text_from_file(file_path)
            
            if not text.strip():
                continue

            chunks = text_splitter.split_text(text)
            if not chunks:
                 continue

            embeddings = self.model.encode(chunks, show_progress_bar=True, batch_size=32)
            
            dimension = embeddings.shape[1]
            index = faiss.IndexFlatL2(dimension)
            index.add(np.array(embeddings))

            # Save Index
            faiss.write_index(index, os.path.join(RAGConfig.BIN_DIR, f'faiss_index_{file_name}.bin'))
            
            # Save Chunks
            with open(os.path.join(RAGConfig.CHUNK_DIR, f'chunks_{file_name}.txt'), 'w', encoding='utf-8') as f:
                for chunk in chunks:
                    f.write(chunk + '\n---\n')
            
            print(f"✅ Indexed {file_name}")
        
        # Reload indices after building
        self.initialize()

    def search(self, query, top_k=3):
        if not self.indices:
            print("⚠️ No indices loaded.")
            return []

        query_embedding = self.model.encode([query])
        results = []

        for key, index in self.indices.items():
            if key in self.chunks_dict:
                D, I = index.search(query_embedding, top_k)
                for dist, idx in zip(D[0], I[0]):
                    if 0 <= idx < len(self.chunks_dict[key]):
                        results.append({
                            'score': float(dist),
                            'content': self.chunks_dict[key][idx],
                            'source': key
                        })

        results.sort(key=lambda x: x['score'])
        return results[:top_k]

if __name__ == "__main__":
    # Test script
    rag = VectorSearchManager()
    rag.build_index()
    res = rag.search("What is the budget for WFH?")
    for r in res:
        print(f"[{r['score']:.4f}] {r['source']}: {r['content'][:100]}...")
