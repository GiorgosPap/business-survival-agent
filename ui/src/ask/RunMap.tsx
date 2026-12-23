import "maplibre-gl/dist/maplibre-gl.css";
import { Box, Group, Stack, Text } from "@mantine/core";
import type { FeatureCollection } from "geojson";
import { setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { useEffect, useMemo, useRef, useState } from "react";
import MapGL, { Layer, type MapLayerMouseEvent, type MapRef, Marker, Popup, Source } from "react-map-gl/maplibre";
import type { NamedPin } from "../../../contracts/ts/tools";
import { MAP_STYLE_URL } from "../config";
import { boundsAround, RING_RADII_M, ringsAround } from "../run/geo";
import type { MapView } from "../run/mapView";

interface PlaceLayer {
  id: string;
  label: string;
  fill: string;
  outline: string;
  places: NamedPin[];
}

// MapLibre cannot find its own worker file once Vite has bundled it.
setWorkerUrl(workerUrl);

const RING_COLOR = "#495057";
const FIT = { padding: 16 };

const placeLayers = (map: MapView): PlaceLayer[] =>
  [
    {
      id: "same-category-open",
      label: "Same category, open",
      fill: "#0ca678",
      outline: "#ffffff",
      places: map.sameCategory.filter((b) => b.status_on_as_of === "active"),
    },
    {
      id: "same-category-ended",
      label: "Same category, ended",
      fill: "#ffffff",
      outline: "#0ca678",
      places: map.sameCategory.filter((b) => b.status_on_as_of === "ended"),
    },
    { id: "recent-exits", label: "Recently closed", fill: "#e03131", outline: "#ffffff", places: map.recentExits },
    { id: "cta-stations", label: "Train stations", fill: "#1971c2", outline: "#ffffff", places: map.ctaStations },
    { id: "divvy-docks", label: "Bike docks", fill: "#f08c00", outline: "#ffffff", places: map.divvyDocks },
  ].filter((layer) => layer.places.length > 0);

const toGeoJson = (places: NamedPin[]): FeatureCollection => ({
  type: "FeatureCollection",
  features: places.map(({ lat, lng, name }) => ({
    type: "Feature",
    properties: { name },
    geometry: { type: "Point", coordinates: [lng, lat] },
  })),
});

const RunMap = ({ map }: { map: MapView }) => {
  const mapRef = useRef<MapRef>(null);
  const [selected, setSelected] = useState<NamedPin | null>(null);
  const layers = useMemo(() => placeLayers(map), [map]);
  const rings = useMemo(() => ringsAround(map.pins), [map.pins]);
  const bounds = useMemo(() => boundsAround(map.pins), [map.pins]);

  // The first pin sets the opening view; a comparison's later pins widen it.
  useEffect(() => {
    mapRef.current?.fitBounds(bounds, FIT);
  }, [bounds]);

  const selectPlace = (event: MapLayerMouseEvent) => {
    const name = event.features?.[0]?.properties.name;
    setSelected(typeof name === "string" ? { name, lat: event.lngLat.lat, lng: event.lngLat.lng } : null);
  };

  return (
    <Stack component="section" gap="xs" aria-label="Map">
      <Box h={{ base: 300, sm: 380 }}>
        <MapGL
          ref={mapRef}
          mapStyle={MAP_STYLE_URL}
          initialViewState={{ bounds, fitBoundsOptions: FIT }}
          interactiveLayerIds={layers.map((layer) => layer.id)}
          // A second pin can arrive while MapLibre is still loading, when the effect has no map to fit.
          onLoad={() => mapRef.current?.fitBounds(bounds, { ...FIT, duration: 0 })}
          onClick={selectPlace}
          cooperativeGestures
        >
          <Source id="rings" type="geojson" data={rings}>
            <Layer id="rings" type="line" paint={{ "line-color": RING_COLOR, "line-width": 1.5, "line-dasharray": [3, 2] }} />
          </Source>
          {layers.map(({ id, fill, outline, places }) => (
            <Source key={id} id={id} type="geojson" data={toGeoJson(places)}>
              <Layer
                id={id}
                type="circle"
                paint={{ "circle-radius": 6, "circle-color": fill, "circle-stroke-color": outline, "circle-stroke-width": 2 }}
              />
            </Source>
          ))}
          {map.pins.map(({ lat, lng }) => (
            <Marker key={`${lat},${lng}`} latitude={lat} longitude={lng} anchor="bottom" />
          ))}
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
        <Text component="li" size="xs" c="dimmed">
          Rings at {RING_RADII_M[0]}, {RING_RADII_M[1]} and {RING_RADII_M[2]} m
        </Text>
        {layers.map(({ id, label, fill, outline, places }) => (
          <Group key={id} component="li" gap={4} wrap="nowrap">
            <Box w={10} h={10} bg={fill} bd={`2px solid ${outline === "#ffffff" ? fill : outline}`} bdrs="50%" />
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
