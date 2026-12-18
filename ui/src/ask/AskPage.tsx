import { Alert, Button, Group, Paper, Stack, Text, Textarea } from "@mantine/core";
import { type FormEvent, useEffect, useReducer, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { failureText } from "../run/messages";
import { initialRun, runReducer } from "../run/reducer";
import { liveRuns, type RunSource } from "../run/runSource";
import { AnswerCard } from "./AnswerCard";
import { isDebug } from "./debug";
import { StepList } from "./StepList";

const EXAMPLES = [
  "Would a café survive at 1200 N Milwaukee Ave?",
  "Which of 1200 N Milwaukee Ave and 2000 W Division St is better for a nail salon?",
  "Where in Logan Square should I open a café?",
];

export function AskPage({ runs = liveRuns }: { runs?: RunSource }) {
  const [view, dispatch] = useReducer(runReducer, initialRun);
  const [draft, setDraft] = useState("");
  const debug = isDebug(useSearchParams()[0]);
  const stop = useRef<(() => void) | null>(null);
  useEffect(() => () => stop.current?.(), []);

  const running = view.status === "running";

  const ask = (text: string) => {
    const question = text.trim();
    if (!question || running) return;
    stop.current?.();
    dispatch({ type: "asked", question });
    setDraft("");
    stop.current = runs(question, null, {
      onEvent: (event) => dispatch({ type: "event", event }),
      onError: (message) => dispatch({ type: "unreachable", message }),
    });
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    ask(draft);
  };

  return (
    <Stack gap="lg">
      <form onSubmit={submit}>
        <Stack gap="xs">
          <Group align="flex-end" wrap="nowrap">
            <Textarea
              flex={1}
              autosize
              minRows={1}
              aria-label="Your question"
              placeholder="Ask about opening a business at a Chicago address"
              value={draft}
              onChange={(e) => setDraft(e.currentTarget.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) submit(e);
              }}
            />
            <Button type="submit" disabled={running || !draft.trim()}>
              Ask
            </Button>
          </Group>
          <Group gap="xs">
            {EXAMPLES.map((example) => (
              <Button key={example} variant="light" size="compact-sm" radius="xl" disabled={running} onClick={() => ask(example)}>
                {example}
              </Button>
            ))}
          </Group>
        </Stack>
      </form>

      {view.question && (
        <Paper bg="gray.1" px="md" py="xs" radius="lg" maw="80%" style={{ alignSelf: "flex-end" }}>
          <Text>{view.question}</Text>
        </Paper>
      )}
      <StepList steps={view.steps} debug={debug} />
      {view.card && <AnswerCard card={view.card} />}
      {view.status === "failed" && (
        <Alert color="red" variant="light" title="No answer this time">
          {view.connectionError ?? (view.failure && failureText(view.failure))}
        </Alert>
      )}
    </Stack>
  );
}
