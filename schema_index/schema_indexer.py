"""
Schema indexing module with column-level embeddings for Text-to-SQL Agentic System.

This module embeds database schemas at the COLUMN level (not table level) using 
Azure OpenAI embeddings and creates a FAISS vector index for similarity search. 
Also includes relationship embeddings for JOIN awareness.
"""

import logging
import numpy as np
from typing import List, Dict, Optional
from openai import AzureOpenAI
import faiss
from collections import defaultdict

from config.settings import Settings
from config.schema_descriptions import COLUMN_DESCRIPTIONS, RELATIONSHIPS
from database import schema_extractor


logger = logging.getLogger(__name__)

# Module-level cache variables
_chunks = []        # list of chunk dicts
_index = None       # faiss index
_initialized = False
_connector = None   # database connector for schema extraction


class EmbeddingError(Exception):
    """Raised when embedding generation fails."""
    pass


def build_schema_index(embedding_client: AzureOpenAI, settings: Settings, connector) -> None:
    """
    Build FAISS index with column-level and relationship embeddings.
    
    Called once at startup. Embeds each column description and each relationship
    separately for fine-grained retrieval.
    
    Args:
        embedding_client: AzureOpenAI client configured for embeddings
        settings: System settings
        connector: DatabaseConnector for schema extraction
        
    Raises:
        EmbeddingError: If embedding generation fails
    """
    global _chunks, _index, _initialized, _connector
    
    if _initialized:
        logger.info("Schema index already initialized")
        return
    
    logger.info("Building column-level schema index...")
    
    try:
        _connector = connector
        
        # Step 1: Get column types from schema_extractor
        full_schema = schema_extractor.get_full_schema(connector)
        
        # Build lookup: table -> column -> type
        col_type_lookup = {}
        for table, info in full_schema.items():
            col_type_lookup[table] = {}
            for col in info["columns"]:
                col_type_lookup[table][col["name"]] = col["type"]
        
        # Step 2: Build column-level chunks
        chunks = []
        for table_name, columns in COLUMN_DESCRIPTIONS.items():
            for col_name, description in columns.items():
                col_type = col_type_lookup.get(table_name, {}).get(col_name, "unknown")
                
                chunk_text = (
                    f"Table: {table_name} | "
                    f"Column: {col_name} | "
                    f"Type: {col_type} | "
                    f"Description: {description}"
                )
                
                chunks.append({
                    "text": chunk_text,
                    "type": "column",
                    "table": table_name,
                    "column": col_name
                })
        
        logger.info(f"Created {len(chunks)} column chunks")
        
        # Step 3: Build relationship chunks
        for rel in RELATIONSHIPS:
            chunks.append({
                "text": rel["text"],
                "type": "relationship",
                "table": rel["tables"],
                "column": None
            })
        
        logger.info(f"Created {len(RELATIONSHIPS)} relationship chunks")
        
        # Step 4: Embed ALL chunks in a single batch API call
        texts = [chunk["text"] for chunk in chunks]
        
        logger.info(f"Generating embeddings for {len(texts)} chunks...")
        response = embedding_client.embeddings.create(
            input=texts,
            model=settings.AZURE_EMBEDDING_DEPLOYMENT
        )
        
        vectors = [item.embedding for item in response.data]
        vectors_np = np.array(vectors, dtype=np.float32)
        
        logger.info(f"Generated embeddings with shape: {vectors_np.shape}")
        
        # Step 5: Build FAISS flat index with cosine similarity
        # IndexFlatIP (inner product) = cosine similarity after L2 normalization
        # Exact search is fast enough for ~23 vectors (20 columns + 3 relationships)
        faiss.normalize_L2(vectors_np)
        
        dimension = vectors_np.shape[1]  # 1536 for text-embedding-ada-002
        index = faiss.IndexFlatIP(dimension)
        index.add(vectors_np)
        
        logger.info(f"FAISS index built with dimension {dimension}")
        
        # Step 6: Set module-level cache
        _chunks = chunks
        _index = index
        _initialized = True
        
        logger.info(
            f"Schema index built successfully: {len(chunks)} chunks indexed "
            f"({len(chunks) - len(RELATIONSHIPS)} columns + {len(RELATIONSHIPS)} relationships)"
        )
        
    except Exception as e:
        logger.error(f"Failed to build schema index: {str(e)}", exc_info=True)
        raise EmbeddingError(
            f"Failed to build schema index: {str(e)}"
        ) from e


