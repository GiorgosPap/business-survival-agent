import { Alert, Anchor, Button, Grid, Group, Paper, Skeleton, Stack, Text, Textarea } from "@mantine/core";
import { type FormEvent, lazy, Suspense, useEffect, useReducer, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { DEMO, RUN_LOCALLY_URL } from "../demo";
import { demoRuns, loadDemoIndex } from "../run/demoRuns";
import { evidencePlaces } from "../run/mapView";
import { failureText } from "../run/messages";
import { conversationReducer, initialConversation, type RunView } from "../run/reducer";
import { liveRuns, type RunHandle, type RunSource } from "../run/runSource";
import { AnswerCard } from "./AnswerCard";
import { Chips } from "./Chips";
import { isDebug } from "./debug";
import { StepList } from "./StepList";

interface RunBlockProps {
  run: RunView;
  examples: string[];
  onFollowUp: (question: string) => void;
  busy: boolean;
  debug: boolean;
  onSkip?: () => void;
}

// MapLibre is most of the bundle, and a Run without a location never needs it.
const RunMap = lazy(() => import("./RunMap"));

const EXAMPLES = [
  "How many cafés opened and closed between 1200 and 2000 N Milwaukee Ave in the last 5 years?",
  "What happened to restaurants between 1800 and 2100 W Division St?",
  "How many businesses closed from 2300 to 2800 N Milwaukee Ave in the last 3 years?",
];

const useExamples = () => {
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
};

export const AskPage = ({ runs = DEMO ? demoRuns : liveRuns }: { runs?: RunSource }) => {
  const [conversation, dispatch] = useReducer(conversationReducer, initialConversation);
  const [draft, setDraft] = useState("");
  const { examples, failed: examplesFailed } = useExamples();
  const debug = isDebug(useSearchParams()[0]);
  const activeRun = useRef<RunHandle | null>(null);
  const [canSkip, setCanSkip] = useState(false);
  useEffect(() => () => activeRun.current?.stop(), []);

  const running = conversation.runs.at(-1)?.status === "running";

  const ask = (text: string) => {
    const question = text.trim();
    if (!question || running) return;
    activeRun.current?.stop();
    dispatch({ type: "asked", question });
    setDraft("");
    activeRun.current = runs(question, conversation.threadId, {
      onEvent: (event) => dispatch({ type: "event", event }),
      onError: (message) => dispatch({ type: "unreachable", message }),
    });
    setCanSkip(Boolean(activeRun.current.skip));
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

      {conversation.runs.map((run, i) => (
        <RunBlock
          key={i}
          run={run}
          examples={examples}
          onFollowUp={ask}
          busy={running}
          debug={debug}
          onSkip={canSkip && run.status === "running" ? () => activeRun.current?.skip?.() : undefined}
        />
      ))}
    </Stack>
  );
};

const RunBlock = ({ run, examples, onFollowUp, busy, debug, onSkip }: RunBlockProps) => {
  const hasMap = run.map.pins.length > 0 || evidencePlaces(run.map).length > 0;
  const compared = run.card?.comparison?.openings ?? [];
  // The columns of a comparison need the full width, so its map goes below them.
  const beside = hasMap && compared.length === 0;
  return (
    <>
      {run.question && (
        <Paper
          bg="gray.1"
          px="md"
          py="xs"
          radius="lg"
          maw="80%"
          style={{ alignSelf: "flex-end" }}
          aria-label="You asked"
        >
          <Text>{run.question}</Text>
        </Paper>
      )}
      <Grid gap="lg">
        <Grid.Col span={beside ? { base: 12, sm: 7 } : 12}>
          <Stack gap="lg">
            <StepList steps={run.steps} debug={debug} />
            {onSkip && (
              <Anchor component="button" type="button" size="sm" onClick={onSkip} style={{ alignSelf: "flex-start" }}>
                Skip to answer
              </Anchor>
            )}
            {run.card && (
              <AnswerCard
                card={run.card}
                // The question it just refused is no example of one it can answer.
                examples={examples.filter((example) => example !== run.question)}
                onFollowUp={onFollowUp}
                busy={busy}
              />
            )}
            {run.status === "failed" && (
              <Alert color="red" variant="light" title="No answer this time">
                {run.connectionError ?? (run.failure && failureText(run.failure))}
              </Alert>
            )}
          </Stack>
        </Grid.Col>
        {hasMap && (
          <Grid.Col span={beside ? { base: 12, sm: 5 } : 12}>
            <Suspense fallback={<Skeleton h={300} />}>
              <RunMap map={run.map} compared={compared} />
            </Suspense>
          </Grid.Col>
        )}
      </Grid>
    </>
  );
};
