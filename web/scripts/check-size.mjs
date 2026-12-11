// Fails the build when the single-file page grows past its budget (plan Performance Goals): at most 120 KB
// gzip-compressed, which is what visitors download, and 400 KB uncompressed.
import { readFileSync } from "node:fs";
import { gzipSync } from "node:zlib";

const GZIP_LIMIT = 120 * 1024;
const RAW_LIMIT = 400 * 1024;
const body = readFileSync(new URL("../dist/index.html", import.meta.url));
const gzip = gzipSync(body, { level: 9 }).length;
const kb = (n) => `${(n / 1024).toFixed(1)} KB`;
console.log(`dist/index.html: ${kb(body.length)}, ${kb(gzip)} gzip (limits ${kb(RAW_LIMIT)}, ${kb(GZIP_LIMIT)} gzip).`);
if (gzip > GZIP_LIMIT || body.length > RAW_LIMIT) {
  console.error("The page is over its size budget.");
  process.exit(1);
}
