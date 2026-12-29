import React, { Suspense } from "react";
import { BotCheckClient, BotCheckLoadingSkeleton } from "./BotCheckClient";

export default function BotCheckPage(): React.JSX.Element {
  return (
    <Suspense fallback={<BotCheckLoadingSkeleton />}>
      <BotCheckClient />
    </Suspense>
  );
}
