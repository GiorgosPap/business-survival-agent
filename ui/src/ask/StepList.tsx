import { Group, Stack, Text } from "@mantine/core";
import type { Step, StepStatus } from "../run/reducer";

const MARK: Record<StepStatus, { glyph: string; color: string; label: string }> = {
  running: { glyph: "◌", color: "dimmed", label: "working" },
  done: { glyph: "✓", color: "teal", label: "done" },
  error: { glyph: "✗", color: "red", label: "failed" },
};

export function StepList({ steps }: { steps: Step[] }) {
  if (!steps.length) return null;
  return (
    <Stack gap={4} component="ol" aria-label="Steps" style={{ listStyle: "none", padding: 0, margin: 0 }}>
      {steps.map((step, i) => {
        const mark = MARK[step.status];
        return (
          <Group key={`${step.key}-${i}`} component="li" gap="xs" wrap="nowrap">
            <Text c={mark.color} w="1em" ta="center" aria-label={mark.label}>
              {mark.glyph}
            </Text>
            <Text c={step.status === "running" ? undefined : "dimmed"}>{step.label}</Text>
          </Group>
        );
      })}
    </Stack>
  );
}
