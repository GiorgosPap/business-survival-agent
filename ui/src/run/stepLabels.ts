import type { Phase, ToolCall } from "../contracts/event";

type Args = ToolCall["args"];

export const PHASE_LABELS: Record<Phase["phase"], string> = {
  planning: "Understanding your question",
  writing: "Writing the answer",
  checking: "Checking the answer",
};

const withArg = (arg: string, toLabel: (value: string) => string, fallback: string) => (args: Args) => {
  const value = args[arg];
  return typeof value === "string" && value.trim() ? toLabel(value.trim()) : fallback;
};

const TOOL_LABELS: Record<string, (args: Args) => string> = {
  resolve_location: withArg("address", (v) => `Finding ${v}`, "Finding the address"),
  resolve_area: withArg("name_or_number", (v) => `Finding the area ${v}`, "Finding the area"),
  find_business: withArg("name_query", (v) => `Looking up ${v}`, "Looking up the business"),
  get_neighbourhood: () => "Looking at nearby businesses and closures",
  get_busyness: () => "Checking how busy the street is",
  score_openings: (a) => {
    const count = Array.isArray(a.openings) ? a.openings.length : 1;
    return count > 1 ? `Scoring ${count} openings with the model` : "Scoring the site with the model";
  },
  scan_area: () => "Scoring every spot in the area",
  street_history: withArg("street", (v) => `Reading the history of ${v}`, "Reading the street's history"),
};

export const toolLabel = (tool: string, args: Args): string => {
  return TOOL_LABELS[tool]?.(args) ?? "Looking up data";
};
