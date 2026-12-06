# Geoapify fixtures

`chicago-milwaukee.json` is a subset of the actual Geoapify response captured on 6 December 2026. It retains the original road geometry, distances, and step indexes. Request metadata and fields unused by the adapter were omitted. The tests supply a placeholder key and replay the data locally through HTTPX's mock transport.

Route data attribution belongs to Geoapify and OpenStreetMap contributors. [Geoapify Routing API](https://apidocs.geoapify.com/docs/routing/) · [OpenStreetMap attribution](https://www.openstreetmap.org/copyright)

The four `geocode-*.json` files retain the relevant fields from the Chicago, Milwaukee, Springfield and intentionally invalid lookup responses captured on the same date. The tests use them to exercise clear, ambiguous and low-confidence results. [Geoapify Forward Geocoding API](https://apidocs.geoapify.com/docs/geocoding/forward-geocoding/)
