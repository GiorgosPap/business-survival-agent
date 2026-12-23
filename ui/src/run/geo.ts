import type { FeatureCollection } from "geojson";
import type { LocationUi } from "../../../contracts/ts/tools";

export const RING_RADII_M = [150, 400, 800] as const;

const METRES_PER_DEGREE = 111_320;
const RING_POINTS = 64;
const SAME_SITE_M = 2;

/** The point `east`/`north` metres away, as GeoJSON's [lng, lat]. */
const offset = ({ lat, lng }: LocationUi, east: number, north: number): [number, number] => [
  lng + east / (METRES_PER_DEGREE * Math.cos((lat * Math.PI) / 180)),
  lat + north / METRES_PER_DEGREE,
];

/** Close enough to be one site: a pin decoded from its H3 cell sits under a metre from the geocoded one. */
export const isSameSite = (a: LocationUi, b: LocationUi): boolean => {
  const north = (a.lat - b.lat) * METRES_PER_DEGREE;
  const east = (a.lng - b.lng) * METRES_PER_DEGREE * Math.cos((a.lat * Math.PI) / 180);
  return Math.hypot(north, east) < SAME_SITE_M;
};

const ring = (centre: LocationUi, radius: number) =>
  Array.from({ length: RING_POINTS + 1 }, (_, i) => {
    const angle = (2 * Math.PI * (i % RING_POINTS)) / RING_POINTS;
    return offset(centre, radius * Math.cos(angle), radius * Math.sin(angle));
  });

export const ringsAround = (pins: LocationUi[]): FeatureCollection => ({
  type: "FeatureCollection",
  features: pins.flatMap((pin) =>
    RING_RADII_M.map((radius) => ({
      type: "Feature" as const,
      properties: { radius },
      geometry: { type: "LineString" as const, coordinates: ring(pin, radius) },
    })),
  ),
});

/** The [west, south, east, north] box that holds the widest ring around every place. */
export const boundsAround = (places: LocationUi[]): [number, number, number, number] => {
  const widest = Math.max(...RING_RADII_M);
  const corners = places.flatMap((place) => [offset(place, -widest, -widest), offset(place, widest, widest)]);
  const lngs = corners.map(([lng]) => lng);
  const lats = corners.map(([, lat]) => lat);
  return [Math.min(...lngs), Math.min(...lats), Math.max(...lngs), Math.max(...lats)];
};
