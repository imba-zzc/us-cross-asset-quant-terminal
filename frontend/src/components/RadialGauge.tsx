'use client';

import React from 'react';

interface RadialGaugeProps {
  idPrefix: string;
  symbol: string;
  label: string;
  value: number | null;
  isUnavailable: boolean;
  color: string;
  glowColor: string;
  isDark: boolean;
  majorTickIndices?: number[];
  valueFontClass?: string;
  displayText?: string;
}

function polarToCartesian(centerX: number, centerY: number, r: number, angleInDegrees: number) {
  const angleInRadians = ((angleInDegrees - 90) * Math.PI) / 180.0;
  return {
    x: centerX + r * Math.cos(angleInRadians),
    y: centerY + r * Math.sin(angleInRadians),
  };
}

function describeArc(x: number, y: number, r: number, startAngle: number, endAngle: number) {
  const start = polarToCartesian(x, y, r, endAngle);
  const end = polarToCartesian(x, y, r, startAngle);
  const largeArcFlag = endAngle - startAngle <= 180 ? '0' : '1';
  return ['M', start.x, start.y, 'A', r, r, 0, largeArcFlag, 0, end.x, end.y].join(' ');
}

export const RadialGauge: React.FC<RadialGaugeProps> = ({
  idPrefix,
  symbol,
  label,
  value,
  isUnavailable,
  color,
  glowColor,
  isDark,
  majorTickIndices = [0, 6, 12],
  valueFontClass = 'text-xl font-bold',
  displayText,
}) => {
  const minAngle = -120;
  const maxAngle = 120;
  const clamped = value !== null ? Math.max(0, Math.min(100, value)) : 0;
  const needleAngle = minAngle + (clamped / 100) * (maxAngle - minAngle);

  const size = 160;
  const strokeWidth = 8;
  const radius = (size - strokeWidth) / 2 - 10;
  const center = size / 2;

  const safeId = `${idPrefix}-${symbol.replace(/[^a-zA-Z0-9_-]/g, '_')}`;
  const backgroundArc = describeArc(center, center, radius, minAngle, maxAngle);
  const valueArc =
    !isUnavailable && value !== null && clamped > 0
      ? describeArc(center, center, radius, minAngle, minAngle + (clamped / 100) * (maxAngle - minAngle))
      : '';

  const tickCount = 13;
  const majorSet = new Set(majorTickIndices);
  const ticks = [];
  for (let i = 0; i < tickCount; i++) {
    const angle = minAngle + (i / (tickCount - 1)) * (maxAngle - minAngle);
    const p1 = polarToCartesian(center, center, radius + 7, angle);
    const p2 = polarToCartesian(center, center, radius + 11, angle);
    const isMajor = majorSet.has(i);
    ticks.push(
      <line
        key={i}
        x1={p1.x}
        y1={p1.y}
        x2={p2.x}
        y2={p2.y}
        stroke={isMajor ? (isDark ? '#475569' : '#94a3b8') : (isDark ? '#1e293b' : '#cbd5e1')}
        strokeWidth={isMajor ? 1.5 : 1}
      />
    );
  }

  const needleTip = polarToCartesian(center, center, radius - 6, needleAngle);

  return (
    <div className="relative w-[160px] h-[146px] flex items-center justify-center">
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="overflow-visible" aria-hidden="true">
        <defs>
          <filter id={safeId} x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="2.5" result="blur" />
            <feComposite in="SourceGraphic" in2="blur" operator="over" />
          </filter>
        </defs>

        {ticks}

        <path
          d={backgroundArc}
          fill="none"
          stroke={isDark ? '#162238' : '#e2e8f0'}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
        />

        {valueArc && (
          <path
            d={valueArc}
            fill="none"
            stroke={color}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            filter={isDark ? `url(#${safeId})` : undefined}
          />
        )}

        {!isUnavailable && (
          <g>
            <line
              x1={center}
              y1={center}
              x2={needleTip.x}
              y2={needleTip.y}
              stroke={color}
              strokeWidth={2}
              strokeOpacity={0.8}
              strokeLinecap="round"
            />
            <circle cx={center} cy={center} r={4} fill={color} />
            <circle cx={center} cy={center} r={2} fill={isDark ? '#060910' : '#ffffff'} />
          </g>
        )}

        <text
          x={center}
          y={center - 19}
          textAnchor="middle"
          className="font-mono font-bold text-sm fill-slate-900 dark:fill-slate-100 tracking-wider select-none"
        >
          {symbol}
        </text>
        <text
          x={center}
          y={center + 21}
          textAnchor="middle"
          className="font-mono text-[11px] uppercase tracking-wider fill-slate-500 dark:fill-slate-400 select-none"
        >
          {label}
        </text>
        <text
          x={center}
          y={center + 45}
          textAnchor="middle"
          className={`font-mono tracking-tight select-none ${valueFontClass}`}
          fill={color}
          style={{
            filter: isDark && !isUnavailable ? `drop-shadow(0 0 6px ${glowColor})` : 'none',
          }}
        >
          {isUnavailable || value === null ? 'N/A' : displayText ?? Math.round(value)}
        </text>
      </svg>
    </div>
  );
};
