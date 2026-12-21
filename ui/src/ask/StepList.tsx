import { Anchor, Code, Group, Stack, Text } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import type { Step, StepStatus } from "../run/reducer";

const MARK: Record<StepStatus, { glyph: string; color: string; label: string }> = {
  running: { glyph: "◌", color: "dimmed", label: "working" },
  done: { glyph: "✓", color: "teal", label: "done" },
  error: { glyph: "✗", color: "red", label: "failed" },
};

const StepLine = ({ step, debug }: { step: Step; debug: boolean }) => {
  const [open, { toggle }] = useDisclosure(false);
  const mark = MARK[step.status];
  const details = debug && step.kind === "tool";
  return (
    <Stack component="li" gap={2}>
      <Group gap="xs" wrap="nowrap">
        <Text c={mark.color} w="1em" ta="center" aria-label={mark.label}>
          {mark.glyph}
        </Text>
        <Text c={step.status === "running" ? undefined : "dimmed"}>{step.label}</Text>
        {step.why && (
          <Text c="red" size="sm">
            {step.why}
          </Text>
        )}
        {details && (
          <Anchor component="button" type="button" size="xs" c="dimmed" onClick={toggle} aria-expanded={open}>
            details
          </Anchor>
        )}
      </Group>
      {details && open && (
        <Code block ml="1.5em">
          {step.raw.map((event) => JSON.stringify(event, null, 2)).join("\n")}
        </Code>
      )}
    </Stack>
  );
};

export const StepList = ({ steps, debug = false }: { steps: Step[]; debug?: boolean }) => {
  if (!steps.length) return null;
  return (
    <Stack gap={4} component="ol" aria-label="Steps" style={{ listStyle: "none", padding: 0, margin: 0 }}>
      {steps.map((step, i) => (
        <StepLine key={`${step.key}-${i}`} step={step} debug={debug} />
      ))}
    </Stack>
  );
};
