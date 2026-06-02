import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { apiClient } from '../../api/client';

export type MealType = 'breakfast' | 'lunch' | 'dinner' | 'snack';
export type MealUnit = 'grams' | 'cup' | 'tablespoon' | 'teaspoon' | 'serving';

export interface Goal {
  user_id: string;
  protein_target: number;
  carbs_target: number;
  fat_target: number;
  calories_target: number;
  updated_at: string;
}

export interface MealItemIn {
  food_item_id: string;
  quantity_consumed: number;
  unit: MealUnit;
}

export interface MealItem {
  id: string;
  meal_id: string;
  food_item_id: string;
  quantity_consumed: number;
  unit: MealUnit;
  quantity_grams: number;
}

export interface MealWithItems {
  id: string;
  user_id: string;
  meal_type: MealType;
  occurred_at: string;
  notes: string | null;
  created_at: string;
  items: MealItem[];
}

export interface DailyIntake {
  date: string;
  total_protein: number;
  total_carbs: number;
  total_fat: number;
  total_calories: number;
  meal_count: number;
}

export const nutritionQueryKeys = {
  goal: () => ['nutrition', 'goal'] as const,
  meals: (date: string) => ['nutrition', 'meals', date] as const,
  daily: (date: string) => ['nutrition', 'daily', date] as const,
  summary: (start: string, end: string) =>
    ['nutrition', 'summary', start, end] as const,
};

// 404 → null, so the goals page can render the "no goals set yet" state
// without surfacing an error.
export function useGoal() {
  return useQuery<Goal | null>({
    queryKey: nutritionQueryKeys.goal(),
    queryFn: async () => {
      const { data, error, response } = await apiClient.GET('/goals');
      if (response.status === 404) return null;
      if (error || !data) throw error ?? new Error('goal fetch failed');
      return data;
    },
  });
}

export function useSaveGoal() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (vars: {
      hasExisting: boolean;
      body: {
        protein_target: number;
        carbs_target: number;
        fat_target: number;
        calories_target: number;
      };
    }) => {
      if (vars.hasExisting) {
        const { data, error } = await apiClient.PUT('/goals', { body: vars.body });
        if (error || !data) throw error ?? new Error('save goal failed');
        return data;
      }
      const { data, error } = await apiClient.POST('/goals', { body: vars.body });
      if (error || !data) throw error ?? new Error('save goal failed');
      return data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(nutritionQueryKeys.goal(), data);
      // Daily intake card pulls goal in too — invalidate dailies broadly.
      void queryClient.invalidateQueries({ queryKey: ['nutrition', 'daily'] });
    },
  });
}

export function useMealsOnDate(date: string) {
  return useQuery({
    queryKey: nutritionQueryKeys.meals(date),
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/meals', {
        params: { query: { date } },
      });
      if (error || !data) throw error ?? new Error('meals fetch failed');
      return data;
    },
  });
}

export interface IntakeSummary {
  start_date: string;
  end_date: string;
  days: DailyIntake[];
  avg_protein: number;
  avg_carbs: number;
  avg_fat: number;
  avg_calories: number;
}

export function useIntakeSummary(start: string, end: string, enabled: boolean) {
  return useQuery<IntakeSummary>({
    queryKey: nutritionQueryKeys.summary(start, end),
    enabled,
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/intake/summary', {
        params: { query: { start_date: start, end_date: end } },
      });
      if (error || !data) throw error ?? new Error('intake summary failed');
      return data as IntakeSummary;
    },
  });
}

export function useDailyIntake(date: string) {
  return useQuery({
    queryKey: nutritionQueryKeys.daily(date),
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/intake/daily', {
        params: { query: { date } },
      });
      if (error || !data) throw error ?? new Error('daily intake fetch failed');
      return data;
    },
  });
}

export function useLogMeal() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      meal_type: MealType;
      occurred_at: string;
      notes?: string | null;
      items: MealItemIn[];
    }) => {
      const { data, error } = await apiClient.POST('/meals', { body });
      if (error || !data) throw error ?? new Error('log meal failed');
      return data;
    },
    onSuccess: () => {
      // Logging a meal also records CONSUMED events on inventory; refresh
      // both surfaces.
      void queryClient.invalidateQueries({ queryKey: ['nutrition'] });
      void queryClient.invalidateQueries({ queryKey: ['inventory', 'items'] });
    },
  });
}

export function useDeleteMeal() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (mealId: string) => {
      const { error } = await apiClient.DELETE('/meals/{meal_id}', {
        params: { path: { meal_id: mealId } },
      });
      if (error) throw error;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['nutrition'] });
      void queryClient.invalidateQueries({ queryKey: ['inventory', 'items'] });
    },
  });
}
