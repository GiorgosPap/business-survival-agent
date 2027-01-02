import {
  Alert,
  Anchor,
  Badge,
  Box,
  Button,
  Card,
  Group,
  List,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import type { ReactNode } from "react";
import type {
  AnswerView,
  ComparisonView,
  EvidenceClaim,
  HistoryView,
  LookalikeRow,
  PredictionView,
} from "../run/answerView";
import type { FeatureReading } from "../run/features";
import { Chips } from "./Chips";

/** Layout A from #11: the verdict first, the detail below. */
export const AnswerCard = ({
  card,
  examples,
  onFollowUp,
  busy = false,
}: {
  card: AnswerView;
  examples: string[];
  onFollowUp: (question: string) => void;
  busy?: boolean;
}) => {
  return (
    <Card component="article" withBorder padding="lg" radius="md" aria-label="Answer">
      <Stack gap="md">
        {card.headline && <Text fw={500}>{card.headline}</Text>}
        {card.prediction && <Prediction prediction={card.prediction} />}
        {card.comparison && <Comparison comparison={card.comparison} />}
        {card.history && <History history={card.history} />}
        {card.kind === "refusal" && examples.length > 0 && (
          <Stack gap="xs" role="group" aria-label="Example questions">
            <Text size="sm" c="dimmed">
              Try one of these:
            </Text>
            <Chips examples={examples} disabled={busy} onPick={onFollowUp} />
          </Stack>
        )}
        {card.evidence.length > 0 && <Evidence claims={card.evidence} />}
        {card.followUps.length > 0 && (
          <Group gap="xs">
            {card.followUps.map((question) => (
              <Button
                key={question}
                variant="default"
                size="compact-sm"
                disabled={busy}
                onClick={() => onFollowUp(question)}
              >
                {question}
              </Button>
            ))}
          </Group>
        )}
        {card.caveats.length > 0 && (
          <Stack gap={2}>
            {card.caveats.map((caveat) => (
              <Text key={caveat} size="xs" c="dimmed">
                {caveat}
              </Text>
            ))}
          </Stack>
        )}
        {import.meta.env.VITE_DEMO !== "1" && card.traceUrl && (
          <Anchor
            href={card.traceUrl}
            target="_blank"
            rel="noreferrer"
            size="xs"
            c="dimmed"
            style={{ alignSelf: "flex-end" }}
          >
            trace
          </Anchor>
        )}
      </Stack>
    </Card>
  );
};

const Prediction = ({ prediction }: { prediction: PredictionView }) => {
  const [showLookalikes, { toggle: toggleLookalikes }] = useDisclosure(false);
  const { vote, rows } = prediction.lookalikes;
  return (
    <>
      <Group align="baseline" gap="sm">
        <Title order={2} fz={48} lh={1}>
          {prediction.survivalPercent}%
        </Title>
        <Text c="dimmed">
          <ChanceMeaning interval={prediction.interval} />
        </Text>
      </Group>
      <NumberLine prediction={prediction} />
      <ConfidenceNotes notes={prediction.confidenceNotes} size="sm" />
      <SimpleGrid cols={{ base: 1, xs: 2 }}>
        <Drivers title="Helps" items={prediction.helps} />
        <Drivers title="Hurts" items={prediction.hurts} />
      </SimpleGrid>
      {vote && (
        <Text size="sm">
          <VoteCount vote={vote} />
          {rows.length > 0 && (
            <>
              {" "}
              <DisclosureToggle open={showLookalikes} onToggle={toggleLookalikes}>
                {showLookalikes ? "hide them" : "see them"}
              </DisclosureToggle>
            </>
          )}
        </Text>
      )}
      {showLookalikes && <LookalikeTable rows={rows} />}
    </>
  );
};

const Comparison = ({ comparison }: { comparison: ComparisonView }) => {
  return (
    <>
      {comparison.tooClose.length > 0 && (
        <Alert color="yellow" variant="light" title="Too close to call">
          {comparison.tooClose.map(([a, b]) => (
            <Text key={`${a},${b}`} size="sm">
              The model cannot separate openings {a} and {b}.
            </Text>
          ))}
        </Alert>
      )}
      <SimpleGrid cols={{ base: 1, sm: comparison.openings.length }}>
        {comparison.openings.map(({ rank, address, category, prediction }) => (
          <Stack key={rank} component="section" gap="xs" aria-label={`Opening ${rank}`}>
            <Group gap="xs" wrap="nowrap">
              <Badge color="dark" size="lg" flex="none">
                {rank}
              </Badge>
              <Box>
                {address && (
                  <Text size="sm" fw={600}>
                    {address}
                  </Text>
                )}
                <Text size="xs" c="dimmed" tt="capitalize">
                  {category}
                </Text>
              </Box>
            </Group>
            <Title order={2} fz={32} lh={1}>
              {prediction.survivalPercent}%
            </Title>
            <Text size="xs" c="dimmed">
              <ChanceMeaning interval={prediction.interval} />
            </Text>
            <NumberLine prediction={prediction} />
            <ConfidenceNotes notes={prediction.confidenceNotes} size="xs" />
            <Drivers title="Helps" items={prediction.helps} />
            <Drivers title="Hurts" items={prediction.hurts} />
            {prediction.lookalikes.vote && (
              <Text size="sm">
                <VoteCount vote={prediction.lookalikes.vote} />
              </Text>
            )}
          </Stack>
        ))}
      </SimpleGrid>
    </>
  );
};

const ChanceMeaning = ({ interval: [lo, hi] }: { interval: PredictionView["interval"] }) => {
  return (
    <>
      chance of lasting its first licence term · openings like this one: {lo}–{hi}%
    </>
  );
};

const ConfidenceNotes = ({ notes, size }: { notes: string[]; size: "xs" | "sm" }) => {
  return notes.map((note) => (
    <Text key={note} size={size}>
      {note}
    </Text>
  ));
};

const VoteCount = ({ vote }: { vote: NonNullable<PredictionView["lookalikes"]["vote"]> }) => {
  return (
    <>
      Similar past openings:{" "}
      <b>
        {vote.survived} of {vote.of} lasted
      </b>
    </>
  );
};

const History = ({ history }: { history: HistoryView }) => {
  return (
    <>
      <Group align="baseline" gap="sm">
        <Title order={2} fz={48} lh={1}>
          {history.active}
        </Title>
        <Text c="dimmed">open on {history.asOf}</Text>
      </Group>
      <Table fz="sm" aria-label="Openings, Exits and Lapses per year">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Year</Table.Th>
            <Table.Th>Opened</Table.Th>
            <Table.Th>Closed or not renewed</Table.Th>
            <Table.Th>Came back after over a year</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {history.years.map((y) => (
            <Table.Tr key={y.year}>
              <Table.Td>{y.year}</Table.Td>
              <Table.Td>{y.openings}</Table.Td>
              <Table.Td>{y.exits}</Table.Td>
              <Table.Td>{y.lapses}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </>
  );
};

const NumberLine = ({ prediction }: { prediction: PredictionView }) => {
  const [avgLo, avgHi] = prediction.categoryAverage.range;
  const [lo, hi] = prediction.interval;
  return (
    <Box>
      <Box
        pos="relative"
        h={20}
        bg="gray.2"
        style={{ borderRadius: 4 }}
        role="img"
        aria-label={`${prediction.survivalPercent}%; openings like this one: ${lo}–${hi}%; category average ${avgLo}–${avgHi}%`}
      >
        <Box pos="absolute" top={0} bottom={0} left={`${avgLo}%`} w={`${avgHi - avgLo}%`} bg="gray.4" />
        <Box
          pos="absolute"
          top={6}
          h={8}
          left={`${lo}%`}
          w={`${Math.max(hi - lo, 1)}%`}
          bg="dark.3"
          style={{ borderRadius: 2 }}
        />
        <Box
          data-mark="point"
          pos="absolute"
          top={0}
          bottom={0}
          left={`${prediction.survivalPercent}%`}
          w={4}
          bg="dark.7"
          style={{ borderRadius: 2, transform: "translateX(-50%)" }}
        />
      </Box>
      <Text size="xs" c="dimmed" mt={4}>
        category average {avgLo}–{avgHi}%
      </Text>
    </Box>
  );
};

const Drivers = ({ title, items }: { title: string; items: FeatureReading[] }) => {
  if (!items.length) return null;
  return (
    <Box>
      <Text fw={600} size="sm">
        {title}
      </Text>
      <List size="sm" aria-label={title}>
        {items.map(({ label, value }) => (
          <List.Item key={label}>
            {label}: {value}
          </List.Item>
        ))}
      </List>
    </Box>
  );
};

const LookalikeTable = ({ rows }: { rows: LookalikeRow[] }) => {
  return (
    <Table fz="sm" aria-label="Similar past openings">
      <Table.Thead>
        <Table.Tr>
          <Table.Th>#</Table.Th>
          <Table.Th>Outcome</Table.Th>
          <Table.Th>Opened</Table.Th>
          <Table.Th>Where</Table.Th>
          <Table.Th>Alike in</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {rows.map((row) => (
          <Table.Tr key={row.rank}>
            <Table.Td>{row.rank}</Table.Td>
            <Table.Td>{row.outcome}</Table.Td>
            <Table.Td>{row.opened}</Table.Td>
            <Table.Td>{row.distance}</Table.Td>
            <Table.Td>
              {row.matched.map((m) => (
                <Text key={m.label} size="xs">
                  {m.label}: {m.value} (here {m.here})
                </Text>
              ))}
            </Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
};

const Evidence = ({ claims }: { claims: EvidenceClaim[] }) => {
  const [open, { toggle }] = useDisclosure(false);
  return (
    <Box>
      <Text size="sm">
        <DisclosureToggle open={open} onToggle={toggle}>
          See the evidence
        </DisclosureToggle>
      </Text>
      {open && (
        <List type="ordered" size="sm" spacing="xs" mt="xs" aria-label="Evidence">
          {claims.map((claim) => (
            <List.Item key={claim.text}>
              <Text size="sm">{claim.text}</Text>
              <Group gap={4} mt={2}>
                {claim.chips.map((chip) => (
                  <Group key={`${chip.tool}${chip.path}`} gap={4}>
                    <Badge variant="light" tt="none">
                      {chip.tool}
                    </Badge>
                    <Badge variant="outline" tt="none">
                      {chip.value}
                    </Badge>
                    <Badge variant="default" tt="none" ff="monospace">
                      {chip.path}
                    </Badge>
                  </Group>
                ))}
              </Group>
            </List.Item>
          ))}
        </List>
      )}
    </Box>
  );
};

const DisclosureToggle = ({
  open,
  onToggle,
  children,
}: {
  open: boolean;
  onToggle: () => void;
  children: ReactNode;
}) => {
  return (
    <Anchor component="button" type="button" size="sm" onClick={onToggle} aria-expanded={open}>
      {children}
    </Anchor>
  );
};
