import "maplibre-gl/dist/maplibre-gl.css";
import { Badge, Box, Group, Stack, Text } from "@mantine/core";
import type { FeatureCollection } from "geojson";
import { setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { useEffect, useMemo, useRef, useState } from "react";
import MapGL, { Layer, type MapLayerMouseEvent, type MapRef, Marker, Popup, Source } from "react-map-gl/maplibre";
import type { NamedPin } from "../../../contracts/ts/tools";
import { MAP_STYLE_URL } from "../config";
import type { ComparedOpening } from "../run/answerView";
import { boundsAround, RING_RADII_M, ringsAround } from "../run/geo";
import { evidencePlaces, type MapView, pinRanks } from "../run/mapView";

interface PlaceLayer {
  id: string;
  label: string;
  color: string;
  hollow?: boolean;
  places: NamedPin[];
}

// MapLibre cannot find its own worker file once Vite has bundled it.
setWorkerUrl(workerUrl);

const WHITE = "#ffffff";
const RING_COLOR = "#495057";
const FIT = { padding: 16 };

const placeLayers = (map: MapView): PlaceLayer[] =>
  [
    {
      id: "same-category-open",
      label: "Same category, open",
      color: "#0ca678",
      places: map.sameCategory.filter((b) => b.status_on_as_of === "active"),
    },
    {
      id: "same-category-ended",
      label: "Same category, ended",
      color: "#0ca678",
      hollow: true,
      places: map.sameCategory.filter((b) => b.status_on_as_of === "ended"),
    },
    { id: "recent-exits", label: "Recently closed", color: "#e03131", places: map.recentExits },
    { id: "cta-stations", label: "Train stations", color: "#1971c2", places: map.ctaStations },
    { id: "divvy-docks", label: "Bike docks", color: "#f08c00", places: map.divvyDocks },
  ].filter((layer) => layer.places.length > 0);

const toGeoJson = (places: NamedPin[]): FeatureCollection => ({
  type: "FeatureCollection",
  features: places.map(({ lat, lng, name }) => ({
    type: "Feature",
    properties: { name },
    geometry: { type: "Point", coordinates: [lng, lat] },
  })),
});

const RunMap = ({ map, compared }: { map: MapView; compared: ComparedOpening[] }) => {
  const mapRef = useRef<MapRef>(null);
  const [selected, setSelected] = useState<NamedPin | null>(null);
  const layers = useMemo(() => placeLayers(map), [map]);
  const ranks = pinRanks(map, compared);
  const rings = useMemo(() => ringsAround(map.pins), [map.pins]);
  const [west, south, east, north] = boundsAround(map.pins.length > 0 ? map.pins : evidencePlaces(map));

  // The first pin sets the opening view; a comparison's later pins widen it.
  useEffect(() => {
    mapRef.current?.fitBounds([west, south, east, north], FIT);
    // By number, not by array: a new layer around the same pins must not undo the user's panning.
  }, [west, south, east, north]);

  const selectPlace = (event: MapLayerMouseEvent) => {
    const place = event.features?.[0];
    if (place?.geometry.type !== "Point") return setSelected(null);
    const [lng, lat] = place.geometry.coordinates;
    setSelected({ name: String(place.properties.name), lat, lng });
  };

  return (
    <Stack component="section" gap="xs" aria-label="Map">
      <Box h={{ base: 300, sm: 380 }}>
        <MapGL
          ref={mapRef}
          mapStyle={MAP_STYLE_URL}
          initialViewState={{ bounds: [west, south, east, north], fitBoundsOptions: FIT }}
          interactiveLayerIds={layers.map((layer) => layer.id)}
          // A second pin can arrive while MapLibre is still loading, when the effect has no map to fit.
          onLoad={() => mapRef.current?.fitBounds([west, south, east, north], { ...FIT, duration: 0 })}
          onClick={selectPlace}
          cooperativeGestures
        >
          <Source id="rings" type="geojson" data={rings}>
            <Layer
              id="rings"
              type="line"
              paint={{ "line-color": RING_COLOR, "line-width": 1.5, "line-dasharray": [3, 2] }}
            />
          </Source>
          {layers.map(({ id, color, hollow, places }) => (
            <Source key={id} id={id} type="geojson" data={toGeoJson(places)}>
              <Layer
                id={id}
                type="circle"
                paint={{
                  "circle-radius": 6,
                  "circle-color": hollow ? WHITE : color,
                  "circle-stroke-color": hollow ? color : WHITE,
                  "circle-stroke-width": 2,
                }}
              />
            </Source>
          ))}
          {map.pins.map(({ lat, lng }, i) =>
            ranks[i].length > 0 ? (
              // Its own key: a marker that mounted without children never shows them later.
              <Marker key={`${lat},${lng},ranked`} latitude={lat} longitude={lng}>
                <Badge color="dark" size="lg">
                  {ranks[i].join(", ")}
                </Badge>
              </Marker>
            ) : (
              <Marker key={`${lat},${lng}`} latitude={lat} longitude={lng} anchor="bottom" />
            ),
          )}
          {selected && (
            <Popup
              key={`${selected.lat},${selected.lng}`}
              latitude={selected.lat}
              longitude={selected.lng}
              closeOnClick={false}
              onClose={() => setSelected(null)}
            >
              {selected.name}
            </Popup>
          )}
        </MapGL>
      </Box>
      <Group component="ul" gap="xs" p={0} m={0} style={{ listStyle: "none" }}>
        {map.pins.length > 0 && (
          <Text component="li" size="xs" c="dimmed">
            Rings at {RING_RADII_M[0]}, {RING_RADII_M[1]} and {RING_RADII_M[2]} m
          </Text>
        )}
        {layers.map(({ id, label, color, hollow, places }) => (
          <Group key={id} component="li" gap={4} wrap="nowrap">
            <Box w={10} h={10} bg={hollow ? WHITE : color} bd={`2px solid ${color}`} bdrs="50%" />
            <Text size="xs" c="dimmed">
              {label} ({places.length})
            </Text>
          </Group>
        ))}
      </Group>
    </Stack>
  );
};

export default RunMap;
