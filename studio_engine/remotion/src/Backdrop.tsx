import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';

export interface PaletteConfig {
  id: string;
  name: string;
  mode: 'dark' | 'light';
  bgPrimary: string;
  bgSecondary: string;
  cardBg: string;
  cardBorder: string;
  gridLine: string;
  text: string;
  textMuted: string;
  accent: string;
  secondary: string;
  success: string;
  warning: string;
  error: string;
}

export const Backdrop: React.FC<{ palette: PaletteConfig }> = ({ palette }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();

  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames)));
  const gridOffset = (frame * 0.25) % 72;
  const gridSize = palette.mode === 'light' ? 72 : 64;

  // GPU-free radial ambient orbs (no filter: blur())
  const bg =
    palette.mode === 'dark'
      ? `radial-gradient(circle at 22% 18%, ${palette.accent}18 0%, transparent 45%),
         radial-gradient(circle at 82% 82%, ${palette.secondary}18 0%, transparent 45%),
         linear-gradient(160deg, ${palette.bgPrimary} 0%, ${palette.bgSecondary} 100%)`
      : `radial-gradient(circle at 20% 15%, ${palette.accent}12 0%, transparent 42%),
         radial-gradient(circle at 85% 85%, ${palette.secondary}10 0%, transparent 42%),
         ${palette.bgPrimary}`;

  return (
    <AbsoluteFill style={{ background: bg, overflow: 'hidden' }}>
      <div
        style={{
          position: 'absolute',
          inset: -gridSize,
          backgroundImage: `linear-gradient(to right, ${palette.gridLine} 1px, transparent 1px),
                            linear-gradient(to bottom, ${palette.gridLine} 1px, transparent 1px)`,
          backgroundSize: `${gridSize}px ${gridSize}px`,
          transform: `translate3d(${-gridOffset}px, ${-gridOffset * 0.5}px, 0)`,
        }}
      />
      {/* Ultra-thin 3px progress hairline along top edge only — zero text clutter */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          left: 0,
          height: 3,
          width: `${progress * 100}%`,
          background: `linear-gradient(90deg, ${palette.accent}, ${palette.secondary})`,
          zIndex: 50,
        }}
      />
    </AbsoluteFill>
  );
};
