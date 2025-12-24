import os
import faiss
import numpy as np
import torch
from sentence_transformers import SentenceTransformer
from langchain_text_splitters import RecursiveCharacterTextSplitter
from docx import Document
from dataclasses import dataclass
from typing import List, Dict, Any

@dataclass
class RAGConfig:
    DOC_DIR: str = "data"
    BIN_DIR: str = "bins"
    CHUNK_DIR: str = "chunks"
    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 50
    TOP_K: int = 3

def extract_text_from_docx(file_path):
    try:
        doc = Document(file_path)
        text = ""
        for para in doc.paragraphs:
            text += para.text + "\n"
        return text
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
    else:
        return ""

class VectorSearchManager:
    def __init__(self):
        self.config = RAGConfig()
        self.indices = {}
        self.chunks_dict = {}
        self.model = None
        self.device = 'mps' if torch.backends.mps.is_available() else 'cpu'
        
        # Ensure directories exist
        os.makedirs(self.config.DOC_DIR, exist_ok=True)
        os.makedirs(self.config.BIN_DIR, exist_ok=True)
        os.makedirs(self.config.CHUNK_DIR, exist_ok=True)

    def initialize(self):
        print(f"Using device: {self.device}")
        try:
            self.model = SentenceTransformer(self.config.EMBEDDING_MODEL, device=self.device)
        except Exception as e:
            print(f"Error loading model: {e}")
            return False

        if not os.path.exists(self.config.BIN_DIR):
            return False

        count = 0
        for bin_file in os.listdir(self.config.BIN_DIR):
            if bin_file.endswith('.bin'):
                key = bin_file.replace('faiss_index_', '').replace('.bin', '')
                try:
                    self.indices[key] = faiss.read_index(os.path.join(self.config.BIN_DIR, bin_file))
                    
                    chunk_path = os.path.join(self.config.CHUNK_DIR, f'chunks_{key}.txt')
                    if os.path.exists(chunk_path):
                        with open(chunk_path, 'r', encoding='utf-8') as f:
                            content = f.read()
                            # Split using the separator defined in build_index
                            self.chunks_dict[key] = content.split('\n---\n')[:-1] 
                        count += 1
                except Exception as e:
                    print(f"Error loading index {key}: {e}")

        return count > 0

    def build_index(self):
        if not self.model:
            self.model = SentenceTransformer(self.config.EMBEDDING_MODEL, device=self.device)
            
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.config.CHUNK_SIZE, 
            chunk_overlap=self.config.CHUNK_OVERLAP, 
            length_function=len, 
            separators=["\n\n", "\n", " ", ""]
        )
        
        files_processed = 0
        for file_name in os.listdir(self.config.DOC_DIR):
            if file_name.endswith(('.md', '.docx')):
                file_path = os.path.join(self.config.DOC_DIR, file_name)
                text = extract_text_from_file(file_path)
                
                if not text.strip():
                    continue
                    
                chunks = text_splitter.split_text(text)
                if not chunks:
                    continue
                    
                embeddings = self.model.encode(chunks, show_progress_bar=False, batch_size=32)
                
                dimension = embeddings.shape[1]
                index = faiss.IndexFlatL2(dimension)
                index.add(np.array(embeddings))
                
                faiss.write_index(index, os.path.join(self.config.BIN_DIR, f'faiss_index_{file_name}.bin'))
                
                with open(os.path.join(self.config.CHUNK_DIR, f'chunks_{file_name}.txt'), 'w', encoding='utf-8') as f:
                    for chunk in chunks:
                        f.write(chunk + '\n---\n')
                
                files_processed += 1
        return files_processed

    def search(self, query: str, top_k: int = 3) -> List[Dict]:
        if not self.model or not self.indices:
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