import { Alert, Anchor, Button, Group, Modal, Stack, Text, Textarea, TextInput } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { type FormEvent, useState } from "react";
import { API } from "../config";

interface FeedbackReply {
  issueUrl?: string;
  error?: string;
}

const FAILED = "Could not send feedback. Try again.";

export const FeedbackButton = () => {
  const [opened, { open, close }] = useDisclosure(false);
  return (
    <>
      <Button variant="default" size="xs" onClick={open}>
        Send feedback
      </Button>
      <Modal opened={opened} onClose={close} title="Send feedback" closeButtonProps={{ "aria-label": "Close" }}>
        {/* Unmounts on close, so each opening starts with a fresh form. */}
        <FeedbackForm />
      </Modal>
    </>
  );
};

const FeedbackForm = () => {
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [issueUrl, setIssueUrl] = useState<string | null>(null);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSending(true);
    setError(null);
    try {
      const response = await fetch(`${API}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: form.get("title"),
          description: form.get("description"),
          // Only the path: a query string can hold private data, and the issue is public.
          page: window.location.pathname,
        }),
      });
      const reply = (await response.json()) as FeedbackReply;
      if (response.ok && reply.issueUrl) setIssueUrl(reply.issueUrl);
      else setError(reply.error ?? FAILED);
    } catch {
      setError(FAILED);
    } finally {
      setSending(false);
    }
  };

  if (issueUrl) {
    return (
      <Text role="status">
        Thanks, feedback sent.{" "}
        <Anchor href={issueUrl} target="_blank" rel="noreferrer">
          View the issue
        </Anchor>
      </Text>
    );
  }

  return (
    <form onSubmit={submit}>
      <Stack gap="sm">
        <Text size="sm" c="dimmed">
          This opens a public GitHub issue. Do not include private details.
        </Text>
        <TextInput label="Title" name="title" maxLength={200} required data-autofocus />
        <Textarea
          label="What happened?"
          name="description"
          autosize
          minRows={4}
          maxRows={12}
          maxLength={5000}
          required
        />
        {error && (
          <Alert color="red" variant="light">
            {error}
          </Alert>
        )}
        <Group justify="flex-end">
          <Button type="submit" disabled={sending}>
            {sending ? "Sending…" : "Send feedback"}
          </Button>
        </Group>
      </Stack>
    </form>
  );
};
