import type { Phase } from "../contracts/event";

type Args = Record<string, unknown>;

export const PHASE_LABELS: Record<Phase["phase"], string> = {
  planning: "Understanding your question",
  writing: "Writing the answer",
  checking: "Checking the answer",
};

const text = (value: unknown) => (typeof value === "string" && value.trim() ? value.trim() : null);

const TOOL_LABELS: Record<string, (args: Args) => string> = {
  resolve_location: (a) => (text(a.address) ? `Finding ${text(a.address)}` : "Finding the address"),
  resolve_area: (a) => (text(a.name) ? `Finding the area ${text(a.name)}` : "Finding the area"),
  find_business: (a) => (text(a.name) ? `Looking up ${text(a.name)}` : "Looking up the business"),
  get_neighbourhood: () => "Looking at nearby businesses and closures",
  get_busyness: () => "Checking how busy the street is",
  score_openings: (a) => {
    const sites = Array.isArray(a.openings) ? a.openings.length : 1;
    return sites > 1 ? `Scoring ${sites} sites with the model` : "Scoring the site with the model";
  },
  scan_area: () => "Scoring every spot in the area",
  street_history: (a) => (text(a.street) ? `Reading the history of ${text(a.street)}` : "Reading the street's history"),
};

export function toolLabel(tool: string, args: Args): string {
  return TOOL_LABELS[tool]?.(args) ?? "Looking up data";
}
