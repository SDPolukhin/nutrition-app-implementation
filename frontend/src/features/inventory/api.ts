import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { apiClient } from '../../api/client';

export type InventoryUnit = 'grams' | 'cup' | 'tablespoon' | 'teaspoon' | 'serving';
export type InventoryEventType =
  | 'CONSUMED'
  | 'COOKED_INTO'
  | 'DISPOSED'
  | 'OTHER';
export type FoodItemOrigin = 'PURCHASED' | 'PREPARED' | 'MANUAL';
export type RelatedEntityType = 'meal' | 'food_item';

export interface CurrentInventoryRow {
  food_item_id: string;
  food_type_id: string;
  remaining_quantity: number;
  unit: InventoryUnit;
  origin: FoodItemOrigin;
  acquired_date: string;
}

export interface InventoryEvent {
  id: string;
  food_item_id: string;
  family_id: string;
  event_type: InventoryEventType;
  quantity_affected: number;
  occurred_at: string;
  related_entity_id: string | null;
  related_entity_type: RelatedEntityType | null;
}

export interface FoodItem {
  id: string;
  family_id: string;
  food_type_id: string;
  origin: FoodItemOrigin;
  acquired_date: string;
  initial_quantity: number;
  remaining_quantity: number;
  unit: InventoryUnit;
  cost: number | null;
  currency_code: string | null;
  receipt_line_item: string | null;
  created_at: string;
}

export const inventoryQueryKeys = {
  list: () => ['inventory', 'items'] as const,
  item: (id: string) => ['inventory', 'items', id] as const,
  history: (id: string) => ['inventory', 'items', id, 'history'] as const,
  available: (categoryId: string) =>
    ['inventory', 'available', categoryId] as const,
};

export function useInventory() {
  return useQuery({
    queryKey: inventoryQueryKeys.list(),
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/inventory/items');
      if (error || !data) throw error ?? new Error('inventory fetch failed');
      return data;
    },
  });
}

export function useFoodItem(itemId: string | undefined) {
  return useQuery({
    queryKey: inventoryQueryKeys.item(itemId ?? ''),
    enabled: Boolean(itemId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET(
        '/inventory/items/{item_id}',
        { params: { path: { item_id: itemId! } } },
      );
      if (error || !data) throw error ?? new Error('food item fetch failed');
      return data;
    },
  });
}

export function useItemHistory(itemId: string | undefined) {
  return useQuery({
    queryKey: inventoryQueryKeys.history(itemId ?? ''),
    enabled: Boolean(itemId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET(
        '/inventory/items/{item_id}/history',
        { params: { path: { item_id: itemId! } } },
      );
      if (error || !data) throw error ?? new Error('history fetch failed');
      return data;
    },
  });
}

export function useAddInventoryItems() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (items: Array<{
      food_type_id: string;
      acquired_date: string;
      initial_quantity: number;
      unit: InventoryUnit;
      cost?: number | null;
      currency_code?: string | null;
      receipt_line_item?: string | null;
    }>) => {
      const { data, error } = await apiClient.POST('/inventory/items', {
        body: { items },
      });
      if (error || !data) throw error ?? new Error('add items failed');
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.list() }),
  });
}

export function useDeleteFoodItem() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (foodItemId: string) => {
      const { error } = await apiClient.DELETE('/inventory/items/{item_id}', {
        params: { path: { item_id: foodItemId } },
      });
      if (error) throw error;
    },
    onSuccess: (_void, foodItemId) => {
      void queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.list() });
      queryClient.removeQueries({ queryKey: inventoryQueryKeys.item(foodItemId) });
      queryClient.removeQueries({
        queryKey: inventoryQueryKeys.history(foodItemId),
      });
    },
  });
}

export function useRecordEvent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      food_item_id: string;
      event_type: InventoryEventType;
      quantity_affected: number;
      related_entity_type?: RelatedEntityType | null;
      related_entity_id?: string | null;
    }) => {
      const { data, error } = await apiClient.POST('/inventory/events', {
        body,
      });
      if (error || !data) throw error ?? new Error('record event failed');
      return data;
    },
    onSuccess: (_event, vars) => {
      void queryClient.invalidateQueries({ queryKey: inventoryQueryKeys.list() });
      void queryClient.invalidateQueries({
        queryKey: inventoryQueryKeys.history(vars.food_item_id),
      });
    },
  });
}

// Used by recipe-management later. Stubbed here so the hook exists when
// that phase ships.
export function useAvailableByCategory(categoryId: string | undefined) {
  return useQuery({
    queryKey: inventoryQueryKeys.available(categoryId ?? ''),
    enabled: Boolean(categoryId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/inventory/available', {
        params: { query: { category_id: categoryId! } },
      });
      if (error || !data) throw error ?? new Error('available fetch failed');
      return data;
    },
  });
}
