import type { Refusal } from "../contracts/answer";
import type { RunFailed, ToolError } from "../contracts/event";

export interface Failure {
  why: string;
  hint: string;
}

export const TOOL_ERROR_REASONS: Record<ToolError["code"], string> = {
  OUTSIDE_CHICAGO: "That place is outside Chicago",
  ADDRESS_NOT_FOUND: "Address not found",
  AREA_NOT_RECOGNISED: "Area not recognised",
  UNSUPPORTED_CATEGORY: "That kind of business is not covered",
  NO_MATCH: "Nothing matched",
  AMBIGUOUS_MATCH: "More than one match",
  INVALID_ARGUMENT: "The lookup was asked the wrong way",
  INTERNAL: "The data source had a glitch",
};

export const toolErrorWhy = (code: ToolError["code"], runEnded: boolean) =>
  runEnded ? TOOL_ERROR_REASONS[code] : `${TOOL_ERROR_REASONS[code]}, trying again`;

const SIMPLIFY = "Try a simpler question.";
const RETRY = "Try asking again.";

export const FAILURE_REASONS: Record<RunFailed["reason"], Failure> = {
  tool_calls: { why: "It needed more than 12 data lookups.", hint: SIMPLIFY },
  time: { why: "It took longer than 5 minutes.", hint: SIMPLIFY },
  tokens: { why: "It needed more reading and writing than one question may use.", hint: SIMPLIFY },
  cost: { why: "It would have cost more than one question may use.", hint: SIMPLIFY },
  invalid_answer: { why: "Its answer was not in the right shape, or did not match the data it cited.", hint: RETRY },
  model_error: { why: "The model stopped responding.", hint: RETRY },
  tool_unavailable: { why: "A data source stopped responding.", hint: RETRY },
  harness_error: { why: "Something went wrong inside the agent.", hint: RETRY },
};

export const REFUSAL_MESSAGES: Record<Refusal["reason"], string> = {
  unsupported_category: "Only walk-in businesses are covered, such as cafés, restaurants and clothing shops.",
  outside_chicago: "That place is outside Chicago, and only Chicago is covered.",
  // A Harness without models-mcp refuses predictions with this reason too, so it must not suggest one.
  out_of_scope:
    "That question cannot be answered here. Try asking how many businesses opened and closed on a Chicago street.",
};

export const failureText = ({ why, hint }: Failure) => `${why} ${hint}`;