def get_relevant_schema(user_query: str, embedding_client: AzureOpenAI, settings: Settings, top_k: int = 10) -> str:
    """
    Retrieve relevant schema context for a user query.
    
    Embeds the user query and searches for the top K most similar column
    and relationship chunks. Returns formatted schema string for SQL Generator.
    
    Args:
        user_query: Natural language query from user
        embedding_client: AzureOpenAI client for embeddings
        settings: System settings
        top_k: Number of top chunks to retrieve (default: 10)
        
    Returns:
        str: Formatted schema context with relevant columns and relationships
        
    Raises:
        EmbeddingError: If query embedding generation fails
        ValueError: If index has not been built yet
    """
    global _chunks, _index, _initialized, _connector
    
    if not _initialized:
        raise ValueError("Schema index not initialized. Call build_schema_index() first.")
    
    logger.info(f"Retrieving relevant schema for query (top_k={top_k})")
    
    try:
        # Step 1: Embed user query
        response = embedding_client.embeddings.create(
            input=[user_query],
            model=settings.AZURE_EMBEDDING_DEPLOYMENT
        )
        
        query_vector = np.array([response.data[0].embedding], dtype=np.float32)
        faiss.normalize_L2(query_vector)
        
        # Step 2: Search FAISS
        distances, indices = _index.search(query_vector, top_k)
        
        retrieved = [_chunks[i] for i in indices[0] if i != -1]
        
        logger.info(f"Retrieved {len(retrieved)} chunks from FAISS")
        
        # Step 3: Separate column chunks and relationship chunks
        column_chunks = [c for c in retrieved if c["type"] == "column"]
        relationship_chunks = [c for c in retrieved if c["type"] == "relationship"]
        
        logger.info(f"Column chunks: {len(column_chunks)}, Relationship chunks: {len(relationship_chunks)}")
        
        # Step 4: Group column chunks by table
        tables_columns = defaultdict(list)
        for chunk in column_chunks:
            tables_columns[chunk["table"]].append(chunk)
        
        # Step 5: Get sample rows for matched tables
        full_schema = schema_extractor.get_full_schema(_connector)
        matched_tables = list(tables_columns.keys())
        
        # Step 6: Build final schema string
        output = []
        output.append("=== RELEVANT COLUMNS ===")
        
        for table, cols in tables_columns.items():
            output.append(f"\nTable: {table}")
            
            for col in cols:
                # Extract just the description part after "Description:"
                desc = col["text"].split("Description:")[-1].strip()
                col_type = col["text"].split("Type:")[1].split("|")[0].strip()
                output.append(f"  - {col['column']} ({col_type}): {desc}")
            
            # Add 2 sample rows for context
            sample = full_schema.get(table, {}).get("sample_rows", [])[:2]
            if sample:
                output.append(f"  Sample rows: {sample}")
        
        if relationship_chunks:
            output.append("\n=== RELEVANT JOINS / RELATIONSHIPS ===")
            for rel in relationship_chunks:
                output.append(rel["text"])
        
        result = "\n".join(output)
        logger.info(f"Generated schema context ({len(result)} characters)")
        
        return result
        
    except Exception as e:
        logger.error(f"Failed to retrieve relevant schema: {str(e)}", exc_info=True)
        raise EmbeddingError(
            f"Failed to retrieve relevant schema: {str(e)}"
        ) from e


# Legacy compatibility - keep old class structure but use new functions
class SchemaIndexer:
    """
    Legacy wrapper for backward compatibility.
    Uses module-level functions internally.
    """
    
    def __init__(self, embedding_client: AzureOpenAI, settings: Settings):
        """Initialize with embedding client and settings."""
        self.embedding_client = embedding_client
        self.settings = settings
        logger.info("SchemaIndexer initialized (using column-level embeddings)")
    
    def build_index(self, schemas: Dict, schema_extractor_instance, connector) -> None:
        """Build FAISS index with column-level embeddings."""
        build_schema_index(self.embedding_client, self.settings, connector)
    
    def retrieve_relevant_schemas(self, query: str, top_k: Optional[int] = None) -> List[str]:
        """
        Retrieve relevant schema context.
        
        Returns list with single string element for backward compatibility.
        """
        if top_k is None:
            top_k = 10
        
        schema_str = get_relevant_schema(query, self.embedding_client, self.settings, top_k)
        return [schema_str]  # Return as list for backward compatibility
