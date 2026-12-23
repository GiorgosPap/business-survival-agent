import type { BusynessUi, LocationUi, NamedPin, NeighbourhoodUi, NeighbourPin, ScoreOpeningsUi } from "../../../contracts/ts/tools";
import type { ToolOk } from "../contracts/event";
import { isSameSite } from "./geo";

/** What a Run's map shows: only what its own tool results carried, so it matches the Run's As-of Date. */
export interface MapView {
  pins: LocationUi[];
  sameCategory: NeighbourPin[];
  recentExits: NamedPin[];
  ctaStations: NamedPin[];
  divvyDocks: NamedPin[];
}

/** The `ui` part of any tool the map reads: which fields it has depends on the tool. */
type MapUi = Partial<LocationUi & ScoreOpeningsUi & NeighbourhoodUi & BusynessUi>;

export const emptyMap: MapView = { pins: [], sameCategory: [], recentExits: [], ctaStations: [], divvyDocks: [] };

// The sites of a comparison can share places.
const merge = <T extends LocationUi>(shown: T[], added: T[]): T[] => {
  const byPlace = new Map([...shown, ...added].map((place) => [JSON.stringify(place), place]));
  return [...byPlace.values()];
};

// A site can be looked up twice, or looked up and then scored.
const addPins = (map: MapView, sites: LocationUi[]): MapView => ({
  ...map,
  pins: sites.reduce((pins, site) => (pins.some((pin) => isSameSite(pin, site)) ? pins : [...pins, site]), map.pins),
});

/** Every place on the map except the pins. */
export const evidencePlaces = (map: MapView): NamedPin[] => [
  ...map.sameCategory,
  ...map.recentExits,
  ...map.ctaStations,
  ...map.divvyDocks,
];

export const addToMap = (map: MapView, tool: string | undefined, toolUi: ToolOk["ui"]): MapView => {
  if (!toolUi) return map;
  // The casts are safe: the server validates `ui` against the tool's contract, which these types are generated from.
  const ui = toolUi as MapUi;
  switch (tool) {
    case "resolve_location":
      return addPins(map, [ui as LocationUi]);
    // A follow-up can score the earlier site without resolving its address again.
    case "score_openings":
      return addPins(map, (ui as ScoreOpeningsUi).sites);
    case "get_neighbourhood": {
      const { same_category_neighbours, recent_exits } = ui as NeighbourhoodUi;
      return {
        ...map,
        sameCategory: merge(map.sameCategory, same_category_neighbours),
        recentExits: merge(map.recentExits, recent_exits),
      };
    }
    case "get_busyness": {
      const { cta_stations, divvy_docks } = ui as BusynessUi;
      return { ...map, ctaStations: merge(map.ctaStations, cta_stations), divvyDocks: merge(map.divvyDocks, divvy_docks) };
    }
    default:
      return map;
  }
};
