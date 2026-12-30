import { Anchor, AppShell, Container, Group, Text, Title } from "@mantine/core";
import { NavLink, Route, Routes } from "react-router-dom";
import { AboutPage } from "./about/AboutPage";
import { AskPage } from "./ask/AskPage";
import { DEMO } from "./demo";
import { FeedbackButton } from "./feedback/FeedbackButton";

const PAGES = [
  { to: "/", label: "Ask" },
  { to: "/evals", label: "Evals" },
  { to: "/about", label: "About" },
];

const Stub = ({ title, ticket }: { title: string; ticket: string }) => {
  return (
    <>
      <Title order={2}>{title}</Title>
      <Text c="dimmed">Coming with {ticket}.</Text>
    </>
  );
};

export const App = () => {
  return (
    <AppShell header={{ height: { base: 88, sm: 56 } }} padding="md">
      <AppShell.Header>
        <Container size="md" h="100%">
          <Group h="100%" justify="space-between">
            <Text fw={600}>Business Survival Agent</Text>
            <Group gap="md">
              <Group gap="md" component="nav">
                {PAGES.map(({ to, label }) => (
                  <Anchor key={to} component={NavLink} to={to} end>
                    {label}
                  </Anchor>
                ))}
              </Group>
              {/* The demo has no API to send it to. */}
              {!DEMO && <FeedbackButton />}
            </Group>
          </Group>
        </Container>
      </AppShell.Header>
      <AppShell.Main>
        <Container size="md">
          <Routes>
            <Route path="/" element={<AskPage />} />
            <Route path="/evals" element={<Stub title="Evals" ticket="the Judge & evals work (#31)" />} />
            <Route path="/about" element={<AboutPage />} />
          </Routes>
        </Container>
      </AppShell.Main>
    </AppShell>
  );
};
