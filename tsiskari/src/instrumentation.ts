export async function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs" || process.env.NEXT_PHASE === "phase-production-build") return;
  const { bootstrap } = await import("./server/bootstrap");
  const { startWorker } = await import("./server/telegram/outbox");
  await bootstrap();
  // На Vercel постоянного процесса нет: там очередь двигают запросы к сайту и /api/cron.
  if (!process.env.VERCEL) startWorker();
}
