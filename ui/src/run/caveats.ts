import type { Answer, ScoredPlannedOpening } from "../contracts/answer";

type CaveatCode = NonNullable<Answer["caveats"]>[number];
type LowConfidenceCode = ScoredPlannedOpening["low_confidence"][number];

// Records, so a new code in the contracts fails the typecheck until it gets its sentence.
export const CAVEATS: Record<CaveatCode, string> = {
  as_of_today: "Based on the latest data we have, not on today's date.",
  that_not_why: "The model shows what goes with lasting, not what causes it.",
  seen_in_training: "Past openings at this site were part of the model's training data.",
};

export const LOW_CONFIDENCE: Record<LowConfidenceCode, string> = {
  near_category_average: "Low confidence: this is close to the average for the category.",
  weak_category_model: "Low confidence: the model is weak for this category.",
  little_evidence: "Low confidence: few past openings looked like this one.",
};
