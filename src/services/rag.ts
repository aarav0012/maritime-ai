/**
 * RAG Service - Calls the external Python RAG API
 */

const RAG_API_URL = import.meta.env.VITE_RAG_API_URL || 'http://localhost:8000';

export interface RagChunk {
  content: string;
  source: string;
  score?: number;
}

export interface RagSearchResponse {
  query: string;
  chunks: RagChunk[];
}

/**
 * Search the external Python RAG knowledge base.
 * Called by the Gemini Live session when it triggers the search_knowledge_base tool.
 */
export async function searchKnowledgeBase(query: string, category?: string): Promise<RagSearchResponse> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 5000);

  try {
    const response = await fetch(`${RAG_API_URL}/search`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, category }),
      signal: controller.signal,
    });

    clearTimeout(timeout);

    if (!response.ok) {
      throw new Error(`RAG API returned ${response.status}`);
    }

    return await response.json();
  } catch (error: any) {
    clearTimeout(timeout);

    if (error.name === 'AbortError') {
      console.warn('[RAG] Search timed out after 5s');
    } else {
      console.error('[RAG] Search failed:', error.message);
    }

    return { query, chunks: [] };
  }
}

/**
 * Check if the RAG API is reachable
 */
export async function checkRagHealth(): Promise<boolean> {
  try {
    const response = await fetch(`${RAG_API_URL}/health`, {
      method: 'GET',
      signal: AbortSignal.timeout(2000),
    });
    return response.ok;
  } catch {
    return false;
  }
}
