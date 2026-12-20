const enc = new TextEncoder(),
  dec = new TextDecoder();
const b64 = (data) =>
  btoa(Array.from(new Uint8Array(data), (n) => String.fromCharCode(n)).join(""))
    .replaceAll("+", "-")
    .replaceAll("/", "_")
    .replace(/=+$/, "");
const bytes = (s) =>
  Uint8Array.from(atob(s.replaceAll("-", "+").replaceAll("_", "/")), (c) =>
    c.charCodeAt(0),
  );
export const newKey = () => b64(crypto.getRandomValues(new Uint8Array(32)));
export const validKey = (s) =>
  typeof s === "string" && /^[A-Za-z0-9_-]{43}$/.test(s);
export async function address(token) {
  return b64(await crypto.subtle.digest("SHA-256", enc.encode(token)));
}
export async function keys(secret, scope) {
  if (!validKey(secret)) throw Error("Invalid key.");
  const base = await crypto.subtle.importKey(
    "raw",
    bytes(secret),
    "HKDF",
    false,
    ["deriveBits", "deriveKey"],
  );
  const domain = (purpose) => ({
    name: "HKDF",
    hash: "SHA-256",
    salt: enc.encode("wayfarer/homes/v1"),
    info: enc.encode(scope + "/" + purpose),
  });
  const proof = b64(
    await crypto.subtle.deriveBits(domain("access"), base, 256),
  );
  const cipher = await crypto.subtle.deriveKey(
    domain("contents"),
    base,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );
  return { proof, id: await address(proof), cipher };
}
export async function seal(cipher, data, context) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const encrypted = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv, additionalData: enc.encode(context) },
    cipher,
    enc.encode(JSON.stringify(data)),
  );
  return { iv: b64(iv), data: b64(encrypted) };
}
export async function unseal(cipher, box, context) {
  const plain = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: bytes(box.iv), additionalData: enc.encode(context) },
    cipher,
    bytes(box.data),
  );
  return JSON.parse(dec.decode(plain));
}
