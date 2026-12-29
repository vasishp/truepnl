"use client";

import React, { useEffect } from "react";
import { useSearchParams } from "next/navigation";
import { TipCheckClient, TipCheckLoadingSkeleton } from "../tip-check/TipCheckClient";

export { TipCheckLoadingSkeleton as BotCheckLoadingSkeleton };

export function BotCheckClient(): React.JSX.Element {
  const searchParams = useSearchParams();
  const paramSearch = searchParams.toString();

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    const browserSearch = window.location.search;
    const effectiveSearch =
      browserSearch.length > 0
        ? browserSearch
        : paramSearch.length > 0
          ? `?${paramSearch}`
          : "";
    window.history.replaceState(null, "", `/tip-check${effectiveSearch}`);
  }, [paramSearch]);

  return <TipCheckClient />;
}
