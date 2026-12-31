import { authenticatedFetch } from "./accounts";
export async function readSpatial(path: string, signal: AbortSignal) {
  const response = await authenticatedFetch("/api/logistics/map-" + path, {
    signal,
    cache: "no-store",
  });
  if (!response.ok) throw Error("API " + response.status);
  return response.json();
}
