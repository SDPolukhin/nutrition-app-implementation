import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { apiClient } from '../../api/client';

export type MealType = 'breakfast' | 'lunch' | 'dinner' | 'snack';

export interface MealBreakdown {
  protein: number;
  carbs: number;
  fat: number;
  calories: number;
}

export interface SuggestionPair {
  food_a: { id: string; name: string };
  food_b: { id: string; name: string };
}

export interface RecommendedMealComponent {
  food_type_id: string;
  food_type: string;
  quantity: number;
  unit: 'g';
}

export interface RecommendedMeal {
  components: RecommendedMealComponent[];
  totals: MealBreakdown;
  total_cost: number;
  preference_score: number;
  deviations: Record<string, number>;
}

export interface RecommendResponseBody {
  currency: string;
  recommendations: RecommendedMeal[];
}

export const recommendationQueryKeys = {
  nextSuggestion: () => ['preferences', 'suggestions'] as const,
  preferenceScore: (foodId: string) =>
    ['preferences', 'score', foodId] as const,
};

// 404 → null so the page can show the "log meals first" empty state
// instead of an error.
export function useNextSuggestion() {
  return useQuery<SuggestionPair | null>({
    queryKey: recommendationQueryKeys.nextSuggestion(),
    queryFn: async () => {
      const { data, error, response } = await apiClient.GET(
        '/preferences/suggestions',
      );
      if (response.status === 404) return null;
      if (error || !data) throw error ?? new Error('suggestion fetch failed');
      return data;
    },
    staleTime: 0,
  });
}

export function useRecordSuggestionResponse() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (vars: {
      food_a_id: string;
      food_b_id: string;
      chosen_food_id: string;
    }) => {
      const { data, error } = await apiClient.POST(
        '/preferences/suggestion-response',
        { body: vars },
      );
      if (error || !data) throw error ?? new Error('record response failed');
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: recommendationQueryKeys.nextSuggestion(),
      }),
  });
}

export function useFitPreferences() {
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await apiClient.POST('/preferences/fit', {});
      if (error || !data) throw error ?? new Error('fit failed');
      return data;
    },
  });
}

export function useRecommend() {
  return useMutation({
    mutationFn: async (body: {
      meal_type: MealType;
      previous_meals_today: MealBreakdown[];
    }) => {
      const { data, error } = await apiClient.POST('/recommend', { body });
      if (error || !data) throw error ?? new Error('recommend failed');
      return data;
    },
  });
}
