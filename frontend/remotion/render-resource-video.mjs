import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { mkdir, readFile } from "node:fs/promises";
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export function readArg(argv, name) {
  const index = argv.indexOf(name);
  if (index === -1 || !argv[index + 1]) {
    throw new Error(`Missing required argument ${name}`);
  }
  return argv[index + 1];
}

export function readOptionalArg(argv, name) {
  const index = argv.indexOf(name);
  return index === -1 ? null : argv[index + 1] ?? null;
}

export function parsePositiveInteger(value) {
  if (value === undefined || value === null || value === "") {
    return null;
  }
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 1) {
    return null;
  }
  return parsed;
}

export function resolveRenderConcurrency({ argv, env }) {
  return (
    parsePositiveInteger(readOptionalArg(argv, "--concurrency")) ??
    parsePositiveInteger(env.REMOTION_RENDER_CONCURRENCY) ??
    1
  );
}

export async function renderResourceVideo({ argv = process.argv.slice(2), env = process.env } = {}) {
  const specPath = path.resolve(readArg(argv, "--spec"));
  const outPath = path.resolve(readArg(argv, "--out"));
  const concurrency = resolveRenderConcurrency({ argv, env });
  const specText = (await readFile(specPath, "utf-8")).replace(/^\uFEFF/, "");
  const spec = JSON.parse(specText);
  await mkdir(path.dirname(outPath), { recursive: true });

  const serveUrl = await bundle({
    entryPoint: path.join(__dirname, "Root.tsx"),
  });
  const inputProps = { spec };
  const composition = await selectComposition({
    serveUrl,
    id: "ResourceVideo",
    inputProps,
  });

  await renderMedia({
    composition,
    serveUrl,
    codec: "h264",
    outputLocation: outPath,
    inputProps,
    concurrency,
    chromiumOptions: {
      disableWebSecurity: true,
    },
  });

  console.log(`Rendered resource video: ${outPath}`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  await renderResourceVideo();
}
