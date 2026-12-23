import type { BusynessUi, LocationUi, NamedPin, NeighbourhoodUi, NeighbourPin } from "../../../contracts/ts/tools";
import type { ToolOk } from "../contracts/event";

/** What a Run's map shows: only what its own tool results carried, so it matches the Run's As-of Date. */
export interface MapView {
  pins: LocationUi[];
  sameCategory: NeighbourPin[];
  recentExits: NamedPin[];
  ctaStations: NamedPin[];
  divvyDocks: NamedPin[];
}

export const emptyMap: MapView = { pins: [], sameCategory: [], recentExits: [], ctaStations: [], divvyDocks: [] };

// The sites of a comparison can share places, and a site can be looked up twice.
const merge = <T extends LocationUi>(shown: T[], added: T[]): T[] => {
  const byPlace = new Map([...shown, ...added].map((place) => [JSON.stringify(place), place]));
  return [...byPlace.values()];
};

export const addToMap = (map: MapView, tool: string | undefined, ui: ToolOk["ui"]): MapView => {
  if (!ui) return map;
  // Each cast is safe: the server validates `ui` against the tool's contract, which these types are generated from.
  switch (tool) {
    case "resolve_location":
      return { ...map, pins: merge(map.pins, [ui as unknown as LocationUi]) };
    case "get_neighbourhood": {
      const { same_category_neighbours, recent_exits } = ui as unknown as NeighbourhoodUi;
      return {
        ...map,
        sameCategory: merge(map.sameCategory, same_category_neighbours),
        recentExits: merge(map.recentExits, recent_exits),
      };
    }
    case "get_busyness": {
      const { cta_stations, divvy_docks } = ui as unknown as BusynessUi;
      return { ...map, ctaStations: merge(map.ctaStations, cta_stations), divvyDocks: merge(map.divvyDocks, divvy_docks) };
    }
    default:
      return map;
  }
};
