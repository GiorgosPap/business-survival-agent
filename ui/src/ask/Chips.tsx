import { Button, Group } from "@mantine/core";

interface ChipsProps {
  examples: string[];
  disabled: boolean;
  onPick: (question: string) => void;
}

export const Chips = ({ examples, disabled, onPick }: ChipsProps) => {
  return (
    <Group gap="xs">
      {examples.map((example) => (
        <Button
          key={example}
          variant="light"
          size="compact-sm"
          radius="xl"
          disabled={disabled}
          onClick={() => onPick(example)}
        >
          {example}
        </Button>
      ))}
    </Group>
  );
};
