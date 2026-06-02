import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useDebouncedValue } from '@mantine/hooks';
import { Autocomplete, type AutocompleteProps, Loader } from '@mantine/core';

import { useSearchFoods, type FoodType } from '../api';

interface FoodPickerProps
  extends Omit<AutocompleteProps, 'data' | 'onChange' | 'onOptionSubmit' | 'value'> {
  value: FoodType | null;
  onChange: (food: FoodType | null) => void;
}

// Reusable typeahead. Used directly today on the foods page; later phases
// (inventory, meals, receipts) plug it into their own forms.
export function FoodPicker({ value, onChange, ...autocompleteProps }: FoodPickerProps) {
  const { t } = useTranslation('food');
  const [text, setText] = useState(value?.name ?? '');
  const [debounced] = useDebouncedValue(text, 250);

  useEffect(() => {
    setText(value?.name ?? '');
  }, [value]);

  const search = useSearchFoods(debounced, debounced.length > 0);
  // Dedup by name. When a family forked a global into a custom copy,
  // the search returns both rows — Mantine's Autocomplete uses option
  // values as React keys and crashes on duplicates. Prefer the family
  // override (created_by_family_id != null) since that's the row the
  // user actually wants to log against; otherwise keep the first hit.
  const foodsByName = new Map<string, FoodType>();
  for (const f of search.data ?? []) {
    const existing = foodsByName.get(f.name);
    if (!existing || (f.created_by_family_id && !existing.created_by_family_id)) {
      foodsByName.set(f.name, f);
    }
  }
  const dedupedNames = Array.from(foodsByName.keys());

  return (
    <Autocomplete
      placeholder={t('search.placeholder')}
      value={text}
      onChange={(next) => {
        setText(next);
        if (value && next !== value.name) onChange(null);
      }}
      onOptionSubmit={(name) => {
        const picked = foodsByName.get(name);
        if (picked) onChange(picked);
      }}
      data={dedupedNames}
      rightSection={search.isFetching ? <Loader size="xs" /> : null}
      limit={20}
      {...autocompleteProps}
    />
  );
}
