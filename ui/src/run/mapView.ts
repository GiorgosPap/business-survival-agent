import type {
  BusynessUi,
  LocationUi,
  NamedPin,
  NeighbourhoodUi,
  NeighbourPin,
  ScoreOpeningsUi,
} from "../../../contracts/ts/tools";
import type { ToolOk } from "../contracts/event";
import type { ComparedSite } from "./answerView";
import { isSameSite } from "./geo";

/** What a Run's map shows: only what its own tool results carried, so it matches the Run's As-of Date. */
export interface MapView {
  pins: LocationUi[];
  /** Where each H3 location is, so the sites of a comparison find their pins. */
  located: Record<string, LocationUi>;
  sameCategory: NeighbourPin[];
  recentExits: NamedPin[];
  ctaStations: NamedPin[];
  divvyDocks: NamedPin[];
}

/** The `ui` part of any tool the map reads: which fields it has depends on the tool. */
type MapUi = Partial<LocationUi & ScoreOpeningsUi & NeighbourhoodUi & BusynessUi>;

/** The fields that name a location, in the results of `resolve_location` and `score_openings`. */
interface LocatedResult {
  location?: string;
  openings?: { location: string }[];
}

export const emptyMap: MapView = {
  pins: [],
  located: {},
  sameCategory: [],
  recentExits: [],
  ctaStations: [],
  divvyDocks: [],
};

// The sites of a comparison can share places.
const merge = <T extends LocationUi>(shown: T[], added: T[]): T[] => {
  const byPlace = new Map([...shown, ...added].map((place) => [JSON.stringify(place), place]));
  return [...byPlace.values()];
};

// A site can be looked up twice, or looked up and then scored.
const addPins = (map: MapView, sites: LocationUi[], locations: (string | undefined)[]): MapView => ({
  ...map,
  located: {
    ...map.located,
    ...Object.fromEntries(sites.flatMap((site, i) => (locations[i] ? [[locations[i], site]] : []))),
  },
  pins: sites.reduce((pins, site) => (pins.some((pin) => isSameSite(pin, site)) ? pins : [...pins, site]), map.pins),
});

/** The ranks each pin stands for. Two categories compared at one site share its pin. */
export const pinRanks = (map: MapView, sites: ComparedSite[]): number[][] =>
  map.pins.map((pin) =>
    sites
      .filter(({ location }) => map.located[location] && isSameSite(pin, map.located[location]))
      .map(({ rank }) => rank),
  );

/** Every place on the map except the pins. */
export const evidencePlaces = (map: MapView): NamedPin[] => [
  ...map.sameCategory,
  ...map.recentExits,
  ...map.ctaStations,
  ...map.divvyDocks,
];

export const addToMap = (map: MapView, tool: string | undefined, ok: ToolOk | null | undefined): MapView => {
  if (!ok?.ui) return map;
  // The casts are safe: the server validates both parts against the tool's contract, which these types follow.
  const ui = ok.ui as MapUi;
  const result = ok.result as LocatedResult;
  switch (tool) {
    case "resolve_location":
      return ui.lat === undefined || ui.lng === undefined
        ? map
        : addPins(map, [{ lat: ui.lat, lng: ui.lng }], [result.location]);
    // A follow-up can score the earlier site without resolving its address again.
    case "score_openings":
      return addPins(map, ui.sites ?? [], result.openings?.map((opening) => opening.location) ?? []);
    case "get_neighbourhood":
      return {
        ...map,
        sameCategory: merge(map.sameCategory, ui.same_category_neighbours ?? []),
        recentExits: merge(map.recentExits, ui.recent_exits ?? []),
      };
    case "get_busyness":
      return {
        ...map,
        ctaStations: merge(map.ctaStations, ui.cta_stations ?? []),
        divvyDocks: merge(map.divvyDocks, ui.divvy_docks ?? []),
      };
    default:
      return map;
  }
};
