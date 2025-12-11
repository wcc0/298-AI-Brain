"""
RAG Agent - Retrieval Augmented Generation for context search.
"""


class RAGAgent:
    """Agent for semantic search and context retrieval."""
    
    def __init__(self):
        # Lazy imports to avoid loading sentence_transformers at startup
        self._embeddings = None
        self._db = None
    
    @property
    def embeddings(self):
        """Lazy load embedding service."""
        if self._embeddings is None:
            from backend.services.embedding_service import get_embedding_service
            self._embeddings = get_embedding_service()
        return self._embeddings
    
    @property
    def db(self):
        """Lazy load database service."""
        if self._db is None:
            from backend.services.db_service import get_db_service
            self._db = get_db_service()
        return self._db
    
    async def search_meetings(self, query: str, limit: int = 5) -> list[dict]:
        """Search meeting chunks semantically."""
        query_embedding = await self.embeddings.embed(query)
        return await self.db.search_meeting_chunks(query_embedding, limit)
    
    async def search_slack(self, query: str, limit: int = 10) -> list[dict]:
        """Search Slack message history."""
        query_embedding = await self.embeddings.embed(query)
        return await self.db.search_slack_messages(query_embedding, limit)
    
    async def search_all(self, query: str, limit: int = 10) -> dict:
        """Search all sources and return combined results."""
        query_embedding = await self.embeddings.embed(query)
        
        meetings = await self.db.search_meeting_chunks(query_embedding, limit // 2)
        slack = await self.db.search_slack_messages(query_embedding, limit // 2)
        
        return {
            "meetings": meetings,
            "slack": slack,
            "query": query,
        }
    
    async def get_context_for_query(self, query: str, sources: list[str] | None = None) -> str:
        """Get relevant context formatted for LLM consumption."""
        if sources is None:
            sources = ["meetings", "slack"]
        
        context_parts = []
        query_embedding = await self.embeddings.embed(query)
        
        if "meetings" in sources:
            chunks = await self.db.search_meeting_chunks(query_embedding, 5)
            if chunks:
                context_parts.append("## Meeting Context")
                for c in chunks:
                    context_parts.append(f"- [{c.get('meeting_title', 'Meeting')}]: {c.get('content', '')[:500]}")
        
        if "slack" in sources:
            messages = await self.db.search_slack_messages(query_embedding, 5)
            if messages:
                context_parts.append("## Slack Messages")
                for m in messages:
                    context_parts.append(f"- {m.get('text', '')[:300]}")
        
        return "\n".join(context_parts) if context_parts else "No relevant context found."
    
    async def index_meeting(self, meeting_id: str, transcript: str, chunk_size: int = 1000):
        """Index a meeting transcript for RAG."""
        chunks = self._chunk_text(transcript, chunk_size)
        chunk_data = []
        
        for chunk in chunks:
            embedding = await self.embeddings.embed(chunk)
            chunk_data.append((chunk, embedding))
        
        await self.db.save_meeting_chunks(meeting_id, chunk_data)
    
    def _chunk_text(self, text: str, chunk_size: int, overlap: int = 200) -> list[str]:
        """Split text into overlapping chunks."""
        chunks = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            chunk = text[start:end]
            if chunk.strip():
                chunks.append(chunk.strip())
            start = end - overlap
        return chunks
