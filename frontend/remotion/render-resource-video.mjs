import path from "node:path";
import { fileURLToPath } from "node:url";
import { mkdir, readFile } from "node:fs/promises";
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function readArg(name) {
  const index = process.argv.indexOf(name);
  if (index === -1 || !process.argv[index + 1]) {
    throw new Error(`Missing required argument ${name}`);
  }
  return process.argv[index + 1];
}

const specPath = path.resolve(readArg("--spec"));
const outPath = path.resolve(readArg("--out"));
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
  chromiumOptions: {
    disableWebSecurity: true,
  },
});

console.log(`Rendered resource video: ${outPath}`);
