import React, { Suspense } from "react";
import { TipCheckClient, TipCheckLoadingSkeleton } from "./TipCheckClient";

export default function TipCheckPage(): React.JSX.Element {
  return (
    <Suspense fallback={<TipCheckLoadingSkeleton />}>
      <TipCheckClient />
    </Suspense>
  );
}
