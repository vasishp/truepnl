import React, { Suspense } from "react";
import { HomeChannelsClient } from "./_views/HomeChannelsClient";

function HomeFallbackSkeleton(): React.JSX.Element {
  return (
    <div role="status" aria-live="polite" className="space-y-8">
      <div className="min-h-[280px] animate-pulse rounded-2xl border border-hairline bg-surface p-6" />
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {[0, 1, 2, 3].map((idx) => (
          <div
            key={idx}
            className="min-h-[248px] animate-pulse rounded-xl border border-hairline bg-surface p-5"
          />
        ))}
      </div>
    </div>
  );
}

export default function HomePage(): React.JSX.Element {
  return (
    <Suspense fallback={<HomeFallbackSkeleton />}>
      <HomeChannelsClient />
    </Suspense>
  );
}
