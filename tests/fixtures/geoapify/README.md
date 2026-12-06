# Geoapify routing fixture

`chicago-milwaukee.json` is a subset of the actual Geoapify response captured on 6 December 2026. It retains the original road geometry, distances, and step indexes. Request metadata and fields unused by the adapter were omitted. The tests supply a placeholder key and replay the data locally through HTTPX's mock transport.

Route data attribution belongs to Geoapify and OpenStreetMap contributors. [Geoapify Routing API](https://apidocs.geoapify.com/docs/routing/) · [OpenStreetMap attribution](https://www.openstreetmap.org/copyright)
