import type { RunFailed, ToolError } from "../contracts/event";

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

export interface Failure {
  reason: string;
  hint: string;
}

const SIMPLIFY = "Try a simpler question.";
const RETRY = "Try asking again.";

// The limits match harness/config.py's Limits defaults.
export const FAILURE_REASONS: Record<RunFailed["reason"], Failure> = {
  tool_calls: { reason: "It needed more than 12 data lookups.", hint: SIMPLIFY },
  time: { reason: "It took longer than 5 minutes.", hint: SIMPLIFY },
  tokens: { reason: "It needed more reading and writing than one question may use.", hint: SIMPLIFY },
  cost: { reason: "It would have cost more than one question may use.", hint: SIMPLIFY },
  invalid_answer: { reason: "Its answer did not pass the number checks.", hint: RETRY },
  model_error: { reason: "The model stopped responding.", hint: RETRY },
  tool_unavailable: { reason: "A data source stopped responding.", hint: RETRY },
  harness_error: { reason: "Something went wrong inside the agent.", hint: RETRY },
};
