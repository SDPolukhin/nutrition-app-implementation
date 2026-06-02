import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Button,
  Container,
  Group,
  Paper,
  Text,
  Title,
} from '@mantine/core';

import { CreateFoodForm } from '../components/CreateFoodForm';

export function CreateFoodPage() {
  const { t } = useTranslation('food');
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const presetBarcode = searchParams.get('barcode');

  return (
    <Container size={560}>
      <Group mb="md">
        <Button variant="subtle" component={Link} to="/foods">
          ← {t('detail.back')}
        </Button>
        <Title order={2}>{t('create.title')}</Title>
      </Group>
      <Text c="dimmed" mb="lg">
        {t('create.subtitle')}
      </Text>
      <Paper withBorder p="lg" radius="md">
        <CreateFoodForm
          prefillBarcode={presetBarcode}
          onCreated={(food) => navigate(`/foods/${food.id}`)}
        />
      </Paper>
    </Container>
  );
}
