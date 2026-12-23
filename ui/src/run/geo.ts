import type { FeatureCollection } from "geojson";
import type { LocationUi } from "../../../contracts/ts/tools";

export const RING_RADII_M = [150, 400, 800] as const;

const METRES_PER_DEGREE = 111_320;
const RING_POINTS = 64;

/** The point `east`/`north` metres away, as GeoJSON's [lng, lat]. */
const offset = ({ lat, lng }: LocationUi, east: number, north: number): [number, number] => [
  lng + east / (METRES_PER_DEGREE * Math.cos((lat * Math.PI) / 180)),
  lat + north / METRES_PER_DEGREE,
];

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

/** The [west, south, east, north] box that holds every pin's widest ring. */
export const boundsAround = (pins: LocationUi[]): [number, number, number, number] => {
  const widest = Math.max(...RING_RADII_M);
  const corners = pins.flatMap((pin) => [offset(pin, -widest, -widest), offset(pin, widest, widest)]);
  const lngs = corners.map(([lng]) => lng);
  const lats = corners.map(([, lat]) => lat);
  return [Math.min(...lngs), Math.min(...lats), Math.max(...lngs), Math.max(...lats)];
};
