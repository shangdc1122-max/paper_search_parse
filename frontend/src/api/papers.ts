/**
 * Papers API
 */
import { apiClient } from './client';
import type { RecommendationResponse, SearchRequest, SearchResponse } from '../types/api';

export const papersApi = {
  recommend: async (userId: string, topK: number = 5): Promise<RecommendationResponse> => {
    const response = await apiClient.get<RecommendationResponse>('/recommend', {
      params: { user_id: userId, top_k: topK },
    });
    return response.data;
  },

  search: async (data: SearchRequest): Promise<SearchResponse> => {
    const response = await apiClient.post<SearchResponse>('/search', data);
    return response.data;
  },
};

/**
 * Helper function for simple keyword search
 */
export const searchPapers = async (query: string, topK: number = 5) => {
  const response = await apiClient.post('/search', {
    query,
    top_k: topK,
  });
  return response.data.papers || response.data.results || [];
};
