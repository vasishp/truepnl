import React, { Suspense } from "react";
import { ChannelAuditClient } from "./ChannelAuditClient";
import { ChannelAuditLoadingSkeleton } from "./ChannelAuditHeaderAndStates";

export default function ChannelAuditPage(): React.JSX.Element {
  return (
    <Suspense fallback={<ChannelAuditLoadingSkeleton />}>
      <ChannelAuditClient />
    </Suspense>
  );
}
