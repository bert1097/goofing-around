// Cloudflare Pages Function for /api/<feed>. All the work is in src/feeds.js.
import { handleRequest } from '../../src/feeds.js';

export const onRequest = (context) => handleRequest(context.request, {
  feed: context.params.feed,
  waitUntil: (promise) => context.waitUntil(promise),
});
