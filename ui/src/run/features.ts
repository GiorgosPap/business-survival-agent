import type { Driver } from "../contracts/answer";
import { RING_RADII_M } from "./geo";

export type FeatureValue = Driver["value"] | null | undefined;

export interface FeatureReading {
  label: string;
  value: string;
}

/** Model feature → how a person reads it. Drivers and the Lookalike table both go through `describeFeature`. */
interface FeatureWording {
  label: string;
  unit: string;
  format: (value: number) => string;
}

const count = (v: number) => String(Math.round(v));
const percent = (v: number) => String(Math.round(v * 100));
const ratio = (v: number) => v.toFixed(1);
const dollars = (v: number) => `$${Math.round(v).toLocaleString("en-US")}`;

const perRadius = (name: string, wording: (radius: number) => FeatureWording) =>
  Object.fromEntries(RING_RADII_M.map((r) => [`${name}_${r}m`, wording(r)]));

const FEATURES: Record<string, FeatureWording> = {
  ...perRadius("density", (r) => ({ label: `Businesses within ${r} m`, unit: "", format: count })),
  ...perRadius("same_category", (r) => ({ label: `Same-category businesses within ${r} m`, unit: "", format: count })),
  ...perRadius("exits", (r) => ({ label: `Businesses that closed within ${r} m in the last year`, unit: "", format: count })),
  ...perRadius("lapses", (r) => ({ label: `Lapsed licences within ${r} m in the last year`, unit: "", format: count })),
  ...perRadius("past_survival", (r) => ({ label: `Past openings within ${r} m that lasted`, unit: "%", format: percent })),
  ...perRadius("neighbour_age", (r) => ({ label: `Typical age of businesses within ${r} m`, unit: " years", format: ratio })),
  cta_distance_m: { label: "Distance to the nearest train station", unit: " m", format: count },
  busyness_rideshare: { label: "Rideshare drop-offs vs the city", unit: "×", format: ratio },
  busyness_cta: { label: "Train riders vs the city", unit: "×", format: ratio },
  busyness_divvy: { label: "Bike-share trips vs the city", unit: "×", format: ratio },
  busyness_bus: { label: "Bus riders vs the city", unit: "×", format: ratio },
  median_income: { label: "Median household income", unit: "", format: dollars },
  population_density: { label: "People per km²", unit: "", format: count },
};

const fallback = (feature: string): FeatureWording => ({
  label: feature.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase()),
  unit: "",
  format: String,
});

const wordingFor = (feature: string) => FEATURES[feature] ?? fallback(feature);

export const formatFeatureValue = (feature: string, value: FeatureValue): string => {
  const wording = wordingFor(feature);
  if (typeof value === "number") return `${wording.format(value)}${wording.unit}`;
  if (typeof value === "boolean") return value ? "yes" : "no";
  return value == null ? "not known" : value;
};

export const describeFeature = (feature: string, value: FeatureValue): FeatureReading => ({
  label: wordingFor(feature).label,
  value: formatFeatureValue(feature, value),
});
