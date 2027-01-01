// Общий код сайта и scripts/set-admin.mjs: хеш пароля scrypt со случайной солью.
import { randomBytes, scrypt, timingSafeEqual } from "node:crypto";

const N = 2 ** 15;
/** @param {string} password @param {Buffer} salt @returns {Promise<Buffer>} */
const derive = (password, salt) =>
  new Promise((ok, fail) => scrypt(password, salt, 64, { N, r: 8, p: 1, maxmem: 64 * 1024 * 1024 }, (e, k) => (e ? fail(e) : ok(k))));

/** @param {string} password */
export async function hashPassword(password) {
  const salt = randomBytes(16);
  return `${salt.toString("base64")}.${(await derive(password, salt)).toString("base64")}`;
}
/** @param {string} password @param {string} stored */
export async function verifyPassword(password, stored) {
  const [salt, key] = stored.split(".").map((s) => Buffer.from(s, "base64"));
  return timingSafeEqual(await derive(password, salt), key);
}
