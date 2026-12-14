import React from 'react';
import { interpolate, OffthreadVideo, staticFile, useCurrentFrame } from 'remotion';
import { PaletteConfig } from './Backdrop';
import { FONT_STACKS } from './fonts';

export const easeOutCubic = (t: number) => 1 - Math.pow(1 - t, 3);
export const easeOutExpo = (t: number) => (t === 1 ? 1 : 1 - Math.pow(2, -10 * t));

export const MinimalCard: React.FC<{
  palette: PaletteConfig;
  accentColor?: string;
  style?: React.CSSProperties;
  children: React.ReactNode;
}> = ({ palette, accentColor, style, children }) => {
  const shadow =
    palette.mode === 'light'
      ? '0 24px 60px rgba(15, 23, 42, 0.08)'
      : '0 24px 64px rgba(0, 0, 0, 0.55)';
  return (
    <div
      style={{
        background: palette.cardBg,
        border: `1.5px solid ${accentColor ? `${accentColor}55` : palette.cardBorder}`,
        borderRadius: 24,
        boxShadow: shadow,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

export const MinimalHeadline: React.FC<{
  headline: string;
  palette: PaletteConfig;
  accent: string;
  vertical: boolean;
  isFirst?: boolean;
}> = ({ headline, palette, accent, vertical, isFirst = false }) => {
  const frame = useCurrentFrame();
  const reveal = isFirst
    ? interpolate(frame, [0, 10], [0.85, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOutCubic })
    : interpolate(frame, [0, 14], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: easeOutCubic });

  return (
    <div
      style={{
        textAlign: 'center',
        padding: vertical ? '0 72px' : '0 140px',
        transform: `translateY(${(1 - reveal) * 26}px)`,
        opacity: reveal,
      }}
    >
      <div
        style={{
          fontFamily: FONT_STACKS.display,
          fontSize: vertical ? 54 : 58,
          fontWeight: 800,
          letterSpacing: '-0.03em',
          lineHeight: 1.12,
          color: palette.text,
        }}
      >
        {headline}
      </div>
      <div
        style={{
          width: `${reveal * (vertical ? 110 : 140)}px`,
          height: 4,
          borderRadius: 99,
          margin: '16px auto 0',
          background: accent,
        }}
      />
    </div>
  );
};

export const BRollPlate: React.FC<{
  brollKey: string;
  opacity?: number;
  tint?: string;
}> = ({ brollKey, opacity = 0.24, tint = '#080B14' }) => {
  const frame = useCurrentFrame();
  const zoom = 1.0 + (frame % 180) * 0.0005;
  const safeKey = ['code_scroll', 'cpu_macro', 'datacenter', 'fiber_optic', 'robot_lab'].includes(brollKey)
    ? brollKey
    : 'code_scroll';

  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', pointerEvents: 'none' }}>
      <OffthreadVideo
        src={staticFile(`broll/${safeKey}.mp4`)}
        muted
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          opacity,
          transform: `scale(${zoom})`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: `radial-gradient(circle at 50% 45%, transparent 15%, ${tint}CC 88%)`,
        }}
      />
    </div>
  );
};
