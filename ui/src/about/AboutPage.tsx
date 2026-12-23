import { Typography } from "@mantine/core";
import Markdown from "react-markdown";
import about from "./about.md?raw";

export const AboutPage = () => {
  return (
    <Typography>
      <Markdown>{about}</Markdown>
    </Typography>
  );
};
