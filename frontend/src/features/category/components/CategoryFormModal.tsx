import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useForm, zodResolver } from '@mantine/form';
import { z } from 'zod';
import {
  Button,
  Group,
  Modal,
  Select,
  Stack,
  TextInput,
} from '@mantine/core';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import {
  collectDescendantIds,
  flattenForSelect,
  useCategories,
  useCreateCategory,
  useUpdateCategory,
  type CategoryTreeNode,
} from '../api';

interface BaseProps {
  opened: boolean;
  onClose: () => void;
}

interface CreateProps extends BaseProps {
  mode: 'create';
  initialParentId?: string | null;
}

interface EditProps extends BaseProps {
  mode: 'edit';
  category: CategoryTreeNode;
}

type Props = CreateProps | EditProps;

export function CategoryFormModal(props: Props) {
  const { t } = useTranslation('categories');
  const tree = useCategories();
  const create = useCreateCategory();
  const update = useUpdateCategory();
  const [submitting, setSubmitting] = useState(false);

  const schema = z.object({
    name: z
      .string()
      .min(1, t('validation.name_required'))
      .max(100, t('validation.name_too_long')),
    parent_category_id: z.string().nullable(),
  });

  const initialValues =
    props.mode === 'create'
      ? { name: '', parent_category_id: props.initialParentId ?? null }
      : {
          name: props.category.name,
          parent_category_id: props.category.parent_category_id,
        };

  const form = useForm<z.infer<typeof schema>>({
    initialValues,
    validate: zodResolver(schema),
  });

  // Reset form when the modal re-opens with different inputs
  useEffect(() => {
    if (props.opened) {
      form.setValues(initialValues);
      form.resetDirty();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [props.opened, props.mode === 'edit' ? props.category.id : props.mode === 'create' ? props.initialParentId : null]);

  // For the edit case, exclude the category itself and all its descendants
  // from the parent-picker — otherwise we'd allow a cycle.
  const excluded = useMemo(() => {
    if (props.mode !== 'edit') return new Set<string>();
    return collectDescendantIds(props.category);
  }, [props]);

  const parentOptions = useMemo(() => {
    const flat = flattenForSelect(tree.data ?? []);
    const filtered = flat.filter((o) => !excluded.has(o.value));
    return [{ value: '__none__', label: t('form.parent_none') }, ...filtered];
  }, [tree.data, excluded, t]);

  const onSubmit = form.onSubmit(async (values) => {
    setSubmitting(true);
    try {
      const parentId =
        values.parent_category_id === '__none__' ||
        values.parent_category_id === null
          ? null
          : values.parent_category_id;
      if (props.mode === 'create') {
        await create.mutateAsync({
          name: values.name,
          parent_category_id: parentId,
        });
        showSuccessToast(t('form.created'));
      } else {
        await update.mutateAsync({
          id: props.category.id,
          name: values.name,
          parent_category_id: parentId,
        });
        showSuccessToast(t('form.saved'));
      }
      form.reset();
      props.onClose();
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  });

  return (
    <Modal
      opened={props.opened}
      onClose={props.onClose}
      title={
        props.mode === 'create' ? t('form.create_title') : t('form.edit_title')
      }
    >
      <form onSubmit={onSubmit}>
        <Stack>
          <TextInput
            label={t('form.name')}
            required
            data-autofocus
            {...form.getInputProps('name')}
          />
          <Select
            label={t('form.parent')}
            description={t('form.parent_hint')}
            data={parentOptions}
            allowDeselect={false}
            searchable
            checkIconPosition="right"
            value={form.values.parent_category_id ?? '__none__'}
            onChange={(value) =>
              form.setFieldValue(
                'parent_category_id',
                value && value !== '__none__' ? value : null,
              )
            }
          />
          <Group justify="flex-end">
            <Button variant="subtle" onClick={props.onClose}>
              {t('actions.cancel', { ns: 'common' })}
            </Button>
            <Button type="submit" loading={submitting}>
              {props.mode === 'create'
                ? t('form.submit_create')
                : t('form.submit_save')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
