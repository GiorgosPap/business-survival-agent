import { Alert, Anchor, Button, Group, Paper, Stack, Text, Textarea } from "@mantine/core";
import { type FormEvent, useEffect, useReducer, useRef, useState } from "react";
import { DEMO, RUN_LOCALLY_URL } from "../demo";
import { demoRuns, loadDemoIndex } from "../run/demoRuns";
import { initialRun, runReducer } from "../run/reducer";
import { liveRuns, type RunHandle, type RunSource } from "../run/runSource";
import { AnswerCard } from "./AnswerCard";
import { StepList } from "./StepList";

const EXAMPLES = [
  "Would a café survive at 1200 N Milwaukee Ave?",
  "Which of 1200 N Milwaukee Ave and 2000 W Division St is better for a nail salon?",
  "Where in Logan Square should I open a café?",
];

function useExamples() {
  const [examples, setExamples] = useState<string[]>(DEMO ? [] : EXAMPLES);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!DEMO) return;
    loadDemoIndex()
      .then((runs) => setExamples(runs.map((r) => r.question)))
      .catch((error: unknown) => {
        console.error(error);
        setFailed(true);
      });
  }, []);
  return { examples, failed };
}

export function AskPage({ runs = DEMO ? demoRuns : liveRuns }: { runs?: RunSource }) {
  const [view, dispatch] = useReducer(runReducer, initialRun);
  const [draft, setDraft] = useState("");
  const { examples, failed: examplesFailed } = useExamples();
  const run = useRef<RunHandle | null>(null);
  const [canSkip, setCanSkip] = useState(false);
  useEffect(() => () => run.current?.stop(), []);

  const running = view.status === "running";

  const ask = (text: string) => {
    const question = text.trim();
    if (!question || running) return;
    run.current?.stop();
    dispatch({ type: "asked", question });
    setDraft("");
    run.current = runs(question, null, {
      onEvent: (event) => dispatch({ type: "event", event }),
      onError: (message) => dispatch({ type: "unreachable", message }),
    });
    setCanSkip(Boolean(run.current.skip));
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    ask(draft);
  };

  return (
    <Stack gap="lg">
      {DEMO ? (
        <Stack gap="xs">
          <Alert variant="light">
            Demo: replays real recorded runs. <Anchor href={RUN_LOCALLY_URL}>Run it locally</Anchor> to ask your own
            questions.
          </Alert>
          {examplesFailed && (
            <Alert color="red" variant="light">
              Could not load the recorded questions. Reload the page to try again.
            </Alert>
          )}
          <Chips examples={examples} disabled={running} onPick={ask} />
        </Stack>
      ) : (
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
            <Chips examples={examples} disabled={running} onPick={ask} />
          </Stack>
        </form>
      )}

      {view.question && (
        <Paper bg="gray.1" px="md" py="xs" radius="lg" maw="80%" style={{ alignSelf: "flex-end" }}>
          <Text>{view.question}</Text>
        </Paper>
      )}
      <StepList steps={view.steps} />
      {running && canSkip && (
        <Anchor component="button" type="button" size="sm" onClick={() => run.current?.skip?.()} style={{ alignSelf: "flex-start" }}>
          Skip to answer
        </Anchor>
      )}
      {view.card && <AnswerCard card={view.card} />}
      {view.status === "failed" && (
        <Alert color="red" variant="light" title="No answer this time">
          {view.connectionError ?? "The agent could not finish this question. Try a simpler question, or ask again."}
        </Alert>
      )}
    </Stack>
  );
}

function Chips({ examples, disabled, onPick }: { examples: string[]; disabled: boolean; onPick: (q: string) => void }) {
  return (
    <Group gap="xs">
      {examples.map((example) => (
        <Button key={example} variant="light" size="compact-sm" radius="xl" disabled={disabled} onClick={() => onPick(example)}>
          {example}
        </Button>
      ))}
    </Group>
  );
}
