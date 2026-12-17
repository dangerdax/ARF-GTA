// Native Node.js client for ARF's local reference protocol. No package dependencies.
import net from "node:net";
import { gunzipSync } from "node:zlib";
const [port, scope, ...ids] = process.argv.slice(2);
const body = Buffer.from(JSON.stringify({
  version: "arf/1", token: process.env.ARF_TOKEN, scope,
  op: "query", ids, mode: "auto"
}));
const header = Buffer.alloc(4);
header.writeUInt32BE(body.length);
let chunks = [];
const socket = net.createConnection({ host:"127.0.0.1", port:Number(port) }, () => socket.write(Buffer.concat([header,body])));
socket.setTimeout(10000, () => socket.destroy(new Error("timeout")));
socket.on("data", c => chunks.push(c));
socket.on("end", () => {
  const response = Buffer.concat(chunks);
  if (response.length < 4 || response.readUInt32BE() !== response.length-4) throw new Error("bad response frame");
  const result = JSON.parse(gunzipSync(response.subarray(4)));
  console.log(JSON.stringify(result));
  if (!result.ok) process.exitCode=1;
});
socket.on("error", err => { console.error(err.message); process.exitCode=1; });
