import { Card, Stack, Text, Title } from "@mantine/core";
import type { AnswerView } from "../run/reducer";

/** Layout A, first part: the verdict. Drivers, Lookalikes and follow-ups come with #65. */
export function AnswerCard({ card }: { card: AnswerView }) {
  return (
    <Card withBorder padding="lg" radius="md" aria-label="Answer">
      <Stack gap="xs">
        <Text fw={500}>{card.headline}</Text>
        {card.kind === "prediction" && (
          <>
            <Title order={2} fz={48} lh={1}>
              {card.survivalPercent}%
            </Title>
            <Text c="dimmed">
              chance of lasting its first licence term · likely {card.interval[0]}–{card.interval[1]}%
            </Text>
          </>
        )}
      </Stack>
    </Card>
  );
}
