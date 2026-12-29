"use client";

import React, { useState } from "react";
import type { ReactionLagSec, ThreeLineSeriesPoint } from "@truepnl/contracts";
import { DESIGN_TOKENS } from "../../tokens/ui-states";
import {
  formatInr,
  formatIstDateTime,
  formatIstShortDate,
  formatSignedInr,
} from "../lib/formatters";

export interface ThreeLineRealityChartProps {
  readonly series: readonly ThreeLineSeriesPoint[];
  readonly reactionLagSec?: ReactionLagSec;
}

const SVG_WIDTH = 800;
const SVG_HEIGHT = 320;
const PAD_LEFT = 88;
const PAD_RIGHT = 24;
const PAD_TOP = 24;
const PAD_BOTTOM = 40;
const PLOT_W = SVG_WIDTH - PAD_LEFT - PAD_RIGHT;
const PLOT_H = SVG_HEIGHT - PAD_TOP - PAD_BOTTOM;

export function ThreeLineRealityChart({
  series,
  reactionLagSec = 60,
}: ThreeLineRealityChartProps): React.JSX.Element {
  const [activeIndex, setActiveIndex] = useState<number>(() =>
    series.length > 0 ? series.length - 1 : 0,
  );

  if (series.length === 0) {
    return (
      <section
        aria-label="₹1,00,000 Growth Curve"
        data-testid="three-line-chart-empty"
        className="rounded-xl border border-hairline bg-surface p-6 text-sm text-ink-secondary"
      >
        No daily growth curve points available for this time window yet.
      </section>
    );
  }

  const clampedIdx = Math.min(Math.max(0, activeIndex), series.length - 1);
  const activePoint = series[clampedIdx] ?? series[0];

  const allValues: number[] = [100000];
  for (const pt of series) {
    allValues.push(
      pt.claimed_balance_inr,
      pt.realistic_balance_inr,
      pt.forgot_1515_balance_inr,
    );
  }
  const rawMin = Math.min(...allValues);
  const rawMax = Math.max(...allValues);
  const span = Math.max(4000, rawMax - rawMin);
  const yMin = Math.floor((rawMin - span * 0.1) / 1000) * 1000;
  const yMax = Math.ceil((rawMax + span * 0.1) / 1000) * 1000;
  const yRange = Math.max(1000, yMax - yMin);

  const xAt = (idx: number): number => {
    if (series.length === 1) {
      return PAD_LEFT + PLOT_W / 2;
    }
    return PAD_LEFT + (idx / (series.length - 1)) * PLOT_W;
  };

  const yAt = (val: number): number =>
    PAD_TOP + PLOT_H - ((val - yMin) / yRange) * PLOT_H;

  const lastPt = series[series.length - 1];
  const realisticIsPositive = (lastPt?.realistic_balance_inr ?? 100000) >= 100000;
  const realisticStroke = realisticIsPositive
    ? DESIGN_TOKENS.threeLineStyles.realisticPos.stroke
    : DESIGN_TOKENS.threeLineStyles.realisticNeg.stroke;

  const claimedPolyline = series
    .map((pt, i) => `${xAt(i).toFixed(1)},${yAt(pt.claimed_balance_inr).toFixed(1)}`)
    .join(" ");
  const realisticPolyline = series
    .map((pt, i) => `${xAt(i).toFixed(1)},${yAt(pt.realistic_balance_inr).toFixed(1)}`)
    .join(" ");
  const forgotPolyline = series
    .map((pt, i) => `${xAt(i).toFixed(1)},${yAt(pt.forgot_1515_balance_inr).toFixed(1)}`)
    .join(" ");

  const areaPathPoints: string[] = [];
  series.forEach((pt, i) => {
    areaPathPoints.push(`${xAt(i).toFixed(1)},${yAt(pt.claimed_balance_inr).toFixed(1)}`);
  });
  for (let i = series.length - 1; i >= 0; i -= 1) {
    const pt = series[i];
    if (pt !== undefined) {
      areaPathPoints.push(
        `${xAt(i).toFixed(1)},${yAt(pt.forgot_1515_balance_inr).toFixed(1)}`,
      );
    }
  }

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => Math.round(yMin + t * yRange));
  const markerStride = Math.max(1, Math.ceil(series.length / 12));
  const xTickIndices: number[] = [];
  const xStride = Math.max(1, Math.ceil(series.length / 5));
  for (let i = 0; i < series.length; i += xStride) {
    xTickIndices.push(i);
  }
  if (xTickIndices[xTickIndices.length - 1] !== series.length - 1) {
    xTickIndices.push(series.length - 1);
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLDivElement>): void => {
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      setActiveIndex((prev) => Math.max(0, prev - 1));
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      setActiveIndex((prev) => Math.min(series.length - 1, prev + 1));
    } else if (e.key === "Home") {
      e.preventDefault();
      setActiveIndex(0);
    } else if (e.key === "End") {
      e.preventDefault();
      setActiveIndex(series.length - 1);
    }
  };

  const handlePointerMove = (e: React.MouseEvent<SVGSVGElement>): void => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width <= 0 || series.length <= 1) return;
    const svgX = ((e.clientX - rect.left) / rect.width) * SVG_WIDTH;
    const ratio = Math.min(1, Math.max(0, (svgX - PAD_LEFT) / PLOT_W));
    const idx = Math.round(ratio * (series.length - 1));
    setActiveIndex(idx);
  };

  const lagLabel = reactionLagSec === 180 ? "3m" : `${reactionLagSec}s`;

  return (
    <section
      aria-labelledby="three-line-chart-heading"
      data-testid="three-line-reality-chart"
      className="relative space-y-4 overflow-hidden rounded-xl border border-hairline bg-surface p-4 shadow-sm sm:p-6"
    >
      <div className="flex flex-col justify-between gap-3 lg:flex-row lg:items-center">
        <div>
          <h2 id="three-line-chart-heading" className="text-base font-bold text-ink-primary">
            ₹1,00,000 Growth Curve
          </h2>
          <p className="text-xs text-ink-muted">
            Hover or use arrow keys to compare daily balances
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs font-semibold text-ink-secondary">
          <span className="inline-flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="inline-block h-2.5 w-2.5 rounded-full border-2 border-chart-claimed bg-surface"
            />
            <span>Claimed (0s)</span>
          </span>
          <span aria-hidden="true" className="text-ink-muted">
            ·
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="inline-block h-2.5 w-2.5 rotate-45"
              style={{ backgroundColor: realisticStroke }}
            />
            <span>Actual ({lagLabel})</span>
          </span>
          <span aria-hidden="true" className="text-ink-muted">
            ·
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="inline-block h-2.5 w-2.5 bg-chart-forgot"
            />
            <span>3:15 PM Hold</span>
          </span>
        </div>
      </div>

      {activePoint !== undefined && (
        <div
          aria-live="polite"
          data-testid="chart-crosshair-readout"
          className="grid grid-cols-2 gap-2 rounded-lg border border-hairline bg-subtle px-3.5 py-2.5 text-xs sm:grid-cols-4"
        >
          <div>
            <span className="block text-[11px] text-ink-muted">Date</span>
            <strong className="font-mono text-ink-primary tabular-nums">
              {formatIstDateTime(activePoint.date_ist)}
            </strong>
          </div>
          <div>
            <span className="block text-[11px] text-ink-muted">Claimed (0s)</span>
            <strong className="font-mono text-ink-secondary tabular-nums">
              {formatInr(activePoint.claimed_balance_inr)} (
              {formatSignedInr(activePoint.claimed_balance_inr - 100000)})
            </strong>
          </div>
          <div>
            <span className="block text-[11px] text-ink-muted">Actual ({lagLabel})</span>
            <strong
              className={`font-mono tabular-nums ${
                activePoint.realistic_balance_inr >= 100000
                  ? "text-severity-verified-ink"
                  : "text-severity-critical-ink"
              }`}
            >
              {formatInr(activePoint.realistic_balance_inr)} (
              {formatSignedInr(activePoint.realistic_balance_inr - 100000)})
            </strong>
          </div>
          <div>
            <span className="block text-[11px] text-ink-muted">3:15 PM Hold</span>
            <strong
              className={`font-mono tabular-nums ${
                activePoint.forgot_1515_balance_inr >= 100000
                  ? "text-severity-verified-ink"
                  : "text-severity-critical-ink"
              }`}
            >
              {formatInr(activePoint.forgot_1515_balance_inr)} (
              {formatSignedInr(activePoint.forgot_1515_balance_inr - 100000)})
            </strong>
          </div>
        </div>
      )}

      <div
        tabIndex={0}
        role="application"
        aria-label="₹1,00,000 growth chart. Use Left and Right arrow keys to compare daily balances."
        data-testid="chart-interactive-focus"
        onKeyDown={handleKeyDown}
        className="rounded-lg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
      >
        <svg
          viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
          onMouseMove={handlePointerMove}
          className="h-auto w-full select-none overflow-visible"
          role="img"
          aria-label="Daily comparison of Claimed, Actual, and 3:15 PM Hold balances from ₹1,00,000"
        >
          {yTicks.map((tickVal) => {
            const y = yAt(tickVal);
            return (
              <g key={tickVal}>
                <line
                  x1={PAD_LEFT}
                  y1={y}
                  x2={SVG_WIDTH - PAD_RIGHT}
                  y2={y}
                  stroke="#E2E8F0"
                  strokeWidth={1}
                />
                <text
                  x={PAD_LEFT - 10}
                  y={y + 4}
                  textAnchor="end"
                  fontSize={11}
                  fill="#475569"
                  className="font-mono tabular-nums"
                >
                  {formatInr(tickVal)}
                </text>
              </g>
            );
          })}

          {100000 >= yMin && 100000 <= yMax && (
            <g>
              <line
                x1={PAD_LEFT}
                y1={yAt(100000)}
                x2={SVG_WIDTH - PAD_RIGHT}
                y2={yAt(100000)}
                stroke="#94A3B8"
                strokeWidth={1.5}
                strokeDasharray="4,4"
              />
              <text
                x={SVG_WIDTH - PAD_RIGHT - 8}
                y={yAt(100000) - 6}
                textAnchor="end"
                fontSize={10}
                fill="#334155"
                stroke="#FFFFFF"
                strokeWidth={4}
                paintOrder="stroke"
                className="font-mono"
              >
                ₹1,00,000 Start
              </text>
            </g>
          )}

          {series.length > 1 && (
            <polygon
              points={areaPathPoints.join(" ")}
              fill={DESIGN_TOKENS.threeLineStyles.forgot1515.fillArea}
            />
          )}

          {series.length > 1 && (
            <>
              <polyline
                fill="none"
                stroke={DESIGN_TOKENS.threeLineStyles.claimed.stroke}
                strokeWidth={DESIGN_TOKENS.threeLineStyles.claimed.strokeWidth}
                strokeDasharray={DESIGN_TOKENS.threeLineStyles.claimed.strokeDasharray}
                points={claimedPolyline}
              />
              <polyline
                fill="none"
                stroke={realisticStroke}
                strokeWidth={DESIGN_TOKENS.threeLineStyles.realisticPos.strokeWidth}
                points={realisticPolyline}
              />
              <polyline
                fill="none"
                stroke={DESIGN_TOKENS.threeLineStyles.forgot1515.stroke}
                strokeWidth={DESIGN_TOKENS.threeLineStyles.forgot1515.strokeWidth}
                points={forgotPolyline}
              />
            </>
          )}

          {activePoint !== undefined && (
            <line
              x1={xAt(clampedIdx)}
              y1={PAD_TOP}
              x2={xAt(clampedIdx)}
              y2={SVG_HEIGHT - PAD_BOTTOM}
              stroke="#0F172A"
              strokeWidth={1}
              strokeDasharray="2,2"
            />
          )}

          {series.map((pt, i) => {
            if (i % markerStride !== 0 && i !== series.length - 1 && i !== clampedIdx) {
              return null;
            }
            const cx = xAt(i);
            const cyClaimed = yAt(pt.claimed_balance_inr);
            const cyRealistic = yAt(pt.realistic_balance_inr);
            const cyForgot = yAt(pt.forgot_1515_balance_inr);
            const r = i === clampedIdx ? 4.5 : 3.2;

            return (
              <g key={pt.date_ist}>
                <circle
                  cx={cx}
                  cy={cyClaimed}
                  r={r}
                  fill="#FFFFFF"
                  stroke={DESIGN_TOKENS.threeLineStyles.claimed.stroke}
                  strokeWidth={2}
                />
                <polygon
                  points={`${cx},${cyRealistic - (r + 1)} ${cx + (r + 1)},${cyRealistic} ${cx},${cyRealistic + (r + 1)} ${cx - (r + 1)},${cyRealistic}`}
                  fill={realisticStroke}
                />
                <rect
                  x={cx - r}
                  y={cyForgot - r}
                  width={r * 2}
                  height={r * 2}
                  fill={DESIGN_TOKENS.threeLineStyles.forgot1515.stroke}
                />
              </g>
            );
          })}

          {xTickIndices.map((idx) => {
            const pt = series[idx];
            if (!pt) return null;
            return (
              <text
                key={pt.date_ist}
                x={xAt(idx)}
                y={SVG_HEIGHT - 12}
                textAnchor="middle"
                fontSize={11}
                fill="#475569"
                className="font-mono tabular-nums"
              >
                {formatIstShortDate(pt.date_ist)}
              </text>
            );
          })}
        </svg>
      </div>

      <div className="sr-only">
        <table>
          <caption>Daily ₹1,00,000 Growth Curve Balances</caption>
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col">Claimed Balance</th>
              <th scope="col">Actual Balance</th>
              <th scope="col">3:15 PM Hold Balance</th>
              <th scope="col">Peak Open Capital</th>
            </tr>
          </thead>
          <tbody>
            {series.map((pt) => (
              <tr key={pt.date_ist}>
                <td>{pt.date_ist}</td>
                <td>{formatInr(pt.claimed_balance_inr)}</td>
                <td>{formatInr(pt.realistic_balance_inr)}</td>
                <td>{formatInr(pt.forgot_1515_balance_inr)}</td>
                <td>{formatInr(pt.peak_open_capital_inr)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
